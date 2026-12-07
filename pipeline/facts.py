"""Fact gates (Handover §3.2–3.5, §8): quote in source, authority, marketing, conflicts, gaps.

Everything here is code, not judgement: an agent proposes facts, these functions decide
whether a fact may exist. A field without a valid fact becomes a gap, never a guess.

Authority rule (Stefan, 2026-12-02): IU's own pages prove only IU's own offer. Claims about
the outside world need an independent official source listed for that field in
config/sources.yaml. Marketing phrases are not facts. A promo price is never the price. A
study model a fact names needs its own evidence. pipeline.fact_decide then decides every fact
with a logged reason; only unresolved conflicts and top-fact gaps reach the user.
"""
from __future__ import annotations

import hashlib
from functools import lru_cache
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from urllib.parse import urlsplit

from pipeline.fact_record import page_role, record_fields
from pipeline.fetch import tier_for
from pipeline.decisions import safe_slug
from pipeline.source_evals import sources_config   # + eval-approved hosts
from pipeline.util import load_yaml, read_yaml

ROOT = Path(__file__).resolve().parent.parent
FIELDS_PATH = ROOT / "config" / "fact_fields.yaml"
SOURCE_ID = re.compile(r"^src_[a-z0-9_-]+$")
FAQ_MARKER = "=== FAQ"
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
HUMAN_STATUSES = {"approved"}   # only a person approves; "rejected" is also set by the pipeline (2026-12-02)


def load_fields(path: Path | None = None) -> list[dict]:
    return read_yaml(path or FIELDS_PATH)["fields"]


_DEGREE_LEVELS = read_yaml(FIELDS_PATH).get("degree_levels") or {}


def degree_level(degree) -> str | None:
    """'bachelor' / 'master' from a degree string like "B.Sc." (config degree_levels);
    None when it matches no level (e.g. MBA, Diplom)."""
    text = str(degree or "")
    for level, prefixes in _DEGREE_LEVELS.items():
        if any(text.startswith(p) for p in prefixes or []):
            return level
    return None


def fields_for_degree(fields: list[dict], degree) -> list[dict]:
    """The fields that apply to a programme of this degree; an unknown level gets them all."""
    level = degree_level(degree)
    if level is None:
        return list(fields)
    return [f for f in fields if not f.get("degrees") or level in f["degrees"]]


def top_facts_for(top_facts: list[str], degree, fields: list[dict]) -> list[str]:
    """The top facts for this degree: one that does not apply is replaced by the field that
    stands in for it (and applies), otherwise dropped. Order kept."""
    applies = {f["key"] for f in fields_for_degree(fields, degree)}
    out = []
    for key in top_facts or []:
        if key in applies:
            out.append(key)
            continue
        stand_in = next((f["key"] for f in fields
                         if f.get("stands_in_for") == key and f["key"] in applies), None)
        if stand_in and stand_in not in out:
            out.append(stand_in)
    return out


def load_rules(path: Path | None = None) -> dict:
    return read_yaml(path or FIELDS_PATH)["rules"]


_RULES = load_rules()
QUOTE_MIN_WORDS = _RULES["quote_min_words"]
QUOTE_MIN_CHARS = _RULES["quote_min_chars"]
OPTION_LIST_FIELDS = set(_RULES["option_list_fields"])  # options side by side, never compared
COMBINE_OWNER_FIELDS = set(_RULES.get("combine_owner_fields") or [])  # every owner page counts
YES_NO_FIELDS = set(_RULES.get("yes_no_fields", []))    # "ohne NC" vs "NC" contradicts
IU_TIER, INDEPENDENT_TIER = 1, 2


def _phrase_pattern(phrases: list[str]) -> re.Pattern | None:
    """Case-insensitive, whole words; spaces inside a phrase are optional before "%"."""
    parts = []
    for ph in phrases:
        gap = r"\s*" if ("%" in ph or "." in ph) else r"\s+"   # "100 %"="100%", "Nr. 1"="Nr.1"
        esc = gap.join(re.escape(w) for w in ph.split())
        parts.append(rf"(?<!\w){esc}(?!\w)")
    return re.compile("|".join(parts), re.IGNORECASE) if parts else None


MARKETING = _phrase_pattern(_RULES.get("marketing_phrases") or [])
EXTERNAL_WORDS = _phrase_pattern(_RULES.get("external_claim_words") or [])
_INST = read_yaml(FIELDS_PATH).get("institution_names") or []
INSTITUTION = re.compile("|".join(rf"(?<![\w-]){re.escape(n)}(?![\w-])" for n in _INST)) \
    if _INST else None
# also "IU-Bachelor", "IU-Absolventen" (a hyphen after the name still names it)
_INSTITUTION_WORD = re.compile("|".join(rf"(?<![\w-]){re.escape(n)}(?!\w)" for n in _INST)) \
    if _INST else None
LEGAL_WORDS = {k: _phrase_pattern(v)                    # admission split (2026-12-02)
               for k, v in (_RULES.get("legal_rule_words_by_field") or {}).items()}
_MODELS = read_yaml(FIELDS_PATH)["study_models"]
MODEL_URL_SEGMENTS = read_yaml(FIELDS_PATH).get(
    "model_url_segments") or {}
MODEL_NAMES = list(_MODELS)
_ALIASES = {re.sub(r"\s+", " ", a).strip().lower(): name
            for name, aliases in _MODELS.items() for a in [name, *aliases]}


def canonical_model(model) -> str | None:
    """Fixed study model name for a given spelling; None stays None; unknown -> ''."""
    if model is None or not str(model).strip():
        return None
    key = re.sub(r"\s+", " ", str(model).replace("-", " ")).strip().lower()
    return _ALIASES.get(key, "")


def page_layer(meta: dict) -> tuple[str, str]:
    """(layer, scope) of a snapshot: programme / study_model / variant and the slug path under
    the programme. IU-wide, independent and brief sources are programme layer, scope ""."""
    if meta.get("role") == "variant":
        return "variant", f"{meta.get('model')}/{meta.get('variant')}"
    if meta.get("role") == "model":
        return "study_model", str(meta.get("model") or "")
    return "programme", ""


_DEGREE_IN_BRACKETS = re.compile(r"\s*\((?:B|M)\.[^)]*\)?\s*$")


def page_label(snapshot_dir: Path, meta: dict) -> str:
    """A readable name for a page layer, read from the page itself (the user, 2026-12-02):
    its H1 without the degree in brackets, else its <title>, else the URL's last segment."""
    from bs4 import BeautifulSoup
    html_path = Path(snapshot_dir) / "snapshot.html"
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser") \
        if html_path.exists() else None
    for tag in (soup.find("h1"), soup.title) if soup else ():
        text = " ".join(tag.get_text(" ", strip=True).split()) if tag else ""
        text = _DEGREE_IN_BRACKETS.sub("", text).strip()
        if text:
            return text
    return urlsplit(meta.get("url", "")).path.rstrip("/").rsplit("/", 1)[-1]


def layers_for(programme: str, sources_dir: Path) -> list[dict]:
    """The page layers found for a programme: [{layer, scope, url, model}], programme first,
    then study models and their variants by scope. The page builder makes one page per entry."""
    order = {"programme": 0, "study_model": 1, "variant": 1}
    out = []
    base = Path(sources_dir)
    for d in sorted(base.iterdir()) if base.exists() else []:
        m = d / "meta.json"
        if not m.exists():
            continue
        meta = json.loads(m.read_text(encoding="utf-8"))
        if meta.get("programme") != programme or meta.get("role") not in ("hub", "model", "variant"):
            continue
        layer, scope = page_layer(meta)
        out.append({"layer": layer, "scope": scope, "url": meta.get("url"),
                    "model": canonical_model(meta.get("model")) or None,
                    "label": page_label(d, meta)})
    return sorted(out, key=lambda x: (order[x["layer"]], x["scope"]))


def page_kind(meta: dict) -> str:
    """'programme' (the programme's own pages), 'iu' (IU-wide pages), 'independent'
    (independent official pages) or 'external' (anything else)."""
    if meta.get("programme"):
        return "programme"
    if meta.get("role") == "iu_wide":
        return "iu"
    if meta.get("role") == "independent":
        return "independent"
    return "external"


def independent_fields_for(url: str, sources_cfg: dict) -> list[str]:
    """External fields an independent URL may prove: its host's list (independent_fields) plus
    every independent_paths prefix ("host/path/") the URL starts with. One host can serve
    several tools (web.arbeitsagentur.de: BERUFENET and Entgeltatlas, 2026-12-03)."""
    parts = urlsplit(url or "")
    where = (parts.netloc + parts.path).lower()
    out = list((sources_cfg.get("independent_fields") or {}).get(parts.netloc.lower()) or [])
    for prefix, keys in (sources_cfg.get("independent_paths") or {}).items():
        if where.startswith(prefix.lower()):
            out += [k for k in keys or [] if k not in out]
    return out


def question_only_host(url: str, sources_cfg: dict) -> bool:
    """A forum host (sources.yaml question_only_hosts): what people ask, never a fact."""
    host = urlsplit(url or "").netloc.lower()
    return bool(host) and host in {h.lower() for h in sources_cfg.get("question_only_hosts") or []}


def from_question_only_source(fact: dict, sources_dir: Path | None, sources_cfg: dict) -> bool:
    """True if a saved fact points at a forum: by its stored url or by its snapshot (url, role
    "questions"). Used where a fact file is read (FAQ answers, research), so a forum fact that
    slipped into a file (old run, hand edit) is never used."""
    if question_only_host(fact.get("url") or "", sources_cfg):
        return True
    d = _source_dir(fact.get("source_id"), Path(sources_dir)) if sources_dir else None
    if d is None:
        return False
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True          # fail closed: a snapshot we cannot read can never be an answer
    return meta.get("role") == "questions" or question_only_host(meta.get("url") or "", sources_cfg)


def authority_problems(field: dict, url: str, sources_cfg: dict) -> list[str]:
    """Who may prove this field (Stefan, 2026-12-02). iu fields: only IU's own pages (tier 1).
    external fields: only a tier-2 host listed for exactly this field. Tier 3 backs nothing."""
    tier = tier_for(url, sources_cfg)
    host = urlsplit(url).netloc.lower()
    key = field["key"]
    if question_only_host(url, sources_cfg):
        return [f"authority: {host} is a question-only host (a forum): it shows what people "
                "ask, never a fact (the user, 2026-12-03)"]
    if tier == "blocked":
        return [f"authority: {host or url!r} is not an allowed source (blocked or unknown host)"]
    if field.get("authority") == "external":
        if tier == IU_TIER:
            return [f"authority: '{key}' is a claim about the outside world; IU's own page "
                    "cannot prove it, it needs an independent official source"]
        listed = independent_fields_for(url, sources_cfg)
        if tier != INDEPENDENT_TIER or key not in listed:
            return [f"authority: {host} is not listed as an independent source for '{key}'"]
        return []
    if tier != IU_TIER:
        return [f"authority: '{key}' is about IU's own offer; only IU's own pages may back it "
                f"(not {host})"]
    return []


def marketing_problems(value: str, quote: str) -> list[str]:
    """Marketing is not a fact: a slogan in the value or the quote rejects the fact."""
    out = []
    for what, text in (("value", value), ("quote", quote)):
        m = MARKETING.search(text or "") if MARKETING else None
        if m:
            out.append(f"marketing: the {what} contains the marketing phrase {m.group(0)!r}")
    return out


def external_claim_problems(field: dict, value: str) -> list[str]:
    """An IU-authority field must not carry an outside-world claim in its value
    (e.g. funding "BAföG möglich", degree "staatlich anerkannt")."""
    if field.get("authority") == "external":
        return []
    m = EXTERNAL_WORDS.search(value or "") if EXTERNAL_WORDS else None
    if m:
        return [f"external claim: {m.group(0)!r} in a '{field['key']}' value is a claim about "
                "the outside world; it needs an independent official source"]
    legal = LEGAL_WORDS.get(field["key"])
    m = legal.search(value or "") if legal else None
    if m:
        return [f"external claim: {m.group(0)!r} states the general legal rule; that belongs in "
                "'admission_legal_basis' and needs an independent official source"]
    return []


def _norm(text) -> str:
    if text is not None and not isinstance(text, str):
        text = value_text(text)            # a structured basics value: its plain text form
    return re.sub(r"\s+", " ", text or "").strip()


def _source_dir(source_id: str, sources_dir: Path) -> Path | None:
    if not SOURCE_ID.fullmatch(str(source_id or "")):
        return None
    d = Path(sources_dir) / source_id
    return d if (d / "text.txt").exists() else None


def visible_text(source_id: str, sources_dir: Path) -> str | None:
    """The page's visible text (FAQ structured data appended by fetch is cut off)."""
    d = _source_dir(source_id, sources_dir)
    if d is None:
        return None
    return (d / "text.txt").read_text(encoding="utf-8").split(FAQ_MARKER)[0]


def _page_title(d: Path) -> str:
    """The <title> of a snapshot, for the fact record's source title ("" if none)."""
    html_path = Path(d) / "snapshot.html"
    if not html_path.exists():
        return ""
    m = re.search(r"<title[^>]*>(.*?)</title>", html_path.read_text(encoding="utf-8"),
                  re.IGNORECASE | re.DOTALL)
    return " ".join(m.group(1).split()) if m else ""


def quote_in_source(quote: str, source_id: str, sources_dir: Path) -> bool:
    """True if the quote appears word for word (spaces normalised, whole words only)
    in the visible text."""
    text, q = visible_text(source_id, sources_dir), _match_norm(quote)
    if not text or not q:
        return False
    return re.search(rf"(?<!\w){re.escape(q)}(?!\w)", _match_norm(text)) is not None


def _match_norm(text: str) -> str:
    """Spaces normalised, and no space before punctuation: text extraction puts a line
    break between page elements ("testen\n. Gebühren"), the page itself shows "testen."."""
    return re.sub(r"\s+([.,;:!?)])", r"\1", _norm(text))


def _numbers(text: str) -> set[str]:
    """Numbers in German format: "1.200" = 1200 (thousands dot), "1,5" stays a decimal."""
    out = set()
    for n in NUMBER.findall(text or ""):
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", n):
            n = n.replace(".", "")
        out.add(n)
    return out


_AMOUNT = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"
# "351 €", "351,- €", "351,– €", "€ 351", "351 EUR", "351 Euro" (case-insensitive)
EURO = re.compile(rf"(?:€|\bEUR\b|\bEuro\b)\s*({_AMOUNT})|({_AMOUNT})(?:,[-–])?\s*(?:€|EUR\b|Euro\b)",
                  re.IGNORECASE)


def _euros(text: str) -> set[str]:
    """Euro amounts, normalised like _numbers ("1.299 €" -> "1299")."""
    out: set[str] = set()
    for m in EURO.finditer(text or ""):
        out |= _numbers(m.group(1) or m.group(2))
    return out


def struck_amounts(source_id: str, sources_dir: Path) -> set[str] | None:
    """Amounts shown struck through on the page (class *line-through*, <s>, <del>,
    <strike>). On iu.de the struck price is the regular price; the other one is a promo.
    text.txt loses the styling, so this reads snapshot.html. None = no snapshot.html."""
    d = _source_dir(source_id, sources_dir)
    html_path = d / "snapshot.html" if d else None
    if not html_path or not html_path.exists():
        return None
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
    out: set[str] = set()
    for el in soup.find_all(True):
        if el.name in ("s", "del", "strike") or any("line-through" in c
                                                     for c in (el.get("class") or [])):
            out |= _numbers(el.get_text(" "))
    return out


def _rebuild_price(value: str, regular: set[str]) -> str:
    """The regular amount as written, plus what follows the last amount ("mtl.")."""
    matches = list(EURO.finditer(value))
    keep = next(m for m in matches if _numbers(m.group(1) or m.group(2)) & regular)
    return _norm(f"{keep.group(0)} {value[matches[-1].end():]}")


def _promo(value: str, quote: str, source_id: str, sources_dir: Path):
    """(problems, note, regular_value) for a price. The struck amount on the page is the
    regular price; anything else next to it is a promo. Fails closed: when the page strikes
    prices but the quote lacks the struck one, or the page cannot be read and the quote holds
    several amounts, the price is rejected (a gap is better than a promo)."""
    in_quote, in_value = _euros(quote), _euros(value)
    if not in_value:
        return [], None, None
    page_struck = struck_amounts(source_id, sources_dir)
    if not page_struck:                      # no strike-through on the page (or no page)
        if len(in_quote) >= 2 and (page_struck is None or not in_quote <= in_value):
            return [f"price: the quote holds several amounts ({', '.join(sorted(in_quote))} €) "
                    "and the page does not show which is the regular price and which a promo"], \
                None, None
        return [], None, None
    regular = page_struck & in_quote
    if not regular:
        return [f"price: the page shows struck-through prices, but the quote does not include "
                f"the struck (regular) one; {', '.join(sorted(in_value))} € may be a promo"], \
            None, None
    promo = in_quote - regular
    used_promo = in_value & promo
    if not in_value & regular:
        return [f"price: {', '.join(sorted(used_promo or in_value))} € is not the regular price; "
                f"the regular price is {', '.join(sorted(regular))} € (struck through on the page)"], \
            None, None
    note = (f"The value is the regular price ({', '.join(sorted(regular))} €, struck through on "
            f"the page). The page also shows a promo price ({', '.join(sorted(promo))} €); the "
            "promo is left off because it needs its own end date and conditions.") if promo else None
    return [], note, (_rebuild_price(value, regular) if used_promo else None)


PROMO_WORDS = re.compile(r"rabatt|aktion|\bspar(en|e)?\b|\bstatt\b|nur bis|angebot|%|reduziert"
                         r"|gutschein", re.IGNORECASE)
MARKUP_MAX = 500


def _markup(el) -> str | None:
    text = re.sub(r"\s+", " ", str(el)).strip()
    return text if len(text) <= MARKUP_MAX else None


def price_evidence(value: str, quote: str, source_id: str, sources_dir: Path) -> dict | None:
    """Why the price is the REGULAR price, for the page builder's judge (contract with the
    page builder, 2026-12-02: a price without price_kind "regular" never shows).
    - the value's amount is struck through on the page -> markup = the struck element's
      parent (regular and promo side by side);
    - nothing is struck on the page, the quote holds exactly one amount and no promo word ->
      markup = the smallest element holding that amount.
    Anything else (no snapshot.html, promo words, several amounts): None."""
    d = _source_dir(source_id, sources_dir)
    html_path = d / "snapshot.html" if d else None
    in_value = _euros(value)
    if not html_path or not html_path.exists() or not in_value:
        return None
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
    struck = [el for el in soup.find_all(True)
              if el.name in ("s", "del", "strike")
              or any("line-through" in c for c in (el.get("class") or []))]
    if struck:
        for el in struck:
            if _numbers(el.get_text(" ")) & in_value:
                markup = (_markup(el.parent) if el.parent is not None else None) or _markup(el)
                return {"price_kind": "regular", "markup": markup} if markup else None
        return None
    in_quote = _euros(quote)
    if len(in_quote) != 1 or not in_quote <= in_value or PROMO_WORDS.search(quote or ""):
        return None
    amount = next(iter(in_quote))
    holding = [el for el in soup.find_all(True) if amount in _numbers(el.get_text(" "))]
    if not holding:
        return None
    markup = _markup(min(holding, key=lambda el: len(str(el))))
    return {"price_kind": "regular", "markup": markup} if markup else None


def _page_promos(d: Path) -> list[tuple[str, set[str]]]:
    """[(promo amount, {struck amounts next to it})] on one page: an amount in the parent of a
    struck-through amount that is not struck itself."""
    html_path = d / "snapshot.html"
    if not html_path.exists():
        return []
    st = html_path.stat()
    return _page_promos_cached(str(html_path), st.st_mtime_ns, st.st_size)


@lru_cache(maxsize=4096)
def _page_promos_cached(path: str, _mtime: int, _size: int) -> tuple[tuple[str, frozenset], ...]:
    html_path = Path(path)
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
    out = []
    for el in soup.find_all(True):
        if not (el.name in ("s", "del", "strike")
                or any("line-through" in c for c in (el.get("class") or []))):
            continue
        struck = frozenset(_euros(el.get_text(" ")) or _numbers(el.get_text(" ")))
        around = _euros(el.parent.get_text(" ")) if el.parent is not None else set()
        current = around - struck
        if len(current) == 1:          # one price block: struck regular + one current amount;
            out.append((next(iter(current)), struck))   # wider containers are not read
    return tuple(out)


def _scopes_related(a: str, b: str) -> bool:
    """One page sits above the other (hub above model above variant); siblings are not."""
    a, b = a.strip("/"), b.strip("/")
    return not a or not b or a == b or b.startswith(a + "/") or a.startswith(b + "/")


def promo_elsewhere_problems(value: str, model, meta: dict, sources_dir: Path) -> list[str]:
    """A price amount that another IU page of the same programme and study-model family shows
    as the current price next to a struck (regular) one is a promo amount on every page
    (the page builder found "Ab 249 Euro" on a model page while every variant strikes 259 €;
    the user approved this rule on 2026-12-02). A page without a model counts for every family."""
    programme, in_value = meta.get("programme"), _euros(value)
    if not programme or not in_value:
        return []
    family = _family(canonical_model(model) or canonical_model(meta.get("model")) or None)
    own_url, out = meta.get("url"), []
    own_scope = page_layer(meta)[1]
    base = Path(sources_dir)
    for d in sorted(base.iterdir()) if base.exists() else []:
        m = d / "meta.json"
        if not m.exists():
            continue
        other = json.loads(m.read_text(encoding="utf-8"))
        if other.get("programme") != programme or other.get("role") not in ("hub", "model", "variant") \
                or other.get("url") == own_url:
            continue
        other_family = _family(canonical_model(other.get("model")) or None)
        if family and other_family and other_family != family:
            continue
        if not _scopes_related(own_scope, page_layer(other)[1]):   # sibling variants differ
            continue
        for amount, struck in _page_promos(d):
            if amount in in_value and amount not in struck:
                out.append(f"price: promo amount elsewhere: {other.get('url')} shows {amount} € as "
                           f"the current price next to {', '.join(sorted(struck))} € struck "
                           "through (regular); this value is not the regular price")
                return out
    return out


def price_problems(field: dict, value: str, quote: str, source_id: str,
                   sources_dir: Path) -> list[str]:
    """Only for price: never publish a promo price as the price (regular = struck through)."""
    if (field or {}).get("key") != "price":
        return []
    return _promo(value, quote, source_id, sources_dir)[0]


_NUM_WORDS = {"ein": 1, "eins": 1, "einen": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5,
              "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12}
_FOR_YEARS = re.compile(r"\b(?:für|auf)\s+(?:die\s+Dauer\s+von\s+|einen\s+Zeitraum\s+von\s+|"
                        r"weitere\s+)?(\d+|" + "|".join(_NUM_WORDS) + r")\s+Jahre?n?\b",
                        re.IGNORECASE)
_MONTHS = {m: i for i, m in enumerate(("januar", "februar", "märz", "april", "mai", "juni",
                                        "juli", "august", "september", "oktober", "november",
                                        "dezember"), 1)}
_BIS = r"\bbis\s+(?:zum\s+|einschließlich\s+|Ende\s+)?"
_UNTIL_DATE = re.compile(_BIS + r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4}|\d{2})\b", re.IGNORECASE)
_UNTIL_MONTH = re.compile(_BIS + r"(?:(\d{1,2})\.\s*)?(" + "|".join(_MONTHS) + r")\s+(\d{4})\b",
                          re.IGNORECASE)
_UNTIL_YEAR = re.compile(_BIS + r"((?:19|20)\d{2})\b(?!\s*(?:€|Euro|EUR|%))", re.IGNORECASE)
_YEAR = re.compile(r"\b(19\d{2}|20\d{2})\b")


def time_limit_problems(value: str, quote: str, today: str | None = None) -> list[str]:
    """A time-limited statement ("für fünf Jahre", "bis 2033") must still hold today, and a
    duration needs its start year in the quote: an accreditation "for five years" without a
    year could be long expired (Wissenschaftsrat 2021 case, found 2026-12-02)."""
    from datetime import date
    t = date.fromisoformat(today) if today else date.today()
    text = f"{value or ''} {quote or ''}"
    out = []
    m = _FOR_YEARS.search(text)
    if m:
        n = m.group(1)
        n = int(n) if n.isdigit() else _NUM_WORDS[n.lower()]
        years = [int(y) for y in _YEAR.findall(quote or "")]
        if not years:
            out.append(f"time: time-limited statement without a start year in the quote "
                       f"({m.group(0)!r}); it may have expired")
        elif max(years) + n <= t.year:                   # fail closed in the last year
            out.append(f"time: {m.group(0)!r} from {max(years)} ended in {max(years) + n}")
    for d in _UNTIL_DATE.finditer(text):
        year = int(d.group(3)) + (2000 if len(d.group(3)) == 2 else 0)
        try:
            end = date(year, int(d.group(2)), int(d.group(1)))
        except ValueError:
            out.append(f"time: {d.group(0)!r} is not a valid date")
            continue
        if end < t:
            out.append(f"time: valid until {end.isoformat()}, which has passed")
    for d in _UNTIL_MONTH.finditer(text):
        y, mth = int(d.group(3)), _MONTHS[d.group(2).lower()]
        if (y, mth) < (t.year, t.month):
            out.append(f"time: valid until {d.group(2)} {y}, which has passed")
    covered = {m.start() for m in _UNTIL_DATE.finditer(text)} | \
        {m.start() for m in _UNTIL_MONTH.finditer(text)}
    for y in _UNTIL_YEAR.finditer(text):
        if y.start() not in covered and int(y.group(1)) < t.year:
            out.append(f"time: valid until {y.group(1)}, which has passed")
    return out


_START_DATE = re.compile(r"\b(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\b")
_START_MONTH = re.compile(r"\b(?:(\d{1,2})\.\s*)?(" + "|".join(_MONTHS) + r")\s+(\d{4})\b",
                          re.IGNORECASE)


def valid_until(field_key: str, value: str, quote: str) -> str | None:
    """The LAST day a fact holds (ISO date), from a time limit in its value or quote; None when
    there is none (never guessed). Contract with the refresh loop (IU · 7): a fact is stale when
    valid_until < today. Earliest limit wins."""
    import calendar
    from datetime import date
    text, ends = f"{value or ''} {quote or ''}", []

    def add(y, m, d):
        try:
            ends.append(date(y, m, d))
        except ValueError:
            pass                                     # an invalid date is never a limit
    m = _FOR_YEARS.search(text)
    years = [int(y) for y in _YEAR.findall(quote or "")]
    if m and years:                                  # same rule as the time gate
        n = int(m.group(1)) if m.group(1).isdigit() else _NUM_WORDS[m.group(1).lower()]
        add(max(years) + n - 1, 12, 31)
    for d in _UNTIL_DATE.finditer(text):
        add(int(d.group(3)) + (2000 if len(d.group(3)) == 2 else 0), int(d.group(2)),
            int(d.group(1)))
    for d in _UNTIL_MONTH.finditer(text):
        y, mth = int(d.group(3)), _MONTHS[d.group(2).lower()]
        add(y, mth, int(d.group(1)) if d.group(1) else calendar.monthrange(y, mth)[1])
    covered = {x.start() for x in _UNTIL_DATE.finditer(text)} | \
        {x.start() for x in _UNTIL_MONTH.finditer(text)}
    for y in _UNTIL_YEAR.finditer(text):
        if y.start() not in covered:
            add(int(y.group(1)), 12, 31)
    if field_key == "study_start":    # a list of starts holds until its LAST start has begun
        limits, ends[:] = ends[:], []
        for d in _START_DATE.finditer(value or ""):
            add(int(d.group(3)), int(d.group(2)), int(d.group(1)))
        for d in _START_MONTH.finditer(value or ""):
            add(int(d.group(3)), _MONTHS[d.group(2).lower()], int(d.group(1) or 1))
        ends[:] = limits + ([max(ends)] if ends else [])
    return min(ends).isoformat() if ends else None


def apply_valid_until(fact: dict, today: str | None = None) -> list[str]:
    """Set (or drop) fact["valid_until"] from the fact's current value and quote; a fact that
    is already over is a problem (fail closed). Used by validate_fact, the merge re-check and
    after auto_decide trims a value, so the date always matches what the fact says."""
    from datetime import date
    until = valid_until(fact.get("field", ""), fact.get("value", ""), fact.get("quote", ""))
    if until and until < (today or date.today().isoformat()):
        return [f"time: expired, valid until {until}"]
    if until:
        fact["valid_until"] = until
    else:
        fact.pop("valid_until", None)
    return []


def subject_problems(field: dict, value: str) -> list[str]:
    """A fact about the study SUBJECT (career fields, next degrees; BERUFENET) is general
    information, never a promise about IU: its value must not name the institution
    (the user, 2026-12-02)."""
    if (field or {}).get("about") != "subject" or _INSTITUTION_WORD is None:
        return []
    if _INSTITUTION_WORD.search(value or ""):
        return [f"subject: {field['key']} is general information about the subject and must "
                "not name the university (it would read as a promise about IU)"]
    return []


def institution_problems(field: dict, quote: str, value: str | None = None) -> list[str]:
    """A fact about the institution (accreditation, recognition) must name it in the quote
    and, when given, in the value (a quote naming several universities is not enough)."""
    if (field or {}).get("about") != "institution" or INSTITUTION is None:
        return []
    out = []
    if not INSTITUTION.search(quote or ""):
        out.append(f"institution: the quote does not name the university ({', '.join(_INST)}); "
                   "the page may be about another institution")
    if value is not None and not INSTITUTION.search(value or ""):
        out.append("institution: the value does not name the university; the claim may be "
                   "about another institution")
    return out


def value_problems(field: dict, value: str, quote: str, model, source_id: str,
                   sources_dir: Path, page_model=None, today: str | None = None) -> list[str]:
    """Every gate on what the fact says (one place, used by validate_fact, proof, the merge
    re-check and after auto_decide trims a value): marketing, outside-world words in an IU
    field, study model evidence, promo price, price without a model."""
    out = marketing_problems(value, quote)
    if field and field.get("authority") == "external":   # validity of outside-world claims
        out += time_limit_problems(value, quote, today)
    if field:
        out += external_claim_problems(field, value)
        out += institution_problems(field, quote, value)
        out += subject_problems(field, value)
    out += model_claim_problems(value, model, quote, page_model)
    if not (field and field.get("key") in YES_NO_FIELDS):   # yes/no: own negation check
        out += lead_in_problems(value, quote)
    if field and field.get("key") == "price":
        out += price_problems(field, value, quote, source_id, sources_dir)
        if not model:
            out.append("price: a price needs its study model (named in the quote or the page)")
    return out


@lru_cache(maxsize=1)
def _model_pattern() -> re.Pattern:
    names = sorted({a for a in _ALIASES}, key=len, reverse=True)   # longest first
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(n).replace(r"\ ", r"\s+")
                                            for n in names) + r")(?!\w)", re.IGNORECASE)


def _models_named(text: str) -> set[str]:
    return {_ALIASES[re.sub(r"\s+", " ", m.group(1)).lower()]
            for m in _model_pattern().finditer(text or "")}


def _content_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-zÄÖÜäöüß]{4,}", text or "")]


def lead_in_problems(value: str, quote: str) -> list[str]:
    """The quote must itself cover at least one content word of the value. Page text after
    the quote may fill details for low-risk fields, but a bare lead-in ("Inhalte des Studiums
    sind unter anderem") proves nothing (fact-auditor, 2026-12-02)."""
    words = _content_words(value)
    low = (quote or "").lower()
    if words and not any(w.lower()[:5] in low for w in words):
        return ["lead-in: the quote contains none of the value's words; quote the statement "
                "itself, not only its lead-in"]
    return []


def _family(model: str | None) -> str | None:
    return None if not model else ("Fernstudium" if model.startswith("Fernstudium") else "Duales")


def model_page_model(meta: dict) -> str | None:
    """The study model an IU-wide page is about, from the URL's first path segment
    (config/fact_fields.yaml model_url_segments), e.g. /duales-studium/... = Duales Studium."""
    if meta.get("role") != "iu_wide" or meta.get("model"):
        return None
    segs = [s for s in urlsplit(meta.get("url", "")).path.split("/") if s]
    return MODEL_URL_SEGMENTS.get(segs[0]) if segs else None


def model_claim_problems(value: str, model, quote: str, page_model) -> list[str]:
    """A study model the fact names (in its value or as its model) must be in the quote,
    unless the page is that model's own page. Stops "Teilzeit I" values from quotes that
    only say "Berufsbegleitend" or "Mittleres Lerntempo"."""
    claimed = _models_named(value)
    canon = canonical_model(model) if model else None
    if canon:
        claimed.add(canon)
    own = canonical_model(page_model) if page_model else None
    missing = sorted(claimed - _models_named(quote) - ({own} if own else set()))
    return [f"claim: the fact names the study model '{m}', but the quote does not"
            for m in missing]


def numbers_missing(value: str, quote: str) -> list[str]:
    """Numbers in the value that the quote does not contain."""
    return sorted(_numbers(value) - _numbers(quote))


def _fact_id(source_id: str, field: str, model, value: str) -> str:
    short = hashlib.sha1(_norm(value).lower().encode(), usedforsecurity=False).hexdigest()[:6]
    raw = f"f_{source_id}_{field}_{model or 'all'}_{short}"
    return re.sub(r"[^A-Za-z0-9_-]", "-", raw)


def scope_problems(field: dict, meta: dict, programme: str | None = None) -> list[str]:
    """Owner-page rule (Phase B, 2026-12-03): a field is read only from the page roles in its
    owner_pages (config/fact_fields.yaml); a programme brief may prove any IU field. Used by the
    gate and by the workbench proof, so both always agree."""
    out = []
    role, owners = page_role(meta), field.get("owner_pages")
    # "other" = a snapshot without a role (fetch always sets one); external fields: the
    # authority gate already demands a listed independent host
    if owners is not None and role not in ("brief", "other") and role not in owners \
            and field.get("authority") != "external":
        out.append(f"owner: '{field['key']}' is read only from {', '.join(owners)} pages "
                   f"(config/fact_fields.yaml owner_pages); this is a {role} page")
    if programme and page_kind(meta) == "programme" and meta.get("programme") != programme:
        out.append(f"page belongs to programme {meta.get('programme')!r}, not {programme!r}")
    return out


def _fixed(f: dict) -> bool:
    """User input that is never ranked away: the programme brief, or the user's own decision."""
    return f.get("owner") == "brief" or f.get("decided_by") == "user" \
        or f.get("status") in HUMAN_STATUSES


def owner_precedence(facts: list[dict], fields: list[dict]) -> tuple[list[dict], list[dict]]:
    """Per field and study-model family, keep only the facts of the best owner role present
    (owner_pages order); the rest -> rejected with the reason. (kept, rejected).
    A fact without a model (e.g. an IU-wide rule) stands for every model, so it also competes
    in each model family of its field. Roles outside owner_pages share the last rank, so none
    of them is picked over another by chance. Brief and user facts are never ranked away."""
    by_key = {f["key"]: f for f in fields}

    def rank(f):
        owners = (by_key.get(f["field"]) or {}).get("owner_pages") or []
        return owners.index(f["owner"]) if f.get("owner") in owners else len(owners)

    best: dict[tuple, tuple[int, str | None]] = {}       # key -> (rank, role)
    ranked = [f for f in facts if not _fixed(f) and f["field"] not in COMBINE_OWNER_FIELDS]
    for f in ranked:
        fam = _family(f.get("model"))
        keys = [(f["field"], fam)]
        if fam is None:   # an all-models fact also competes in every model family
            keys += [(f["field"], _family(g.get("model"))) for g in ranked
                     if g["field"] == f["field"] and _family(g.get("model")) is not None]
        for k in keys:
            if k not in best or rank(f) < best[k][0]:
                best[k] = (rank(f), f.get("owner"))
    kept, rejected = [], []
    for f in facts:
        k = (f["field"], _family(f.get("model")))
        if _fixed(f) or f["field"] in COMBINE_OWNER_FIELDS or rank(f) <= best[k][0]:
            kept.append(f)
            continue
        rejected.append({"raw": {x: f.get(x) for x in ("field", "value", "quote", "model",
                                                       "source_id", "proposed_by")
                                 if f.get(x) is not None},
                         "problems": [f"owner: '{f['field']}' for {f.get('model') or 'all models'}"
                                      f" is read from the {best[k][1]} page; this "
                                      f"{f.get('owner')} page is not used "
                                      "(docs/fact_model.md §2)"]})
    return kept, rejected


def career_link(facts: list[dict], fields: list[dict]) -> tuple[list[dict], list[dict]]:
    """Q2 (the user, 2026-12-03), a rule for any programme: a job statistic (fields with
    needs_named_job: pay, demand, future) is kept only when its value names a job that a live
    career_fields fact (BERUFENET) names; a field with value_must_contain (pay: "Median") must
    also say that. (kept, rejected)."""
    by_key = {f["key"]: f for f in fields}
    # "Psychologe/Psychologin": each form counts, as a whole word ("Arzt" never "Arzthelfer")
    jobs = [re.compile(rf"(?<!\w){re.escape(part.strip().lower())}(?!\w)")
            for f in facts if f["field"] == "career_fields"
            and f.get("status") not in ("rejected", "conflict") and f.get("value")
            for part in _norm(f["value"]).split("/") if len(part.strip()) >= 3]
    kept, rejected = [], []
    for f in facts:
        field = by_key.get(f["field"]) or {}
        value = _norm(f.get("value")).lower()
        problems = []
        # the job is named by BERUFENET: a live career_fields fact names it, or the page was
        # reached from the job link on the BERUFENET study page (discover kind follow)
        linked = bool((f.get("source") or {}).get("about_job"))
        if field.get("needs_named_job") and not linked and not any(j.search(value) for j in jobs):
            problems.append(f"career: '{f['field']}' must name a job that BERUFENET names for "
                            "this study subject (a live career_fields fact); none is named")
        must = field.get("value_must_contain")
        if must and must.lower() not in value:
            problems.append(f"career: '{f['field']}' must be framed as the market {must} "
                            f"(\"{must} aller Vollzeitbeschäftigten im Beruf ...\")")
        if problems and not _fixed(f):
            rejected.append({"raw": {x: f.get(x) for x in ("field", "value", "quote", "model",
                                                           "source_id") if f.get(x) is not None},
                             "problems": problems})
        else:
            kept.append(f)
    return kept, rejected


# ---------------- structured values (overview-page basics, the user 2026-12-04) ----------------
# Contract: docs/superpowers/plans/2026-12-04-overview-page-basics.md "Shared contracts".
CONTACT_KINDS = ("callback", "phone", "whatsapp", "email", "advice")


def shape_problems(shape: str, value) -> list[str]:
    """The value has exactly the contract's shape (config/fact_fields.yaml value_shape)."""
    def text(x):
        return isinstance(x, str) and x.strip() != ""

    def keys(x, need):
        return isinstance(x, dict) and set(x) == set(need)
    ok = {
        "list": lambda v: isinstance(v, list) and v != [] and all(text(x) for x in v),
        "role": lambda v: keys(v, ("role", "description")) and text(v["role"])
        and text(v["description"]),
        "channels": lambda v: isinstance(v, list) and v != [] and all(
            keys(c, ("kind", "label")) and c["kind"] in CONTACT_KINDS and text(c["label"])
            for c in v),
        "rating": lambda v: keys(v, ("score", "scale", "label")) and all(text(v[k]) for k in v),
        "award": lambda v: keys(v, ("name", "year")) and text(v["name"])
        and (v["year"] is None or text(v["year"])),
    }.get(shape)
    if ok is None:
        return [f"shape: unknown value_shape {shape!r}"]
    return [] if ok(value) else [f"shape: the value is not a valid {shape!r} value: {value!r}"]


def value_text(value) -> str:
    """A plain text form of a structured value (fact statement, ids, views)."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ", ".join(value_text(v) for v in value)
    if isinstance(value, dict):
        if "role" in value and "description" in value:
            return f"{value['role']}: {value['description']}"
        if ("kind" in value or "score" in value) and "label" in value:
            return str(value["label"])
        if "name" in value:
            return str(value["name"])
    return str(value)                    # a shape it doesn't know (a rejected fact): as it is


def _leaves(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [x for v in value for x in _leaves(v)]
    if isinstance(value, dict):
        return [x for k, v in value.items() if k != "kind" and v is not None
                for x in _leaves(v)]
    return []


def _img_alts(d: Path) -> list[str]:
    html = (Path(d) / "snapshot.html")
    if not html.exists():
        return []
    soup = BeautifulSoup(html.read_text(encoding="utf-8"), "html.parser")
    return [_match_norm(i.get("alt") or "") for i in soup.find_all("img") if i.get("alt")]


def load_exceptions() -> dict:
    """Named exceptions to the source rule (config/source_rules.yaml `exceptions`)."""
    path = ROOT / "config" / "source_rules.yaml"
    return load_yaml(path).get("exceptions") or {}


def exception_problems(field: dict, url: str, name: str | None,
                       exceptions: dict | None = None) -> list[str] | None:
    """None = no exception asked (normal rules apply); [] = the named exception covers this
    fact; problems = it was asked but does not apply (wrong field or host)."""
    if not name:
        return None
    exc = (exceptions if exceptions is not None else load_exceptions()).get(name)
    if exc is None:
        return [f"exception: {name!r} is not an approved exception (config/source_rules.yaml)"]
    host = urlsplit(url or "").netloc.lower()
    out = []
    if field["key"] not in (exc.get("fields") or []):
        out.append(f"exception: {name} covers only {exc.get('fields')}, not '{field['key']}'")
    if host not in [h.lower() for h in exc.get("hosts") or []]:
        out.append(f"exception: {name} covers only pages on {exc.get('hosts')}, not {host!r}")
    return out


def structured_problems(field: dict, value, quote: str, d: Path | None, meta: dict,
                        sources_cfg: dict, exception: str | None = None,
                        exceptions: dict | None = None,
                        programme: str | None = None) -> list[str]:
    """Gates for a structured basics fact: shape; every quote part (" | ") word for word on the
    page, or for an award the page's image alt; every value word inside the quote; who may prove
    it (the normal authority rule, or the named exception for proof badges)."""
    shape = shape_problems(field["value_shape"], value)
    problems = list(shape)
    if d is None:
        return problems + ["source not found"]
    url = meta.get("url", "")
    parts = [p for p in (_match_norm(x) for x in (quote or "").split(" | ")) if p]
    if not parts:
        problems.append("quote is empty")
    page = _match_norm(visible_text(Path(d).name, Path(d).parent) or "")
    alts = _img_alts(d) if field["value_shape"] == "award" else []
    for p in parts:
        on_page = re.search(rf"(?<!\w){re.escape(p)}(?!\w)", page) is not None
        if not on_page and p not in alts:
            problems.append(f"quote not found word for word in the cited source: {p[:80]!r}")
    whole = " | ".join(parts)
    for leaf in [] if shape else _leaves(value):      # whole words: "Bonn" is not in "Bonner"
        if not re.search(rf"(?<!\w){re.escape(_match_norm(leaf))}(?!\w)", whole):
            problems.append(f"value says more than its quote: {leaf[:80]!r} is not in the quote")
    if not shape and field["value_shape"] == "channels":
        from pipeline.basics import channel_fits
        problems += [f"contact kind: {c['label']!r} does not show a {c['kind']!r} channel"
                     for c in value if not channel_fits(c["kind"], c["label"])]
    if programme is not None:
        problems += scope_problems(field, meta, programme)
    exc = exception_problems(field, url, exception, exceptions)
    if exc is None:
        problems += authority_problems(field, url, sources_cfg)
    else:
        if question_only_host(url, sources_cfg):
            problems += authority_problems(field, url, sources_cfg)
        problems += exc
    return problems


def validate_fact(raw: dict, fields: list[dict], sources_dir: Path,
                  sources_cfg: dict, programme: str | None = None,
                  today: str | None = None) -> tuple[dict | None, list[str]]:
    """Gate one proposed fact. Returns (fact, []) or (None, problems)."""
    problems = []
    by_key = {f["key"]: f for f in fields}
    field = by_key.get(raw.get("field"))
    if field is None:
        problems.append(f"unknown field: {raw.get('field')!r}")
    elif field.get("value_shape"):
        return _validate_structured(raw, field, sources_dir, sources_cfg, programme, today)
    value, quote = _norm(raw.get("value")), _norm(raw.get("quote"))
    if not value:
        problems.append("value is empty")
    if not quote:
        problems.append("quote is empty")
    elif len(quote.split()) < QUOTE_MIN_WORDS or len(quote) < QUOTE_MIN_CHARS:
        problems.append(f"quote too short (min {QUOTE_MIN_WORDS} words, "
                        f"{QUOTE_MIN_CHARS} characters): {quote!r}")
    missing = numbers_missing(value, quote)
    if value and quote and missing:
        problems.append(f"number(s) in value not in quote: {', '.join(missing)}")
    model = canonical_model(raw.get("model"))
    if model == "":
        problems.append(f"unknown study model: {raw.get('model')!r} (allowed: {MODEL_NAMES})")
    sid = raw.get("source_id")
    d = _source_dir(sid, sources_dir)
    tier, meta = None, {}
    if d is None:
        problems.append(f"source not found: {sid!r}")
        problems += marketing_problems(value, quote)
    else:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        url = meta.get("url", "")
        tier = tier_for(url, sources_cfg)       # from the URL + config, never the stored tier
        kind = page_kind(meta)
        if model is None and field and field["scope"] == "model" and meta.get("model"):
            model = canonical_model(meta["model"]) or None   # study-model page: its model
        page_family_model = model_page_model(meta)            # e.g. /duales-studium/... page
        if page_family_model and model is None:
            model = page_family_model
        elif page_family_model and model and _family(model) != _family(page_family_model):
            problems.append(f"model page: {url} is about {page_family_model}, "
                            f"but the fact names {model}")
        if model != "":
            problems += value_problems(field, value, quote, model, sid, sources_dir,
                                       meta.get("model") or page_family_model, today)
        if field:
            problems += scope_problems(field, meta, programme)
            problems += authority_problems(field, url, sources_cfg)
            # a named exception only ever covers its own fields and hosts (proof badges)
            problems += exception_problems(field, url, raw.get("exception")) or []
        elif tier == "blocked":
            problems.append(f"source not allowed (blocked/unknown host): {url}")
        if kind == "independent" and programme and meta.get("for_programme") not in (None, programme):
            problems.append(f"independent page is about programme {meta.get('for_programme')!r}")
        if quote and not quote_in_source(quote, sid, sources_dir):
            problems.append("quote not found word for word in the cited source")
    if not problems and field["key"] == "price" and not (_euros(value) & (struck_amounts(sid, sources_dir) or set())):
        problems += promo_elsewhere_problems(value, model, meta, sources_dir)
    if problems:
        return None, problems
    fact = {"id": _fact_id(sid, field["key"], model, value),
            "field": field["key"], "value": value, "quote": quote, "source_id": sid,
            "model": model, "risk": field["risk"], "tier": tier,
            "authority": field.get("authority", "iu"), "page_kind": page_kind(meta),
            "url": meta.get("url"), "fetched_at": meta.get("fetched_at"),
            "hash": meta.get("hash")}
    if field["key"] == "price":
        _p, note, regular_value = _promo(value, quote, sid, sources_dir)
        if note:
            fact["note"] = note
        if regular_value:                    # promo cut out: value = regular price only
            fact.update(value=regular_value, value_as_proposed=value,
                        id=_fact_id(sid, field["key"], model, regular_value))
        evidence = price_evidence(fact["value"], quote, sid, sources_dir)
        if evidence:                         # page builder shows only price_kind "regular"
            fact["evidence"] = evidence
    if raw.get("proposed_by"):
        fact["proposed_by"] = raw["proposed_by"]
    # contract with the page builder (2026-12-02): layer = deepest page level the fact is stated
    # for; scope = slug path under the programme ("", "fernstudium", "fernstudium/180-ects-de")
    fact["layer"], fact["scope"] = page_layer(meta)
    if meta.get("variant"):                  # e.g. 180-ects-de: never stands for another variant
        fact["variant"] = meta["variant"]
    # fact record (docs/fact_model.md §1, Phase B): statement, source, used_in, owner
    rule = _rule_by_id(meta.get("rule")) if meta.get("rule") else None
    html_path = Path(d) / "snapshot.html"
    fact, record_problems = record_fields(
        fact, meta, visible_text(sid, sources_dir) or "", sources_cfg, title=_page_title(d),
        field=field, rule=rule,
        page_html=html_path.read_text(encoding="utf-8") if rule and html_path.exists() else "")
    if record_problems:
        return None, record_problems
    expired = apply_valid_until(fact, today)
    if expired:                                            # fail closed: already over
        return None, expired
    return fact, []


def _validate_structured(raw: dict, field: dict, sources_dir: Path, sources_cfg: dict,
                         programme: str | None, today: str | None) -> tuple[dict | None, list[str]]:
    """validate_fact for a field with value_shape (structured basics value)."""
    value, quote, sid = raw.get("value"), _norm(raw.get("quote")), raw.get("source_id")
    model = canonical_model(raw.get("model"))
    problems = [] if model != "" else [f"unknown study model: {raw.get('model')!r}"]
    d = _source_dir(sid, sources_dir)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if d else {}
    problems += structured_problems(field, value, quote, d, meta, sources_cfg,
                                    raw.get("exception"), programme=programme)
    if problems:
        return None, problems
    text = value_text(value)
    fact = {"id": _fact_id(sid, field["key"], model, json.dumps(value, ensure_ascii=False,
                                                               sort_keys=True)),
            "field": field["key"], "value": value, "quote": quote, "source_id": sid,
            "model": model, "risk": field["risk"], "tier": tier_for(meta.get("url", ""), sources_cfg),
            "authority": field.get("authority", "iu"), "page_kind": page_kind(meta),
            "url": meta.get("url"), "fetched_at": meta.get("fetched_at"), "hash": meta.get("hash")}
    for k in ("proposed_by", "virtual_campus", "exception"):
        if k in raw:
            fact[k] = raw[k]
    fact["layer"], fact["scope"] = page_layer(meta)
    if meta.get("variant"):
        fact["variant"] = meta["variant"]
    # the record (statement, source, used_in, owner) is built on the text form; a proof badge
    # is shown as iu.de shows it, never "laut <publisher>" (no source names on the page)
    badge = fact.get("exception") == "proof_badge_from_iu"
    rec, record_problems = record_fields(
        {**fact, "value": text, **({"authority": "iu"} if badge else {})}, meta,
        visible_text(sid, sources_dir) or "", sources_cfg, title=_page_title(d), field=field)
    if record_problems:
        return None, record_problems
    return {**rec, "value": value, "authority": fact["authority"]}, []


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def model_offer_raws(programme: str, sources_dir: Path, source_ids=None) -> list[dict]:
    """One study_models proposal per study-model page of the programme: the page exists on the
    hub, so the model is offered (engineering decision 2026-12-02: reproducible, no LLM). The
    quote is the first sentence on the page naming the model; none -> no proposal."""
    out = []
    base = Path(sources_dir)
    for d in sorted(base.iterdir()) if base.exists() else []:
        meta_path = d / "meta.json"
        if not meta_path.exists() or (source_ids is not None and d.name not in source_ids):
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("role") != "model" or meta.get("programme") != programme:
            continue
        model = canonical_model(meta.get("model"))
        if not model:
            continue
        names = [n.lower() for n in [model, *(_MODELS.get(model) or [])]]
        for sentence in _SENTENCE_SPLIT.split(visible_text(d.name, base) or ""):
            s = re.sub(r"[ \t]+", " ", sentence).strip()
            if s and len(s) <= 300 and any(n in s.lower() for n in names):
                # the page may be about a more specific model of the family (Duales myStudium)
                fam = [m for m in _models_named(s) if _family(m) == _family(model)]
                model = max(fam, key=len) if fam else model
                out.append({"field": "study_models", "value": model, "model": model,
                            "quote": s, "source_id": d.name, "proposed_by": "rule:model_page"})
                break
    return out


def _groups(facts: list[dict]) -> dict[tuple, list[dict]]:
    """Facts that must agree: same field and model. A fact without a model (= all models)
    joins every specific model group of its field, so it is compared with each of them."""
    by_field: dict[str, list[dict]] = {}
    for f in facts:
        if f["field"] not in OPTION_LIST_FIELDS:
            by_field.setdefault(f["field"], []).append(f)
    groups: dict[tuple, list[dict]] = {}
    for field, fs in by_field.items():
        general = [f for f in fs if not f.get("model") and not f.get("variant")]
        models = sorted({f["model"] for f in fs if f.get("model")})
        # a variant-page fact without a model is compared only within its own variant
        for v in sorted({f["variant"] for f in fs if not f.get("model") and f.get("variant")}):
            groups[(field, None, v)] = [f for f in fs if not f.get("model")
                                        and f.get("variant") == v] + general
        if not models and not any(k[0] == field for k in groups):
            groups[(field, None, None)] = general
        for m in models:
            # page layers (the user, 2026-12-02): a variant (e.g. 180 ECTS) is compared only
            # with itself, its model page and all-model facts, never with another variant
            model_level = [f for f in fs if f.get("model") == m and not f.get("variant")]
            variants = sorted({f["variant"] for f in fs if f.get("model") == m and f.get("variant")})
            if not variants:
                groups[(field, m, None)] = model_level + general
            for v in variants:
                groups[(field, m, v)] = ([f for f in fs if f.get("model") == m
                                          and f.get("variant") == v] + model_level + general)
    return groups


MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september",
          "oktober", "november", "dezember")
_NEG = re.compile(r"\b(kein\w*|nicht|ohne|verzicht\w*|entf[äa]llt)\b", re.I)


_UNIT_NUM_WORDS = {"ein": "1", "eine": "1", "einen": "1", "einem": "1", "eins": "1", "zwei": "2",
              "drei": "3", "vier": "4", "fünf": "5", "sechs": "6", "sieben": "7", "acht": "8",
              "neun": "9", "zehn": "10", "elf": "11", "zwölf": "12"}
_NUM_WORD_UNIT = re.compile(r"\b(" + "|".join(_UNIT_NUM_WORDS) + r")\s+(?=(woche|monat|jahr|semester|tag)\w*)",
                            re.I)


def _markers(value: str, field: str = "") -> frozenset:
    """What can contradict: numbers (also "vier Wochen" = 4), month names, and for yes/no
    fields the polarity."""
    value = _NUM_WORD_UNIT.sub(lambda m: _UNIT_NUM_WORDS[m.group(1).lower()] + " ", value or "")
    low = (value or "").lower()
    months = {m for m in MONTHS if re.search(rf"\b{m}\b", low)}
    pol = set()
    if field in YES_NO_FIELDS:
        pol = {"pol:neg" if _NEG.search(low) else "pol:pos"}
    return frozenset(_numbers(value) | months | pol)


def detect_conflicts(facts: list[dict]) -> list[dict]:
    """Same field and model, values that contradict: different numbers (36 vs 48 Monate),
    different months (Oktober vs April) or yes vs no (mit NC vs ohne NC). Extra detail is no
    contradiction ("Oktober 2027" vs "1. Oktober 2027"); wording alone is a variant."""
    out = []
    for (field, model, variant), group in _groups(facts).items():
        sets = [_markers(f["value"], field) for f in group]
        # contradiction = two values where neither one's markers contain the other's
        if any(not (x <= y or y <= x) for i, x in enumerate(sets) for y in sets[i + 1:]):
            out.append({"field": field, "model": model, "variant": variant,
                        "values": sorted({_norm(f["value"]) for f in group}),
                        "fact_ids": [f["id"] for f in group]})
    return out


def find_variants(facts: list[dict]) -> list[dict]:
    """Same field and model, same numbers, different wording. Listed for information only:
    the numbers agree, so every variant is accepted."""
    conflict_ids = {i for c in detect_conflicts(facts) for i in c["fact_ids"]}
    out = []
    for (field, model, variant), group in _groups(facts).items():
        group = [f for f in group if f["id"] not in conflict_ids]
        values = sorted({_norm(f["value"]).lower() for f in group})
        if len(values) > 1:
            out.append({"field": field, "model": model, "variant": variant, "values": values,
                        "fact_ids": [f["id"] for f in group]})
    return out



def review_reasons(fact: dict, conflict_ids: set) -> list[str]:
    """Why a fact waits for the user. Since 2026-12-02 the pipeline decides everything it can:
    only an unresolved conflict is left."""
    return ["conflict"] if fact["id"] in conflict_ids else []


def decide_status(fact: dict, conflict_ids: set) -> str:
    """'conflict' (waits for the user) or 'auto_accepted' (the pipeline decided)."""
    return "conflict" if fact["id"] in conflict_ids else "auto_accepted"


def _gap_reason(field: dict, facts: list[dict], rejected: list[dict],
                checked: dict | None = None, waiting: dict | None = None,
                unfetched: dict | None = None, no_source: dict | None = None) -> str:
    key = field["key"]
    mine = [r for r in rejected if (r.get("raw") or {}).get("field") == key]
    problems = [p for r in mine for p in r.get("problems", [])]
    if any(f["field"] == key and f.get("status") == "conflict" for f in facts):
        return "sources contradict each other and none outranks the other"
    if field.get("authority") == "external":
        iu_only = any("IU's own page cannot prove" in p for p in problems)
        extra = []
        ind_rejected = [p for r in mine for p in r.get("problems", [])
                        if not str((r.get("raw") or {}).get("source_id", "")).startswith("src_iu-de")]
        if ind_rejected:
            extra.append("independent proposals rejected: " + ind_rejected[0])
        if (no_source or {}).get(key):
            extra.append("no source by rule: " + "; ".join(no_source[key]))
        if (unfetched or {}).get(key):
            extra.append("listed but not fetched yet: " + ", ".join(unfetched[key]))
        if iu_only:
            extra.append("only IU's own pages say it")
        tail = ("; " + "; ".join(extra)) if extra else ""
        if (waiting or {}).get(key):
            w = waiting[key][0]
            return (f"waiting for hand-saved source: open {w['url']} in a browser, save the page "
                    f"as {w['file']} and run the facts step again{tail}")
        if (checked or {}).get(key):
            return (f"independent source checked ({', '.join(checked[key])}), no matching "
                    f"statement{tail}")
        if iu_only and not (unfetched or {}).get(key) and not (no_source or {}).get(key):
            return ("only IU's own pages say this; it needs an independent official source, "
                    "and none was found")
        return "no independent official source checked" + tail
    if problems:
        return "proposed, but every proposal failed the checks: " + problems[0]
    return "not found in sources"


def gaps(programme_facts: list[dict], fields: list[dict], rejected: list[dict] | None = None,
         checked: dict | None = None, waiting: dict | None = None,
         unfetched: dict | None = None, no_source: dict | None = None) -> list[dict]:
    """Every field without a usable fact (conflicts and rejected facts do not count)."""
    present = {f["field"] for f in programme_facts
               if f.get("status") not in ("conflict", "rejected")}
    return [{"field": f["key"], "label": f["label"], "question": f["question"],
             "authority": f.get("authority", "iu"), "risk": f.get("risk"),
             "reason": _gap_reason(f, programme_facts, rejected or [], checked, waiting,
                                   unfetched, no_source)}
            for f in fields if f["key"] not in present]


def fields_for_source(meta: dict, fields: list[dict], sources_cfg: dict) -> list[dict]:
    """The fields an extractor should look for on this page: an independent page only the
    external fields its host is listed for; a variant page only sources.yaml
    layers.variant_fields (reset 2026-12-02: the overview takes price, duration, ECTS and trial
    month from one variant page per study model, nothing else); every other page all fields."""
    if meta.get("role") in ("brief", "baseline", "questions"):
        return []   # brief: by rule; baseline and question-only forums: never a source
    fields = [f for f in fields if not f.get("value_shape")]   # basics: read by rule only
    if page_kind(meta) != "independent":
        only = (sources_cfg.get("layers") or {}).get("variant_fields")
        if meta.get("role") == "variant" and only:
            return [f for f in fields if f["key"] in set(only)]
        # job statistics name a BERUFENET job and only official statistics prove them: an IU
        # page is never asked for them (Phase B, 2026-12-03)
        return [f for f in fields if not f.get("needs_named_job")]
    listed = independent_fields_for(meta.get("url", ""), sources_cfg)
    by_rule = set(_rule_extract_specs().get(meta.get("rule"), {}))   # read by rule, not LLM
    return [f for f in fields if f["key"] in listed and f["key"] not in by_rule]


@lru_cache(maxsize=1)
def _rules_by_id() -> dict:
    from pipeline.discover import load_rules
    return {r["id"]: r for r in load_rules()}     # an invalid rules file raises, never hidden


def _rule_by_id(rule_id: str) -> dict | None:
    """The source rule (config/source_rules.yaml) that found a page, for its data_as_of_pattern."""
    return _rules_by_id().get(rule_id)


def _rule_extract_specs(rules: list[dict] | None = None) -> dict:
    """{rule id: {field: spec}} from config/source_rules.yaml `extract`."""
    if rules is None:
        from pipeline.discover import load_rules
        rules = load_rules()
    return {r["id"]: r.get("extract") or {} for r in rules}


def _programme(slug: str) -> dict:
    from pipeline import registry
    return registry.programme(slug, ROOT) or {}


def _programme_name(slug: str) -> str | None:
    return _programme(slug).get("name")


def _programme_degree(slug: str) -> str | None:
    return _programme(slug).get("degree")


def rule_extract_raws(programme: str, sources_dir: Path, rules: list[dict] | None = None,
                      source_ids=None, programme_name: str | None = None,
                      degree: str | None = None) -> list[dict]:
    """Proposals read by rule from independent pages a source rule found for this programme, or
    from shared official pages (for every programme): one per line matching the rule's
    line_pattern (quote = the whole line, word for word). Spec options (2026-12-03):
    join_next: n -> the line plus the next n lines, joined by a space (a list on the page);
    needs_programme_name: true -> only if the matched value names the programme (its name
    without a bracketed suffix such as "(dual)"); degrees: [bachelor] -> only for programmes of
    that level (config degree_levels)."""
    specs, out = _rule_extract_specs(rules), []
    base = Path(sources_dir)
    name = re.sub(r"\s*\([^)]*\)\s*$", "", programme_name or _programme_name(programme) or "")
    if degree is None:
        degree = _programme_degree(programme)
    for d in sorted(base.iterdir()) if base.exists() else []:
        meta_path = d / "meta.json"
        if not meta_path.exists() or (source_ids is not None and d.name not in source_ids):
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("role") != "independent" or meta.get("for_programme") not in (None, programme):
            continue
        lines = [re.sub(r"\s+", " ", ln).strip()
                 for ln in (visible_text(d.name, base) or "").splitlines()]
        lines = [ln for ln in lines if ln]
        for key, spec in specs.get(meta.get("rule"), {}).items():
            if spec.get("degrees") and degree_level(degree) not in spec["degrees"]:
                continue
            pattern = re.compile(spec["line_pattern"])
            n = int(spec.get("join_next") or 0)
            for i in range(len(lines)):
                ln = " ".join(lines[i:i + 1 + n])
                m = pattern.match(ln)
                if not m:
                    continue
                value = m.group("value").strip()
                if spec.get("needs_programme_name") and not (
                        name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", value, re.I)):
                    continue
                out.append({"field": key, "value": value, "quote": ln, "model": None,
                            "source_id": d.name, "proposed_by": f"rule:{meta.get('rule')}"})
    return out


def independent_checked(programme: str, sources_dir: Path, sources_cfg: dict,
                        selected: set[str] | None = None, rules: dict | None = None) -> dict:
    """{field: [source ids]} of the independent snapshots that could prove it for this
    programme (host listed for the field; page for all programmes or this one). With
    `selected`, only pages this run's discovery chose (hand-saved pages always count).
    A page counts only for the fields of the rule that found it, or the fields its hand-saved
    entry names (2026-12-03: the KMK admission page was shown as "checked" for
    state_recognition)."""
    if rules is None:
        rules = _rules_by_id()
    out: dict[str, list[str]] = {}
    for d in sorted(Path(sources_dir).iterdir()) if Path(sources_dir).exists() else []:
        m = d / "meta.json"
        if not m.exists():
            continue
        meta = json.loads(m.read_text(encoding="utf-8"))
        if meta.get("role") != "independent" or meta.get("for_programme") not in (None, programme):
            continue
        if (selected is not None and meta.get("fetch_method") != "hand-saved"
                and meta.get("url") not in selected):
            continue
        keys = independent_fields_for(meta.get("url", ""), sources_cfg)
        about = (rules.get(meta["rule"]) or {}).get("fields") if meta.get("rule") else \
            meta.get("fields")
        if about is not None:
            keys = [k for k in keys if k in set(about)]
        for key in keys:
            out.setdefault(key, []).append(d.name)
    return out


_OK = ("auto_accepted", "approved")


def _iu_wide(f: dict) -> bool:
    return f.get("owner") in ("iu_wide", "independent") or f.get("page_kind") in ("iu", "independent")


def offered_models(facts: list[dict]) -> list[str]:
    """The study models the programme offers: named in the accepted study_models facts of the
    programme's OWN pages. Without one: the models of its own pages' accepted facts. An IU-wide
    fact never adds a model (fact check 2026-12-07: the general dual-study FAQ made a
    Fernstudium-only programme look dual)."""
    own = [f for f in facts if f.get("status") in _OK and not _iu_wide(f)]
    out: set[str] = set()
    for f in own:
        if f.get("field") == "study_models":
            out |= _models_named(f.get("value", ""))
            if canonical_model(f.get("model")):
                out.add(canonical_model(f["model"]))
    own_models = {canonical_model(f["model"]) for f in own if canonical_model(f.get("model"))}
    # the models of the programme's own pages are offered too, except the bare family name a
    # page gets from its URL segment (/duales-studium/ = "Duales Studium") when study_models
    # already names another model of that family (a myStudium-only programme)
    families, url_names = {_family(o) for o in out}, set(MODEL_URL_SEGMENTS.values())
    out |= {m for m in own_models
            if m in out or m not in url_names or _family(m) not in families}
    order = {m: i for i, m in enumerate(MODEL_NAMES)}          # config order reads best
    return sorted(out, key=lambda m: (order.get(m, len(order)), m))


def _related(a: str, b: str) -> bool:
    """The same model, or one is a sub-model of the other ("Fernstudium" / "Fernstudium
    Vollzeit")."""
    return a == b or a.startswith(b + " ") or b.startswith(a + " ")


def model_is_offered(model: str, offered: list[str]) -> bool:
    return any(_related(model, o) for o in offered)


FAMILY_WIDE_FIELDS = set(read_yaml(FIELDS_PATH).get("family_wide_fields") or [])


def model_fact_problem(fact: dict, offered: list[str]) -> str | None:
    """Why an IU-wide fact is not for this programme, or None. A fact without a model, or from
    the programme's own pages, is always for it. An IU-wide fact about a model the programme
    doesn't offer: out when the programme offers nothing of that family; within the family only
    family_wide_fields stay (config/fact_fields.yaml)."""
    model = canonical_model(fact.get("model"))
    if not model or not _iu_wide(fact) or not offered or model_is_offered(model, offered):
        return None
    names = ", ".join(offered)
    if _family(model) not in {_family(m) for m in offered}:
        return f"IU-wide fact about {model}; this programme offers only {names}"
    if fact.get("field") in FAMILY_WIDE_FIELDS:
        return None
    return f"IU-wide fact about {model} ({fact.get('field')}); this programme offers {names}"


def model_gaps(facts: list[dict], fields: list[dict], offered: list[str]) -> list[dict]:
    """Gaps per study model for high-risk, model-scoped fields: a model the programme offers
    without an accepted fact for it (or for its family, or for all models). A family
    ("Fernstudium") is not checked itself when its sub-models ("Fernstudium Vollzeit") are
    offered."""
    order = {m: i for i, m in enumerate(MODEL_NAMES)}
    offered = sorted(set(offered), key=lambda m: (order.get(m, len(order)), m))
    leaves = [m for m in offered if not any(o != m and o.startswith(m + " ") for o in offered)]
    out = []
    for fld in fields:
        if fld.get("scope") != "model" or fld.get("risk") != "high":
            continue
        models = [f.get("model") for f in facts
                  if f.get("field") == fld["key"] and f.get("status") in _OK]
        for leaf in leaves:
            if not any(m is None or m == leaf or leaf.startswith(m + " ") for m in models):
                out.append({"field": fld["key"], "model": leaf, "label": fld["label"],
                            "reason": "no accepted fact for this study model"})
    return out


def independent_unfetched(programme: str, sources_dir: Path, sources_cfg: dict) -> dict:
    """{field: [hosts]} listed for the field in independent_fields with no snapshot at all for
    this programme: the gap is "not checked yet", never "nothing found"."""
    have = {urlsplit(json.loads((d / "meta.json").read_text(encoding="utf-8")).get("url", ""))
            .netloc.lower()
            for d in (Path(sources_dir).iterdir() if Path(sources_dir).exists() else [])
            if (d / "meta.json").exists()
            and json.loads((d / "meta.json").read_text(encoding="utf-8")).get("role")
            not in ("search", "baseline")}
    out: dict[str, list[str]] = {}
    for host, keys in (sources_cfg.get("independent_fields") or {}).items():
        if host not in have:
            for key in keys or []:
                out.setdefault(key, []).append(host)
    return out


def waiting_for_hand_saved(programme: str, sources_dir: Path, sources_cfg: dict) -> dict:
    """{field: [{url, file}]} for hand-saved pages whose snapshot does not exist yet."""
    from pipeline.fetch import source_id
    out: dict[str, list[dict]] = {}
    for page in sources_cfg.get("hand_saved_pages") or []:
        if page.get("programme") not in (None, programme):
            continue
        if (Path(sources_dir) / source_id(page["url"]) / "meta.json").exists():
            continue
        for key in page.get("fields") or []:
            out.setdefault(key, []).append({"url": page["url"], "file": page["file"]})
    return out


def _settle(facts: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Mark conflicts and variants (first pass; pipeline.fact_decide.auto_decide then settles
    conflicts by rank and logs every decision). Returns facts, conflicts, variants."""
    conflicts = detect_conflicts(facts)
    conflict_ids = {i for c in conflicts for i in c["fact_ids"]}
    variants = find_variants(facts)
    for f in facts:
        if not (f.get("decided_by") or f.get("status") in HUMAN_STATUSES):
            f["review_reasons"] = review_reasons(f, conflict_ids)
            f["status"] = decide_status(f, conflict_ids)
    return facts, conflicts, variants


def build_fact_file(programme: str, raws: list[dict], fields: list[dict], sources_dir: Path,
                    sources_cfg: dict, selected: set[str] | None = None) -> dict:
    """All proposed facts → accepted facts (with status), conflicts, gaps, rejected."""
    facts, rejected, seen = [], [], set()
    for raw in raws:
        fact, problems = validate_fact(raw, fields, sources_dir, sources_cfg, programme)
        if problems:
            rejected.append({"raw": raw, "problems": problems})
        elif fact["id"] in seen:
            rejected.append({"raw": raw, "problems": ["duplicate of an accepted fact"]})
        else:
            seen.add(fact["id"])
            facts.append({**fact, "programme": programme})
    facts, not_owner = owner_precedence(facts, fields)     # one owner page per field
    facts, no_job = career_link(facts, fields)             # Q2: job named by BERUFENET
    rejected += not_owner + no_job
    facts, conflicts, variants = _settle(facts)
    checked = independent_checked(programme, sources_dir, sources_cfg, selected)
    waiting = waiting_for_hand_saved(programme, sources_dir, sources_cfg)
    unfetched = independent_unfetched(programme, sources_dir, sources_cfg)
    return {"programme": programme, "facts": facts, "conflicts": conflicts,
            "variants": variants,
            "gaps": gaps(facts, fields, rejected, checked, waiting, unfetched),
            "rejected": rejected, "independent_checked": checked,
            "waiting_for_hand_saved": waiting, "independent_unfetched": unfetched,
            "model_gaps": model_gaps(facts, fields, offered_models(facts))}


def _regate(fact: dict, by_key: dict, sources_cfg: dict, sources_dir: Path) -> list[str]:
    """Rules that changed since a fact was saved: an old fact, even one a human decided, must
    pass the authority and value gates again. The source is read from its snapshot now, never
    from the url stored on the fact."""
    field = by_key.get(fact.get("field"))
    if field is None:
        if any(f["key"] == fact.get("field") for f in load_fields()):
            return [f"field {fact.get('field')!r} does not apply to this programme's degree "
                    "(config/fact_fields.yaml degrees)"]
        return [f"unknown field: {fact.get('field')!r}"]
    d = _source_dir(fact.get("source_id"), sources_dir)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if d else {}
    if not meta.get("url"):
        return [f"source {fact.get('source_id')!r} not found; the fact cannot be proven now"]
    fact.setdefault("owner", page_role(meta))       # facts saved before Phase B have none
    if field.get("value_shape"):
        return structured_problems(field, fact.get("value"), fact.get("quote", ""), d, meta,
                                   sources_cfg, fact.get("exception"),
                                   programme=fact.get("programme"))
    out = authority_problems(field, meta["url"], sources_cfg)
    out += scope_problems(field, meta, fact.get("programme"))     # owner pages (Phase B)
    out += value_problems(field, fact.get("value", ""), fact.get("quote", ""),
                          fact.get("model"), fact["source_id"], sources_dir, meta.get("model") or model_page_model(meta))
    if field["key"] == "price" and not (_euros(fact.get("value", "")) &
                                        (struck_amounts(fact["source_id"], sources_dir) or set())):
        out += promo_elsewhere_problems(fact.get("value", ""), fact.get("model"), meta, sources_dir)
    out += apply_valid_until(fact)          # old facts get the date, a passed one is dropped
    return out


def merge_with_previous(new_doc: dict, old_doc: dict | None, fields: list[dict] | None = None,
                        failed_sources: list[str] | None = None,
                        sources_cfg: dict | None = None,
                        sources_dir: Path | None = None) -> dict:
    """A rerun must not erase human decisions (approved / rejected / edited in the workbench).

    - Decided facts from the old file win over the same id in the new run.
    - Decided facts the new run did not find again are kept and marked not_refound.
    - Facts from sources that failed this run are carried over unchanged.
    - Old facts (decided or carried) that fail today's authority or marketing rules are
      dropped and listed in rejected.
    - Everything else: the new run wins. Conflicts and gaps are recomputed on the result
      (rejected facts count for neither).
    """
    if not old_doc:
        return new_doc
    fields = fields if fields is not None else load_fields()
    by_key = {f["key"]: f for f in fields}
    if sources_cfg is None:
        sources_cfg = sources_config()
    sources_dir = Path(sources_dir or ROOT / "data" / "sources")
    failed = set(failed_sources or [])
    old_facts = old_doc.get("facts", [])
    decided = {f["id"]: f for f in old_facts
               if f.get("decided_by") or f.get("status") in HUMAN_STATUSES}
    rejected = list(new_doc.get("rejected", []))
    facts = []

    def keep(f: dict) -> bool:
        problems = _regate(f, by_key, sources_cfg, sources_dir)
        if problems:
            rejected.append({"raw": f, "problems": ["rule changed: " + p for p in problems]})
        return not problems

    for f in new_doc.get("facts", []):
        kept = decided.get(f["id"])
        if kept:                    # same value found again: the page's current quote counts
            kept = {**kept, "quote": f.get("quote", kept.get("quote"))}
        if kept and keep(kept):
            facts.append({k: v for k, v in kept.items() if k != "not_refound"})
        elif not kept:
            facts.append(f)
    ids = {f["id"] for f in new_doc.get("facts", [])}
    for f in old_facts:
        from pipeline.user_proof import PREFIX as USER_PREFIX
        if f["id"] in ids or str(f.get("source_id", "")).startswith(USER_PREFIX):
            continue          # a fact from a user-approved link (F24, cut by F25) is dropped
        if f["id"] in decided:
            if keep(f):
                facts.append({**f, "not_refound": True})
        elif f.get("source_id") in failed:
            if keep(f):
                facts.append(f)
        else:
            continue
        ids.add(f["id"])
    live = [f for f in facts if f.get("status") != "rejected"]
    dead = [f for f in facts if f.get("status") == "rejected"]
    live, not_owner = owner_precedence(live, fields)     # carried-over facts too (Phase B)
    live, no_job = career_link(live, fields)
    rejected += not_owner + no_job
    live, conflicts, variants = _settle(live)
    out = {**new_doc, "facts": live + dead, "conflicts": conflicts, "variants": variants,
           "rejected": rejected}
    out["gaps"] = gaps(live, fields, rejected, new_doc.get("independent_checked"),
                       new_doc.get("waiting_for_hand_saved"), new_doc.get("independent_unfetched"),
                       new_doc.get("discovery_none"))
    return out


KIND_TEXT = {"programme": "the programme's own IU page", "iu": "an IU-wide page",
             "independent": "an independent official source"}


LIVE = ("auto_accepted", "approved")


def fact_count(doc: dict) -> dict:
    """Overview facts (Q5, ~28-32 per programme): one statement per field with a live fact.
    slots = statements + gaps (what a full programme could show). Never blocks a page."""
    budget = _RULES.get("overview_budget") or {}
    live = [f for f in doc.get("facts", []) if f.get("status") in LIVE]
    statements = len({f["field"] for f in live})
    lo, hi = budget.get("min"), budget.get("max")
    status = ("below" if lo is not None and statements < lo else
              "above" if hi is not None and statements > hi else "in range")
    return {"statements": statements, "values": len(live),
            "slots": statements + len({g["field"] for g in doc.get("gaps", [])}),
            "min": lo, "max": hi, "status": status}


def render_report(doc: dict, open_exceptions: list[dict] | None = None) -> str:
    """The proof for a programme's facts (no sources list on the page; Stefan 2026-12-02):
    every accepted fact with its quote, page and date, every gap and rejection with its
    reason. Written to data/facts/<slug>.report.md."""
    facts = [f for f in doc.get("facts", []) if f.get("status") == "auto_accepted"]
    c = fact_count(doc)
    lines = [f"# Fact report: {doc.get('programme')}", "",
             f"Overview facts: {c['statements']} of {c['slots']} possible statements "
             f"({c['values']} live values) · target {c['min']}–{c['max']} · {c['status']}", "",
             f"{len(facts)} accepted facts · {len(doc.get('gaps', []))} gaps · "
             f"{len(doc.get('conflicts', []))} unresolved conflicts · "
             f"{len(doc.get('rejected', []))} rejected proposals", "",
             "Rule: IU's own pages prove only IU's own offer; outside-world claims need an "
             "independent official source; marketing is not a fact.", "", "## Accepted facts", ""]
    for f in sorted(facts, key=lambda f: (f["field"], f.get("model") or "")):
        pub = (f.get("source") or {}).get("publisher")
        lines.append(f"- **{f['field']}**{' (' + f['model'] + ')' if f.get('model') else ''}: "
                     f"{f.get('statement') or f['value']}  \n  „{f['quote']}“ — "
                     f"{(pub + ', ') if pub else ''}{f.get('url') or f['source_id']}, "
                     f"{(f.get('fetched_at') or '')[:10]}, {KIND_TEXT.get(f.get('page_kind'), '?')}")
    lines += ["", "## Gaps (stay off the page)", ""]
    lines += [f"- **{g['field']}** ({g.get('authority')}): {g['reason']}" for g in doc.get("gaps", [])]
    lines += ["", "## Gaps per study model", ""]
    lines += [f"- **{g['field']}** ({g['model']}): {g['reason']}"
              for g in doc.get("model_gaps", [])] or ["- none"]
    lines += ["", "## Open exceptions (wait for the user)", ""]
    lines += [f"- {e.get('exception_kind')}: {e['subject']} — {e['reason']}"
              for e in open_exceptions or []] or ["- none"]
    lines += ["", "## Unresolved conflicts", ""]
    lines += [f"- **{c['field']}** ({c['model']}): {' vs. '.join(c['values'])}"
              for c in doc.get("conflicts", [])] or ["- none"]
    decided = [f for f in doc.get("facts", []) if f.get("status") == "rejected"]
    lines += ["", "## Rejected by the decision step", ""]
    lines += [f"- {f['field']}: {f['value']!r} ({f['source_id']}) — "
              f"{f.get('decision_reason') or 'see data/decisions'}" for f in decided] or ["- none"]
    lines += ["", "## Rejected proposals (failed the gates)", ""]
    for r in doc.get("rejected", []):
        raw = r.get("raw") or {}
        lines.append(f"- {raw.get('field')}: {raw.get('value')!r} ({raw.get('source_id')}) — "
                     + "; ".join(r.get("problems") or []))
    return "\n".join(lines) + "\n"


def render_summary(slugs: list[str], facts_dir: Path) -> str:
    """One table for all programmes (fields x programmes): number of accepted facts, or the
    gap's reason, so programmes built by the same rules can be compared."""
    fields = load_fields()
    docs = {}
    for slug in slugs:
        f = Path(facts_dir) / f"{safe_slug(slug)}.json"
        docs[slug] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    lines = ["# Facts for all programmes", "",
             "Same rules for every programme (config/fact_fields.yaml, config/sources.yaml, "
             "config/source_rules.yaml). Number = accepted facts; otherwise the gap's reason.", "",
             "| field | authority | " + " | ".join(slugs) + " |",
             "|---|---|" + "---|" * len(slugs)]
    for fld in fields:
        row = []
        for slug in slugs:
            d = docs[slug]
            if fld["key"] not in {x["key"] for x in fields_for_degree(fields, d.get("degree"))}:
                row.append("n/a")                    # field does not apply to this degree
                continue
            n = sum(1 for f in d.get("facts", []) if f.get("field") == fld["key"]
                    and f.get("status") in ("auto_accepted", "approved"))
            gap = next((g for g in d.get("gaps", []) if g["field"] == fld["key"]), None)
            row.append(str(n) if n else ("gap: " + gap["reason"][:90].replace("|", "/")
                                         if gap else "–"))
        lines.append(f"| {fld['key']} | {fld.get('authority', 'iu')} | " + " | ".join(row) + " |")
    lines += ["", "## Totals", "",
              "| programme | accepted | gaps | per-model gaps | open exceptions |", "|---|---|---|---|---|"]
    for slug in slugs:
        d = docs[slug]
        acc = sum(1 for f in d.get("facts", []) if f.get("status") in ("auto_accepted", "approved"))
        lines.append(f"| {slug} | {acc} | {len(d.get('gaps', []))} | "
                     f"{len(d.get('model_gaps', []))} | {d.get('open_exceptions', '–')} |")
    return "\n".join(lines) + "\n"

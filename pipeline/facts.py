"""Fact gates (Handover §3.2–3.5, §8): quote in source, authority, marketing, conflicts, gaps.

Everything here is code, not judgement: an agent proposes facts, these functions decide
whether a fact may exist. A field without a valid fact becomes a gap, never a guess.

Authority rule (Stefan, 2026-12-02): IU's own pages prove only IU's own offer. Claims about
the outside world need an independent official source listed for that field in
config/sources.yaml. Marketing phrases are not facts. The pipeline decides on its own and
writes every decision with its reason to the decision log (log_decisions); only conflicts
it cannot settle and gaps in high-risk fields reach the user as exceptions.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml

from urllib.parse import urlsplit

from pipeline.decisions import append_decision, latest, load_decisions, open_exceptions
from pipeline.fetch import tier_for

ROOT = Path(__file__).resolve().parent.parent
FIELDS_PATH = ROOT / "config" / "fact_fields.yaml"
SOURCE_ID = re.compile(r"^src_[a-z0-9_-]+$")
FAQ_MARKER = "=== FAQ"
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
HUMAN_STATUSES = {"approved", "rejected"}


def load_fields(path: Path | None = None) -> list[dict]:
    return yaml.safe_load(Path(path or FIELDS_PATH).read_text(encoding="utf-8"))["fields"]


def load_rules(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or FIELDS_PATH).read_text(encoding="utf-8"))["rules"]


_RULES = load_rules()
QUOTE_MIN_WORDS = _RULES["quote_min_words"]
QUOTE_MIN_CHARS = _RULES["quote_min_chars"]
BOTH_PAGE_KINDS = set(_RULES["both_page_kinds"])        # IU rules: programme or IU-wide pages
OPTION_LIST_FIELDS = set(_RULES["option_list_fields"])  # options side by side, never compared
IU_TIER, INDEPENDENT_TIER = 1, 2
RANK = {"independent": 3, "programme": 2, "iu": 1}      # conflict winner: highest rank


def _phrase_pattern(phrases: list[str]) -> re.Pattern | None:
    """Case-insensitive, whole words; spaces inside a phrase are optional before "%"."""
    parts = []
    for ph in phrases:
        gap = r"\s*" if "%" in ph else r"\s+"           # "100 %" also matches "100%"
        esc = gap.join(re.escape(w) for w in ph.split())
        parts.append(rf"(?<!\w){esc}(?!\w)")
    return re.compile("|".join(parts), re.IGNORECASE) if parts else None


MARKETING = _phrase_pattern(_RULES.get("marketing_phrases") or [])
EXTERNAL_WORDS = _phrase_pattern(_RULES.get("external_claim_words") or [])
_MODELS = yaml.safe_load(FIELDS_PATH.read_text(encoding="utf-8"))["study_models"]
MODEL_NAMES = list(_MODELS)
_ALIASES = {re.sub(r"\s+", " ", a).strip().lower(): name
            for name, aliases in _MODELS.items() for a in [name, *aliases]}


def canonical_model(model) -> str | None:
    """Fixed study model name for a given spelling; None stays None; unknown -> ''."""
    if model is None or not str(model).strip():
        return None
    key = re.sub(r"\s+", " ", str(model).replace("-", " ")).strip().lower()
    return _ALIASES.get(key, "")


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


def authority_problems(field: dict, url: str, sources_cfg: dict) -> list[str]:
    """Who may prove this field (Stefan, 2026-12-02). iu fields: only IU's own pages (tier 1).
    external fields: only a tier-2 host listed for exactly this field. Tier 3 backs nothing."""
    tier = tier_for(url, sources_cfg)
    host = urlsplit(url).netloc.lower()
    key = field["key"]
    if tier == "blocked":
        return [f"authority: {host or url!r} is not an allowed source (blocked or unknown host)"]
    if field.get("authority") == "external":
        if tier == IU_TIER:
            return [f"authority: '{key}' is a claim about the outside world; IU's own page "
                    "cannot prove it, it needs an independent official source"]
        listed = (sources_cfg.get("independent_fields") or {}).get(host) or []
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
    if field.get("authority") == "external" or not EXTERNAL_WORDS:
        return []
    m = EXTERNAL_WORDS.search(value or "")
    if not m:
        return []
    return [f"external claim: {m.group(0)!r} in a '{field['key']}' value is a claim about the "
            "outside world; it needs an independent official source"]


def _norm(text: str) -> str:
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


EURO = re.compile(r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)\s*(?:€|Euro\b|EUR\b)")


def _euros(text: str) -> set[str]:
    """Euro amounts, normalised like _numbers ("1.299 €" -> "1299")."""
    return set().union(*[_numbers(m) for m in EURO.findall(text or "")]) if text else set()


def struck_amounts(source_id: str, sources_dir: Path) -> set[str]:
    """Amounts shown struck through on the page (class *line-through*, <s>, <del>,
    <strike>). On iu.de the struck price is the regular price; the other one is a promo.
    text.txt loses the styling, so this reads snapshot.html."""
    d = _source_dir(source_id, sources_dir)
    html_path = d / "snapshot.html" if d else None
    if not html_path or not html_path.exists():
        return set()
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
    out: set[str] = set()
    for el in soup.find_all(True):
        if el.name in ("s", "del", "strike") or any("line-through" in c
                                                     for c in (el.get("class") or [])):
            out |= _numbers(el.get_text(" "))
    return out


def _promo(value: str, quote: str, source_id: str, sources_dir: Path):
    """(problems, note) for a price whose quote holds more than one euro amount."""
    in_quote, in_value = _euros(quote), _euros(value)
    if len(in_quote) < 2 or in_quote <= in_value:
        return [], None
    regular = struck_amounts(source_id, sources_dir) & in_quote
    promo = in_quote - regular
    if not regular:
        return [f"price: the value drops a price from the quote ({', '.join(sorted(in_quote - in_value))} €); "
                "the page does not show which is the regular price and which a promo"], None
    used_promo = in_value & promo
    if used_promo:
        return [f"price: {', '.join(sorted(used_promo))} € is a promo price; the regular price "
                f"is {', '.join(sorted(regular))} € (struck through on the page)"], None
    if not in_value & regular:
        return [f"price: the value keeps neither the regular price "
                f"({', '.join(sorted(regular))} €) nor a promo"], None
    return [], (f"Promo on the page: {', '.join(sorted(promo))} € instead of the regular "
                f"{', '.join(sorted(regular))} €; not used because a promo needs its own "
                "end date and conditions.")


def price_problems(field: dict, value: str, quote: str, source_id: str,
                   sources_dir: Path) -> list[str]:
    """Only for price: never publish a promo price as the price (regular = struck through)."""
    if (field or {}).get("key") != "price":
        return []
    return _promo(value, quote, source_id, sources_dir)[0]


def _model_pattern() -> re.Pattern:
    names = sorted({a for a in _ALIASES}, key=len, reverse=True)   # longest first
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(n).replace(r"\ ", r"\s+")
                                            for n in names) + r")(?!\w)", re.IGNORECASE)


def _models_named(text: str) -> set[str]:
    return {_ALIASES[re.sub(r"\s+", " ", m.group(1)).lower()]
            for m in _model_pattern().finditer(text or "")}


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
    short = hashlib.sha1(_norm(value).lower().encode()).hexdigest()[:6]
    raw = f"f_{source_id}_{field}_{model or 'all'}_{short}"
    return re.sub(r"[^A-Za-z0-9_-]", "-", raw)


def scope_problems(field: dict, meta: dict, programme: str | None = None) -> list[str]:
    """Page-kind rule (§3.2): which kind of page may back which field. Used by the gate and
    by the workbench proof, so both always agree."""
    out, kind = [], page_kind(meta)
    both = field["key"] in BOTH_PAGE_KINDS
    if not both and kind == "iu" and field["scope"] in ("programme", "model"):
        out.append(f"scope: '{field['key']}' is a programme fact; IU-wide pages may not back it")
    if not both and kind == "programme" and field["scope"] == "iu":
        out.append(f"scope: '{field['key']}' is an IU-wide fact; only IU-wide pages may back it")
    if programme and kind == "programme" and meta.get("programme") != programme:
        out.append(f"page belongs to programme {meta.get('programme')!r}, not {programme!r}")
    return out


def validate_fact(raw: dict, fields: list[dict], sources_dir: Path,
                  sources_cfg: dict, programme: str | None = None) -> tuple[dict | None, list[str]]:
    """Gate one proposed fact. Returns (fact, []) or (None, problems)."""
    problems = []
    by_key = {f["key"]: f for f in fields}
    field = by_key.get(raw.get("field"))
    if field is None:
        problems.append(f"unknown field: {raw.get('field')!r}")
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
    problems += marketing_problems(value, quote)
    if field:
        problems += external_claim_problems(field, value)
    model = canonical_model(raw.get("model"))
    if model == "":
        problems.append(f"unknown study model: {raw.get('model')!r} (allowed: {MODEL_NAMES})")
    sid = raw.get("source_id")
    d = _source_dir(sid, sources_dir)
    tier, meta = None, {}
    if d is None:
        problems.append(f"source not found: {sid!r}")
    else:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        url = meta.get("url", "")
        tier = tier_for(url, sources_cfg)       # from the URL + config, never the stored tier
        kind = page_kind(meta)
        problems += model_claim_problems(value, model, quote, meta.get("model"))
        if field:
            problems += price_problems(field, value, quote, sid, sources_dir)
        if model is None and field and field["scope"] == "model" and meta.get("model"):
            model = canonical_model(meta["model"]) or None   # study-model page: its model
        if field:
            problems += scope_problems(field, meta, programme)
            problems += authority_problems(field, url, sources_cfg)
        elif tier == "blocked":
            problems.append(f"source not allowed (blocked/unknown host): {url}")
        if kind == "independent" and programme and meta.get("for_programme") not in (None, programme):
            problems.append(f"independent page is about programme {meta.get('for_programme')!r}")
        if quote and not quote_in_source(quote, sid, sources_dir):
            problems.append("quote not found word for word in the cited source")
    if problems:
        return None, problems
    fact = {"id": _fact_id(sid, field["key"], model, value),
            "field": field["key"], "value": value, "quote": quote, "source_id": sid,
            "model": model, "risk": field["risk"], "tier": tier,
            "authority": field.get("authority", "iu"), "page_kind": page_kind(meta),
            "url": meta.get("url"), "fetched_at": meta.get("fetched_at"),
            "hash": meta.get("hash")}
    if field["key"] == "price":
        note = _promo(value, quote, sid, sources_dir)[1]
        if note:
            fact["note"] = note
    return fact, []


def raw_id(raw: dict) -> str:
    """Stable id for a proposed fact (also for rejected ones), for the decision log."""
    return _fact_id(str(raw.get("source_id") or "none"), str(raw.get("field") or "none"),
                    raw.get("model"), str(raw.get("value") or ""))


def _groups(facts: list[dict]) -> dict[tuple, list[dict]]:
    """Facts that must agree: same field and model. A fact without a model (= all models)
    joins every specific model group of its field, so it is compared with each of them."""
    by_field: dict[str, list[dict]] = {}
    for f in facts:
        if f["field"] not in OPTION_LIST_FIELDS:
            by_field.setdefault(f["field"], []).append(f)
    groups: dict[tuple, list[dict]] = {}
    for field, fs in by_field.items():
        general = [f for f in fs if not f.get("model")]
        models = sorted({f["model"] for f in fs if f.get("model")})
        if not models:
            groups[(field, None)] = general
        for m in models:
            groups[(field, m)] = [f for f in fs if f.get("model") == m] + general
    return groups


def detect_conflicts(facts: list[dict]) -> list[dict]:
    """Same field and model, different NUMBERS (e.g. 36 vs 48 Monate). Wording alone is
    not a conflict: that is a variant (see find_variants)."""
    out = []
    for (field, model), group in _groups(facts).items():
        with_numbers = [f for f in group if _numbers(f["value"])]
        sets = [frozenset(_numbers(f["value"])) for f in with_numbers]
        # a contradiction = two values where neither one's numbers contain the other's
        # ("Oktober 2027" vs "1. Oktober 2027" adds detail; "36" vs "48 Monate" contradicts)
        if any(not (x <= y or y <= x) for i, x in enumerate(sets) for y in sets[i + 1:]):
            out.append({"field": field, "model": model,
                        "values": sorted({_norm(f["value"]) for f in with_numbers}),
                        "fact_ids": [f["id"] for f in with_numbers]})
    return out


def find_variants(facts: list[dict]) -> list[dict]:
    """Same field and model, same numbers, different wording. Listed for information only:
    the numbers agree, so every variant is accepted."""
    conflict_ids = {i for c in detect_conflicts(facts) for i in c["fact_ids"]}
    out = []
    for (field, model), group in _groups(facts).items():
        group = [f for f in group if f["id"] not in conflict_ids]
        values = sorted({_norm(f["value"]).lower() for f in group})
        if len(values) > 1:
            out.append({"field": field, "model": model, "values": values,
                        "fact_ids": [f["id"] for f in group]})
    return out



def _contradict(a: frozenset, b: frozenset) -> bool:
    """Two number sets contradict when neither contains the other ("Oktober 2027" vs
    "1. Oktober 2027" adds detail; "36" vs "48 Monate" contradicts)."""
    return not (a <= b or b <= a)


def resolve_by_rank(facts: list[dict]) -> tuple[list[dict], list[dict]]:
    """Conflicts are settled by rank: independent > programme page > IU-wide page.
    When the top-ranked facts of a group agree, lower-ranked facts that contradict them are
    overruled. Returns (kept facts, overruled entries for doc["rejected"])."""
    overruled: dict[str, dict] = {}
    for c in detect_conflicts(facts):
        group = [f for f in facts if f["id"] in set(c["fact_ids"]) and f["id"] not in overruled]
        top = max(RANK.get(f.get("page_kind"), 0) for f in group)
        winners = [f for f in group if RANK.get(f.get("page_kind"), 0) == top]
        nums = [frozenset(_numbers(f["value"])) for f in winners]
        if any(_contradict(x, y) for i, x in enumerate(nums) for y in nums[i + 1:]):
            continue                               # same rank, different numbers: unresolved
        for f in group:
            if f in winners:
                continue
            if any(_contradict(frozenset(_numbers(f["value"])), n) for n in nums):
                w = winners[0]
                overruled[f["id"]] = {"raw": f, "problems": [
                    f"overruled: {f.get('page_kind')} page says {f['value']!r}, the "
                    f"higher-ranked {w.get('page_kind')} page says {w['value']!r}"]}
    return [f for f in facts if f["id"] not in overruled], list(overruled.values())


def review_reasons(fact: dict, conflict_ids: set, variant_ids: set | None = None,
                   audit_every: int | None = None) -> list[str]:
    """Why a fact waits for the user. Since 2026-12-02 the pipeline decides everything it can:
    only an unresolved conflict is left. (variant_ids, audit_every: kept for old callers.)"""
    return ["conflict"] if fact["id"] in conflict_ids else []


def decide_status(fact: dict, conflict_ids: set, audit_every: int | None = None,
                  variant_ids: set | None = None) -> str:
    """'conflict' (waits for the user) or 'auto_accepted' (the pipeline decided)."""
    return "conflict" if fact["id"] in conflict_ids else "auto_accepted"


def _gap_reason(field: dict, facts: list[dict], rejected: list[dict]) -> str:
    key = field["key"]
    mine = [r for r in rejected if (r.get("raw") or {}).get("field") == key]
    problems = [p for r in mine for p in r.get("problems", [])]
    if any(f["field"] == key and f.get("status") == "conflict" for f in facts):
        return "sources contradict each other and none outranks the other"
    if field.get("authority") == "external":
        if any("IU's own page cannot prove" in p for p in problems):
            return ("only IU's own pages say this; it needs an independent official source, "
                    "and none was found")
        return "no independent official source found"
    if problems:
        return "proposed, but every proposal failed the checks: " + problems[0]
    return "not found in sources"


def gaps(programme_facts: list[dict], fields: list[dict],
         rejected: list[dict] | None = None) -> list[dict]:
    """Every field without a usable fact (conflicts and rejected facts do not count)."""
    present = {f["field"] for f in programme_facts
               if f.get("status") not in ("conflict", "rejected")}
    return [{"field": f["key"], "label": f["label"], "question": f["question"],
             "authority": f.get("authority", "iu"), "risk": f.get("risk"),
             "reason": _gap_reason(f, programme_facts, rejected or [])}
            for f in fields if f["key"] not in present]


def _settle(facts: list[dict]) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Rank conflicts, then mark what is left. Returns facts, overruled, conflicts, variants."""
    facts, overruled = resolve_by_rank(facts)
    conflicts = detect_conflicts(facts)
    conflict_ids = {i for c in conflicts for i in c["fact_ids"]}
    variants = find_variants(facts)
    for f in facts:
        if not (f.get("decided_by") or f.get("status") in HUMAN_STATUSES):
            f["review_reasons"] = review_reasons(f, conflict_ids)
            f["status"] = decide_status(f, conflict_ids)
    return facts, overruled, conflicts, variants


def build_fact_file(programme: str, raws: list[dict], fields: list[dict], sources_dir: Path,
                    sources_cfg: dict) -> dict:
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
    facts, overruled, conflicts, variants = _settle(facts)
    rejected += overruled
    return {"programme": programme, "facts": facts, "conflicts": conflicts,
            "variants": variants, "gaps": gaps(facts, fields, rejected), "rejected": rejected}


def _regate(fact: dict, by_key: dict, sources_cfg: dict) -> list[str]:
    """Rules that changed since a fact was saved (authority, marketing): an old fact,
    even one a human decided, must pass them again."""
    field = by_key.get(fact.get("field"))
    if field is None:
        return [f"unknown field: {fact.get('field')!r}"]
    out = marketing_problems(fact.get("value", ""), fact.get("quote", ""))
    out += external_claim_problems(field, fact.get("value", ""))
    url = fact.get("url")
    if url:
        out += authority_problems(field, url, sources_cfg)
    elif field.get("authority") == "external" and fact.get("tier") != INDEPENDENT_TIER:
        out.append(f"authority: '{field['key']}' needs an independent official source")
    elif field.get("authority") != "external" and fact.get("tier") != IU_TIER:
        out.append(f"authority: '{field['key']}' is about IU's own offer; only IU's own pages")
    return out


def merge_with_previous(new_doc: dict, old_doc: dict | None, fields: list[dict] | None = None,
                        failed_sources: list[str] | None = None,
                        sources_cfg: dict | None = None) -> dict:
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
        sources_cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    failed = set(failed_sources or [])
    old_facts = old_doc.get("facts", [])
    decided = {f["id"]: f for f in old_facts
               if f.get("decided_by") or f.get("status") in HUMAN_STATUSES}
    rejected = list(new_doc.get("rejected", []))
    facts = []

    def keep(f: dict) -> bool:
        problems = _regate(f, by_key, sources_cfg)
        if problems:
            rejected.append({"raw": f, "problems": ["rule changed: " + p for p in problems]})
        return not problems

    for f in new_doc.get("facts", []):
        kept = decided.get(f["id"])
        if kept and keep(kept):
            facts.append({k: v for k, v in kept.items() if k != "not_refound"})
        elif not kept:
            facts.append(f)
    ids = {f["id"] for f in new_doc.get("facts", [])}
    for f in old_facts:
        if f["id"] in ids:
            continue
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
    live, overruled, conflicts, variants = _settle(live)
    rejected += overruled
    out = {**new_doc, "facts": live + dead, "conflicts": conflicts, "variants": variants,
           "rejected": rejected}
    out["gaps"] = gaps(live, fields, rejected)
    return out


# ---------- decision log (docs/decision_log.md) ----------

KIND_TEXT = {"programme": "the programme's own IU page", "iu": "an IU-wide page",
             "independent": "an independent official source"}


def _accept_reason(f: dict) -> str:
    where = KIND_TEXT.get(f.get("page_kind"), "its source")
    who = ("IU is the authority for its own offer" if f.get("authority") != "external"
           else "the source is independent and listed for this field")
    return f"Quote found word for word on {where}; {who}; no contradicting source."


def log_decisions(doc: dict, decisions_dir: Path, slug: str, fields: list[dict]) -> list[dict]:
    """Write one decision per fact, rejected proposal and gap, plus the exceptions
    (unresolved conflicts, gaps in high-risk fields). Writes nothing that is already the
    current decision, so a rerun with the same result adds no lines."""
    existing = load_decisions(decisions_dir, slug)
    current = latest(existing)
    open_exc = {(d["subject"], d.get("exception_kind")) for d in open_exceptions(existing)}
    by_key = {f["key"]: f for f in fields}
    written = []

    def write(subject, action, reason, evidence, kind=None):
        if kind:
            if (subject, kind) in open_exc:
                return
            open_exc.add((subject, kind))
        else:
            prev = current.get(subject)
            if prev and prev["action"] == action and prev["reason"] == reason:
                return
        rec = append_decision(decisions_dir, slug, step="facts", subject=subject,
                              action=action, reason=reason, evidence=evidence,
                              who="pipeline", exception_kind=kind)
        current[subject] = rec if not kind else current.get(subject)
        written.append(rec)

    for f in doc.get("facts", []):
        if f.get("status") != "auto_accepted":
            continue
        write(f["id"], "accept", _accept_reason(f),
              {k: f.get(k) for k in ("field", "model", "value", "quote", "url", "source_id",
                                     "tier", "authority", "page_kind", "fetched_at", "hash")})
    for r in doc.get("rejected", []):
        raw = r.get("raw") or {}
        problems = r.get("problems") or ["failed the checks"]
        write(raw.get("id") or raw_id(raw), "reject", "Rejected: " + "; ".join(problems) + ".",
              {"problems": problems,
               **{k: raw.get(k) for k in ("field", "model", "value", "quote", "source_id")}})
    for c in doc.get("conflicts", []):
        write(f"conflict:{c['field']}:{c['model']}", "exception",
              f"Sources contradict each other for '{c['field']}' and none outranks the other: "
              + " vs. ".join(c["values"]) + ". The field stays off the page until the user decides.",
              {"values": c["values"], "fact_ids": c["fact_ids"]}, kind="unresolved_conflict")
    for g in doc.get("gaps", []):
        field = by_key.get(g["field"], {})
        write(g["field"], "gap", f"No usable fact: {g['reason']}. The field stays off the page.",
              {"authority": g.get("authority"), "question": g.get("question"),
               "risk": field.get("risk")})
        if field.get("risk") == "high":
            write(g["field"], "exception",
                  f"High-risk field '{g['field']}' has no usable fact ({g['reason']}).",
                  {"authority": g.get("authority"), "rule": "risk: high in config/fact_fields.yaml"},
                  kind="top_fact_gap")
    return written


def render_report(doc: dict) -> str:
    """The proof for a programme's facts (no sources list on the page; Stefan 2026-12-02):
    every accepted fact with its quote, page and date, every gap and rejection with its
    reason. Written to data/facts/<slug>.report.md."""
    facts = [f for f in doc.get("facts", []) if f.get("status") == "auto_accepted"]
    lines = [f"# Fact report: {doc.get('programme')}", "",
             f"{len(facts)} accepted facts · {len(doc.get('gaps', []))} gaps · "
             f"{len(doc.get('conflicts', []))} unresolved conflicts · "
             f"{len(doc.get('rejected', []))} rejected proposals", "",
             "Rule: IU's own pages prove only IU's own offer; outside-world claims need an "
             "independent official source; marketing is not a fact.", "", "## Accepted facts", ""]
    for f in sorted(facts, key=lambda f: (f["field"], f.get("model") or "")):
        lines.append(f"- **{f['field']}**{' (' + f['model'] + ')' if f.get('model') else ''}: "
                     f"{f['value']}  \n  „{f['quote']}“ — {f.get('url') or f['source_id']}, "
                     f"{(f.get('fetched_at') or '')[:10]}, {KIND_TEXT.get(f.get('page_kind'), '?')}")
    lines += ["", "## Gaps (stay off the page)", ""]
    lines += [f"- **{g['field']}** ({g.get('authority')}): {g['reason']}" for g in doc.get("gaps", [])]
    lines += ["", "## Unresolved conflicts", ""]
    lines += [f"- **{c['field']}** ({c['model']}): {' vs. '.join(c['values'])}"
              for c in doc.get("conflicts", [])] or ["- none"]
    lines += ["", "## Rejected proposals", ""]
    for r in doc.get("rejected", []):
        raw = r.get("raw") or {}
        lines.append(f"- {raw.get('field')}: {raw.get('value')!r} ({raw.get('source_id')}) — "
                     + "; ".join(r.get("problems") or []))
    return "\n".join(lines) + "\n"

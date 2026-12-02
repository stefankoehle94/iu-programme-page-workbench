"""Fact gates (Handover §3.2–3.5, §8): quote in source, allowed source, conflicts, review rules, gaps.

Everything here is code, not judgement: an agent proposes facts, these functions decide
whether a fact may exist. A field without a valid fact becomes a gap, never a guess.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml

from pipeline.fetch import tier_for

ROOT = Path(__file__).resolve().parent.parent
FIELDS_PATH = ROOT / "config" / "fact_fields.yaml"
SOURCE_ID = re.compile(r"^src_[a-z0-9_-]+$")
FAQ_MARKER = "=== FAQ"
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
HUMAN_STATUSES = {"approved"}   # only a person approves; "rejected" is also set by the pipeline (2026-12-02)


def load_fields(path: Path | None = None) -> list[dict]:
    return yaml.safe_load(Path(path or FIELDS_PATH).read_text(encoding="utf-8"))["fields"]


def load_rules(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or FIELDS_PATH).read_text(encoding="utf-8"))["rules"]


_RULES = load_rules()
QUOTE_MIN_WORDS = _RULES["quote_min_words"]
QUOTE_MIN_CHARS = _RULES["quote_min_chars"]
TIER2_QUESTIONS = set(_RULES["tier2_questions"])   # §3.2: tier 2 = career and market context
AUDIT_EVERY = _RULES["audit_every"]
BOTH_PAGE_KINDS = set(_RULES["both_page_kinds"])
OPTION_LIST_FIELDS = set(_RULES["option_list_fields"])
YES_NO_FIELDS = set(_RULES.get("yes_no_fields", []))  # options side by side, never compared  # IU rules: programme or IU-wide pages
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
    """'programme' (the programme's own pages), 'iu' (IU-wide pages) or 'external'."""
    if meta.get("programme"):
        return "programme"
    if meta.get("role") == "iu_wide":
        return "iu"
    return "external"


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
    model = canonical_model(raw.get("model"))
    if model == "":
        problems.append(f"unknown study model: {raw.get('model')!r} (allowed: {MODEL_NAMES})")
    sid = raw.get("source_id")
    d = _source_dir(sid, sources_dir)
    tier = None
    if d is None:
        problems.append(f"source not found: {sid!r}")
    else:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        url = meta.get("url", "")
        tier = tier_for(url, sources_cfg)       # from the URL + config, never the stored tier
        kind = page_kind(meta)
        if model is None and field and field["scope"] == "model" and meta.get("model"):
            model = canonical_model(meta["model"]) or None   # study-model page: its model
        if field:
            problems += scope_problems(field, meta, programme)
        if tier == "blocked":
            problems.append(f"source not allowed (blocked/unknown host): {url}")
        elif tier != 1 and field and field["question"] not in TIER2_QUESTIONS:
            problems.append(f"tier {tier} source may not back a '{field['key']}' fact")
        if quote and not quote_in_source(quote, sid, sources_dir):
            problems.append("quote not found word for word in the cited source")
    if problems:
        return None, problems
    fact = {"id": _fact_id(sid, field["key"], model, value),
            "field": field["key"], "value": value, "quote": quote, "source_id": sid,
            "model": model, "risk": field["risk"], "tier": tier}
    return fact, []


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


MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september",
          "oktober", "november", "dezember")
_NEG = re.compile(r"\b(kein\w*|nicht|ohne|verzicht\w*|entf[äa]llt)\b", re.I)


def _markers(value: str, field: str = "") -> frozenset:
    """What can contradict: numbers, month names, and for yes/no fields the polarity."""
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
    for (field, model), group in _groups(facts).items():
        sets = [_markers(f["value"], field) for f in group]
        # contradiction = two values where neither one's markers contain the other's
        if any(not (x <= y or y <= x) for i, x in enumerate(sets) for y in sets[i + 1:]):
            out.append({"field": field, "model": model,
                        "values": sorted({_norm(f["value"]) for f in group}),
                        "fact_ids": [f["id"] for f in group]})
    return out


def find_variants(facts: list[dict]) -> list[dict]:
    """Same field and model, same numbers, different wording: Stefan confirms "same meaning?"."""
    conflict_ids = {i for c in detect_conflicts(facts) for i in c["fact_ids"]}
    out = []
    for (field, model), group in _groups(facts).items():
        group = [f for f in group if f["id"] not in conflict_ids]
        values = sorted({_norm(f["value"]).lower() for f in group})
        if len(values) > 1:
            out.append({"field": field, "model": model, "values": values,
                        "fact_ids": [f["id"] for f in group]})
    return out


def review_reasons(fact: dict, conflict_ids: set, variant_ids: set | None = None,
                   audit_every: int = AUDIT_EVERY) -> list[str]:
    """Why a fact needs Stefan (§3.5), as codes; empty = may be auto-accepted.
    The workbench turns the codes into plain words (app/review.py)."""
    out = []
    if fact["id"] in conflict_ids:
        out.append("conflict")                 # numbers contradict another fact
    if fact["id"] in (variant_ids or set()):
        out.append("same_meaning")             # same field, different wording
    if fact.get("risk") == "high":
        out.append("high_risk")
    if fact.get("tier") != 1:
        out.append("not_tier1")
    if not out and int(hashlib.sha1(fact["id"].encode()).hexdigest(), 16) % audit_every == 0:
        out.append("audit")                    # random-looking but repeatable 1-in-N sample
    return out


def decide_status(fact: dict, conflict_ids: set, audit_every: int = AUDIT_EVERY,
                  variant_ids: set | None = None) -> str:
    """§3.5: auto-accept only tier-1, low-risk, conflict-free facts outside the audit sample."""
    reasons = review_reasons(fact, conflict_ids, variant_ids, audit_every)
    if "conflict" in reasons:
        return "conflict"
    return "needs_review" if reasons else "auto_accepted"


def gaps(programme_facts: list[dict], fields: list[dict]) -> list[dict]:
    present = {f["field"] for f in programme_facts}
    return [{"field": f["key"], "label": f["label"], "question": f["question"],
             "reason": "not found in sources"} for f in fields if f["key"] not in present]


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
    conflicts = detect_conflicts(facts)
    conflict_ids = {i for c in conflicts for i in c["fact_ids"]}
    variants = find_variants(facts)
    variant_ids = {i for v in variants for i in v["fact_ids"]}
    for f in facts:
        f["review_reasons"] = review_reasons(f, conflict_ids, variant_ids)
        f["status"] = decide_status(f, conflict_ids, variant_ids=variant_ids)
    return {"programme": programme, "facts": facts, "conflicts": conflicts,
            "variants": variants, "gaps": gaps(facts, fields), "rejected": rejected}


def merge_with_previous(new_doc: dict, old_doc: dict | None, fields: list[dict] | None = None,
                        failed_sources: list[str] | None = None) -> dict:
    """A rerun must not erase human decisions (approved / rejected / edited in the workbench).

    - Decided facts from the old file win over the same id in the new run.
    - Decided facts the new run did not find again are kept and marked not_refound.
    - Facts from sources that failed this run are carried over unchanged.
    - Everything else: the new run wins. Conflicts and gaps are recomputed on the result
      (rejected facts count for neither).
    """
    if not old_doc:
        return new_doc
    failed = set(failed_sources or [])
    old_facts = old_doc.get("facts", [])
    decided = {f["id"]: f for f in old_facts
               if f.get("decided_by") or f.get("status") in HUMAN_STATUSES}
    facts = []
    for f in new_doc.get("facts", []):
        kept = decided.get(f["id"])
        facts.append({k: v for k, v in kept.items() if k != "not_refound"} if kept else f)
    ids = {f["id"] for f in facts}
    for f in old_facts:
        if f["id"] in ids:
            continue
        if f["id"] in decided:
            facts.append({**f, "not_refound": True})
        elif f.get("source_id") in failed:
            facts.append(f)
        else:
            continue
        ids.add(f["id"])
    out = {**new_doc, "facts": facts}
    live = [f for f in facts if f.get("status") != "rejected"]
    out["conflicts"] = detect_conflicts(live)
    out["variants"] = find_variants(live)
    conflict_ids = {i for c in out["conflicts"] for i in c["fact_ids"]}
    variant_ids = {i for v in out["variants"] for i in v["fact_ids"]}
    for f in facts:                     # Stefan's decisions stay; everything else is re-judged
        if not (f.get("decided_by") or f.get("status") in HUMAN_STATUSES) and "risk" in f:
            f["review_reasons"] = review_reasons(f, conflict_ids, variant_ids)
            f["status"] = decide_status(f, conflict_ids, variant_ids=variant_ids)
    if fields is not None:
        out["gaps"] = gaps(live, fields)
    return out

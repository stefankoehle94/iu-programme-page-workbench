"""Fact review queue (Stefan, 2026-12-02): what needs review, WHY, most important first.

Pure functions over a fact file (data/facts/<slug>.json); the workbench draws the cards.
"""
from __future__ import annotations

import re
from pathlib import Path

from pipeline.facts import _match_norm, visible_text

REASON_TEXT = {
    "conflict": "Numbers contradict another fact for the same field and study model.",
    "same_meaning": "Several facts say this in different words: do they mean the same?",
    "high_risk": "High-risk field (price, duration, ECTS, admission…): always checked by you.",
    "not_tier1": "Not from an official tier-1 source.",
    "audit": "Random spot check (1 in 20): the gates passed it, you confirm they were right.",
    "not_refound": "Not found again in the latest run; your earlier decision is kept.",
    "needs_source": "The quote no longer matches its page after an edit: needs a new source.",
    "unknown": "Reason unknown (fact file from before reasons were stored): re-run facts.",
}
ORDER = {"conflict": 0, "needs_source": 1, "high_risk": 1, "same_meaning": 2, "not_tier1": 3,
         "audit": 4, "not_refound": 5, "unknown": 6}
OPEN = {"needs_review", "conflict", "needs_source"}
STOP = {"und", "oder", "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "mit",
        "für", "von", "bei", "nach", "auch", "nur", "ist", "sind", "wird", "werden", "als",
        "auf", "aus", "zum", "zur", "im", "in", "an", "am", "je", "pro", "bis", "ab", "mind",
        # common paraphrase words that add no information
        "möglich", "plus", "alternativ", "zusätzlich", "jeweils", "sowie", "bzw"}


def _is_open(f: dict) -> bool:
    return f.get("status") in OPEN and not f.get("decided_by")


def _codes(f: dict) -> list[str]:
    if f.get("status") == "needs_source":
        return ["needs_source"]
    return f.get("review_reasons") or ["unknown"]


def _priority(facts: list[dict]) -> int:
    codes = {c for f in facts for c in _codes(f)}
    return min(ORDER.get(c, 9) for c in codes)


def review_queue(doc: dict) -> list[dict]:
    """Open facts as cards: conflicts and same-meaning groups together, then single facts.
    Each card: kind, field, model, facts, why (plain words). Sorted most important first."""
    open_facts = {f["id"]: f for f in doc.get("facts", []) if _is_open(f)}
    used: set[str] = set()
    items = []
    for kind, groups in (("conflict", doc.get("conflicts", [])),
                         ("same_meaning", doc.get("variants", []))):
        for g in groups:
            fs = [open_facts[i] for i in g["fact_ids"] if i in open_facts and i not in used]
            if len(fs) < 2:
                continue
            used |= {f["id"] for f in fs}
            items.append({"kind": kind, "field": g["field"], "model": g.get("model"),
                          "facts": fs})
    for fid, f in open_facts.items():
        if fid not in used:
            items.append({"kind": "single", "field": f["field"], "model": f.get("model"),
                          "facts": [f]})
    for it in items:
        codes = []
        for f in it["facts"]:
            for c in _codes(f):
                if c not in codes:
                    codes.append(c)
        codes.sort(key=lambda c: ORDER.get(c, 9))
        it["why"] = [REASON_TEXT.get(c, c) for c in codes]
        it["priority"] = _priority(it["facts"])
    kind_rank = {"conflict": 0, "single": 1, "same_meaning": 1}
    items.sort(key=lambda it: (it["priority"], kind_rank[it["kind"]], it["field"],
                               it.get("model") or ""))
    return items


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-zÄÖÜäöüß]{4,}", text or "") if w.lower() not in STOP]


# "Deinen Master", "zum Masterstudium": the fact is about a Master programme. "Bachelor oder
# Master", "Mastercard", "nach dem Bachelor den Master" are not.
MASTER = re.compile(r"\b(Deinen|Dein|einen|zum|ins|im|für den)\s+Master(studium|studiengang|"
                    r"programm)?\b")
NEGATION = re.compile(r"\b(kein|keine|keinen|keiner|nicht|ohne)\b", re.I)


def value_warnings(fact: dict, degree: str, context: str | None = None) -> list[str]:
    """Coded warnings shown on a card (they never decide, Stefan does).
    context = page text around the quote. It counts only for low-risk fields; high-risk
    values must be covered by the quote itself."""
    out = []
    quote = fact.get("quote") or ""
    known = quote if fact.get("risk") == "high" else f"{quote} {context or ''}"
    extra = [w for w in _words(fact.get("value")) if w.lower()[:5] not in known.lower()]
    if extra:
        out.append("The value says more than the quote: " + ", ".join(dict.fromkeys(extra)))
    if NEGATION.search(fact.get("value") or "") and not NEGATION.search(known):
        out.append("The value says no/not, but the page text does not.")
    is_bachelor = (degree or "").upper().startswith("B")
    if is_bachelor and MASTER.search(f"{fact.get('value', '')} {quote}"):
        out.append("Mentions a Master programme, but this page is a Bachelor.")
    return out


def quote_context(quote: str, source_id: str, sources_dir: Path, width: int = 160):
    """(before, quote, after) from the page's visible text, or None if not found."""
    text = visible_text(source_id, sources_dir)
    if not text:
        return None
    page, q = _match_norm(text), _match_norm(quote)
    m = re.search(rf"(?<!\w){re.escape(q)}(?!\w)", page)
    if not m:
        return None
    return page[max(0, m.start() - width):m.start()], m.group(0), page[m.end():m.end() + width]


# ---------- proof + recommendation (Stefan, 2026-12-02: trust through proof, minimum review) --

def _meta(source_id: str, sources_dir: Path) -> dict:
    import json
    p = Path(sources_dir) / str(source_id) / "meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def proof(fact: dict, sources_dir: Path) -> list[dict]:
    """The coded checks behind a fact, re-run now against the saved page: check, passed, detail."""
    from pipeline.facts import MODEL_NAMES, numbers_missing
    meta = _meta(fact.get("source_id"), sources_dir)
    url = meta.get("url", "?")
    found = quote_context(fact.get("quote", ""), fact.get("source_id"), sources_dir) is not None
    missing = numbers_missing(fact.get("value", ""), fact.get("quote", ""))
    model = fact.get("model")
    from pipeline.facts import load_fields, scope_problems
    field = next((f for f in load_fields() if f["key"] == fact.get("field")), None)
    scope_bad = scope_problems(field, meta, fact.get("programme")) if field else \
        [f"unknown field {fact.get('field')!r}"]
    kind = "the programme's own page" if meta.get("programme") else (
        "an IU-wide page" if meta.get("role") == "iu_wide" else "an outside page")
    return [
        {"check": "quote on page", "passed": found,
         "detail": f"found word for word on {url}" if found else f"not found on {url} any more"},
        {"check": "official source", "passed": fact.get("tier") == 1,
         "detail": "tier 1 (official IU page)" if fact.get("tier") == 1
         else f"tier {fact.get('tier')}"},
        {"check": "right page kind", "passed": not scope_bad,
         "detail": f"from {kind}: " + ("allowed for this field" if not scope_bad
                                       else scope_bad[0])},
        {"check": "numbers match", "passed": not missing,
         "detail": "every number in the value is in the quote" if not missing
         else "missing in quote: " + ", ".join(missing)},
        {"check": "study model", "passed": model is None or model in MODEL_NAMES,
         "detail": f"'{model}' is on the fixed list" if model else "applies to all study models"},
    ]


def _context(f: dict, sources_dir: Path) -> str:
    ctx = quote_context(f.get("quote", ""), f.get("source_id"), sources_dir, width=300)
    return " ".join(ctx) if ctx else ""


def recommend_fact(f: dict, degree: str, sources_dir: Path) -> tuple[str, str]:
    """(action, because) for one fact: approve / reject / edit."""
    failed = [c["detail"] for c in proof(f, sources_dir) if not c["passed"]]
    if failed:
        return "reject", "A check fails now: " + "; ".join(failed)
    if f.get("status") == "conflict" or "conflict" in (f.get("review_reasons") or []):
        return "choose", "Its numbers contradict another fact: keep one, reject the other."
    if f.get("status") == "needs_source":
        return "edit", "The quote no longer matches its page: fix the quote or source."
    warns = value_warnings(f, degree, _context(f, sources_dir))
    if any("Master" in w for w in warns):
        return "reject", "It describes a Master programme; this page is a Bachelor."
    if warns:
        return "edit", warns[0] + ". Shorten the value to what the page says."
    return "approve", "All 5 checks pass (quote word for word on an official page, numbers " \
                      "match, known study model)."


def recommend(item: dict, degree: str, sources_dir: Path) -> dict:
    """Coded recommendation for one card: approve / reject / edit / choose / mixed.
    per_fact holds the recommendation for each fact, so one bad fact never sinks the rest."""
    per = {f["id"]: recommend_fact(f, degree, sources_dir) for f in item["facts"]}
    per_fact = {i: a for i, (a, _) in per.items()}
    if item["kind"] == "conflict":
        own = [f for f in item["facts"] if per_fact[f["id"]] != "reject"
               and _meta(f["source_id"], sources_dir).get("programme")]
        pick = own[0] if len(own) == 1 else None
        because = ("The numbers contradict each other. Keep the one from the programme's own "
                   "page" if pick else "The numbers contradict each other; pick the right one")
        return {"action": "choose", "because": because + ".", "pick": pick["id"] if pick else None,
                "per_fact": per_fact}
    actions = set(per_fact.values())
    if len(actions) == 1:
        action = actions.pop()
        because = next(iter(per.values()))[1]
        if action == "approve" and item["kind"] == "same_meaning":
            because += f" All {len(per)} versions say the same thing in different words."
        return {"action": action, "because": because, "per_fact": per_fact}
    counts = {a: sum(v == a for v in per_fact.values()) for a in ("approve", "edit", "reject")}
    parts = [f"{n} × {a}" for a, n in counts.items() if n]
    return {"action": "mixed", "because": "Different per version: " + ", ".join(parts)
            + " (see each version).", "per_fact": per_fact}


REJECT_TEXT = [
    ("scope", "Wrong kind of page: a general IU page can't back a programme fact "
              "(price, duration, ECTS…), or another programme's page was cited."),
    ("page belongs to programme", "The page belongs to another programme."),
    ("number", "A number in the value is not in the quote (the value would claim more)."),
    ("quote not found", "The quote is not on the page word for word (possibly invented)."),
    ("quote too short", "The quote is too short to prove anything."),
    ("unknown study model", "Unknown study model name (not on the fixed list)."),
    ("tier", "Source tier not allowed for this kind of fact."),
    ("source not allowed", "Blocked or unknown website."),
    ("unknown field", "Not a field on the approved list."),
    ("duplicate", "Same fact already accepted from this page."),
]


def rejected_summary(doc: dict) -> list[dict]:
    """Why the gates rejected facts, in plain words, grouped and counted."""
    groups: dict[str, dict] = {}
    for r in doc.get("rejected", []):
        first = (r.get("problems") or ["other"])[0]
        why = next((t for key, t in REJECT_TEXT if first.lower().startswith(key)),
                   "Other: " + first)
        g = groups.setdefault(why, {"why": why, "count": 0, "examples": []})
        g["count"] += 1
        g["examples"].append({**r["raw"], "problem": first})
    return sorted(groups.values(), key=lambda g: -g["count"])


def bulk_approvable(recs: list[tuple[dict, dict]]) -> list[dict]:
    """Facts the one-click button may approve: recommended 'approve', never a conflict."""
    out = []
    for item, rec in recs:
        if item["kind"] == "conflict":
            continue
        for f in item["facts"]:
            if rec["per_fact"].get(f["id"]) == "approve" and f.get("status") != "conflict" \
                    and "conflict" not in (f.get("review_reasons") or []):
                out.append(f)
    return out

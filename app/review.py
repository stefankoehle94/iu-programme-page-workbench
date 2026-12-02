"""Fact review queue (Stefan, 2026-12-02): what needs review, WHY, most important first.

Pure functions over a fact file (data/facts/<slug>.json); the workbench draws the cards.
"""
from __future__ import annotations

import re
from pathlib import Path

from pipeline.fact_decide import (_context, _meta, _words, proof, quote_context,  # noqa: F401
                                  value_warnings)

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
UPPER = {"ects", "ba", "ma", "mba"}


def layer_labels(layers) -> dict:
    """{scope: short label} from the layers file (Fact checking reads each page's H1). The
    programme's own name is dropped ('Duales myStudium Bachelor <Programme>' -> 'Duales
    myStudium'); a label that would read like another scope's keeps its code ('Duales Studium
    · ds'). Scopes without a label are left out. Never raises on odd data."""
    rows = [x for x in layers or [] if isinstance(x, dict) and isinstance(x.get("label"), str)
            and x["label"].strip()]
    prog = next((x["label"].strip() for x in rows if not str(x.get("scope") or "").strip("/")),
                "")
    short = {}
    for x in rows:
        scope = str(x.get("scope") or "").strip("/")
        if not scope:
            continue
        text = x["label"].strip()
        if prog and text != prog:                     # the programme's name, as whole words
            text = " ".join(re.sub(rf"(?<!\w){re.escape(prog)}(?!\w)", " ", text).split())
            text = re.sub(r"\s+([-–])\s*", r" \1 ", text).strip(" -–")
        short[scope] = text or scope
    seen: dict[str, list[str]] = {}
    for scope, text in short.items():
        seen.setdefault(text, []).append(scope)
    for text, scopes in seen.items():
        if len(scopes) > 1:
            for scope in scopes:
                if "/" in scope or not any("/" in x for x in scopes):   # deeper one, or all
                    code = scope.rsplit("/", 1)[-1]
                    code = " ".join(w.upper() if w in UPPER else w for w in code.split("-"))
                    short[scope] = f"{text} · {code}"
    return short


def scope_label(f: dict, segments: dict | None = None, labels: dict | None = None) -> str:
    """Which study model or variant a fact belongs to, for people. The page's own name from the
    layers file when there is one ('Duales myStudium'); else 'duales-studium/dms' -> 'Duales
    Studium / dms' (study-model names from fact_fields.yaml model_url_segments).
    '' for a programme-wide fact. Unknown parts are shown as they are."""
    scope = str(f.get("scope") or "").strip("/")
    if not scope:
        return ""
    if labels and labels.get(scope):
        return labels[scope]
    head, *rest = scope.split("/")
    parts = [(segments or {}).get(head, head)]
    parts += [" ".join(w.upper() if w in UPPER else w for w in r.split("-")) for r in rest]
    return " / ".join(parts)


def value_with_scope(f: dict, segments: dict | None = None, labels: dict | None = None) -> str:
    """'7 Semester (Duales Studium)'; a programme-wide value stays as it is."""
    label = scope_label(f, segments, labels)
    value = str(f.get("value", ""))
    return f"{value} ({label})" if label else value


def _is_open(f: dict) -> bool:
    return f.get("status") in OPEN and not f.get("decided_by")


def _codes(f: dict) -> list[str]:
    if f.get("status") == "needs_source":
        return ["needs_source"]
    return f.get("review_reasons") or ["unknown"]


def _priority(facts: list[dict]) -> int:
    codes = {c for f in facts for c in _codes(f)}
    return min(ORDER.get(c, 9) for c in codes)


def review_queue(doc: dict, segments: dict | None = None) -> list[dict]:
    """Open facts as cards: conflicts and same-meaning groups together, then single facts.
    Each card: kind, field, model, facts, why (plain words). Sorted most important first."""
    open_facts = {f["id"]: {**f, "scope_label": scope_label(f, segments)}
                  for f in doc.get("facts", []) if _is_open(f)}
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

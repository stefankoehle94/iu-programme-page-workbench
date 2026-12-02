"""Run the keyword service for one programme and check its output file.

Output: data/keywords/<slug>.json (shape agreed with the page builder, 2026-12-02).
Every pick and gap is a decision in data/decisions/<slug>.jsonl (pipeline/decisions.py).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from pipeline.decisions import append_decision, latest, load_decisions
from pipeline.keywords.candidates import build_candidates
from pipeline.keywords.pick import is_usable_fact, pick_keywords
from pipeline.keywords.volume import _valid_volume, apply_volumes

TOPICS = {"admission", "cost", "time_model", "recognition", "career", "content", "basics",
          "navigational"}
INTENTS = {"informational", "commercial", "transactional", "navigational"}
TARGETS = {"title", "h1", "meta", "heading", "section", "faq", "cta"}
PRIORITIES = ["primary", "secondary", "long_tail"]
FIELDS = ["keyword", "topic", "search_intent", "volume", "volume_source", "target", "section",
          "priority", "source", "must_appear", "decision_id"]
EXTRA_SECTIONS = {"head", "faq"}


def validate_keyword_file(doc: dict, section_keys, decisions: list[dict], facts: list[dict],
                          allowed_statuses) -> list[str]:
    """Problems with a keyword file; [] means it is fine."""
    problems = []
    for f in ("programme", "decided_at", "keywords"):
        if f not in doc:
            problems.append(f"file is missing {f}")
    by_id = {d["id"]: d for d in decisions}
    current = latest([d for d in decisions if d.get("step") == "seo"])
    usable = {f["id"] for f in facts if is_usable_fact(f, allowed_statuses)}
    seen, primaries = set(), 0
    for k in doc.get("keywords", []):
        name = k.get("keyword", "?")
        missing = [f for f in FIELDS if f not in k]
        if missing:
            problems.append(f"{name!r}: missing {', '.join(missing)}")
        if name.lower() in seen:
            problems.append(f"{name!r}: duplicate keyword")
        seen.add(name.lower())
        for field, allowed in (("topic", TOPICS), ("search_intent", INTENTS),
                               ("target", TARGETS), ("priority", set(PRIORITIES))):
            if field in k and k[field] not in allowed:
                problems.append(f"{name!r}: {field} {k[field]!r} not allowed")
        if "section" in k and k["section"] not in set(section_keys) | EXTRA_SECTIONS:
            problems.append(f"{name!r}: section {k['section']!r} is not a page section")
        if k.get("priority") == "primary":
            primaries += 1
        if "volume" in k:
            if not _valid_volume(k["volume"]):
                problems.append(f"{name!r}: volume {k['volume']!r} is not a whole number >= 0")
            elif k["volume"] is not None and k.get("volume_source") in ("none", None, ""):
                problems.append(f"{name!r}: volume {k['volume']} without a data source (invented)")
        if "source" in k and not str(k["source"] or "").strip():
            problems.append(f"{name!r}: source is empty")
        if "decision_id" in k:
            dec = by_id.get(k["decision_id"])
            cur = current.get(name)
            if dec is not None and cur is not None and cur["id"] != dec["id"]:
                problems.append(f"{name!r}: decision_id {k['decision_id']!r} is not the latest "
                                f"decision for this keyword ({cur['id']} {cur['action']})")
            if dec is None:
                problems.append(f"{name!r}: decision_id {k['decision_id']!r} not in the log")
            else:
                if (dec.get("step"), dec.get("action"), dec.get("subject")) != ("seo", "pick", name):
                    problems.append(f"{name!r}: decision_id {k['decision_id']!r} is not the seo "
                                    f"pick for this keyword")
                ids = (dec.get("evidence") or {}).get("fact_ids") or []
                if not ids:
                    problems.append(f"{name!r}: no fact behind this keyword")
                for i in ids:
                    if i not in usable:
                        problems.append(f"{name!r}: fact {i} is unknown or not usable")
    if primaries > 1:
        problems.append(f"{primaries} primary keywords; at most 1 per page")
    return problems


def _same(prev: dict, action: str, reason: str, evidence: dict) -> bool:
    return (prev["action"], prev["reason"], prev["evidence"]) == (action, reason, evidence)


def run_keywords(programme: dict, *, facts_path, sources_dir, templates: dict, section_keys,
                 allowed_statuses, provider, out_dir, decisions_dir, now: str | None = None,
                 sections: dict | None = None) -> dict:
    """One run. Plans every decision, checks the file against them, and only then writes the
    log and the file. A failed check writes nothing (log and file stay in step)."""
    slug = programme["slug"]
    facts = json.loads(Path(facts_path).read_text(encoding="utf-8"))["facts"]
    cands = apply_volumes(build_candidates(programme, templates, sources_dir, sections), provider)
    picked, gaps = pick_keywords(cands, facts, templates, allowed_statuses)
    picked = sorted(picked, key=lambda p: PRIORITIES.index(p["priority"]))
    picked_kw, gap_kw = {p["keyword"] for p in picked}, {g["keyword"] for g in gaps}

    plan: list[dict] = []          # decisions to log: subject, action, reason, evidence
    for p in picked:
        plan.append({"subject": p["keyword"], "action": "pick", "reason": p["reason"],
                     "evidence": {"fact_ids": p["fact_ids"], "score": p["score"],
                                  "priority": p["priority"], "must_appear": p["must_appear"],
                                  "topic": p["topic"], "search_intent": p["search_intent"],
                                  "target": p["target"], "section": p["section"],
                                  "source": p["source"], "volume": p["volume"],
                                  "volume_source": p["volume_source"],
                                  "allowed_statuses": list(allowed_statuses),
                                  "intent_weight": templates["intent_weight"]}})
    for g in gaps:
        plan.append({"subject": g["keyword"], "action": "gap",
                     "reason": (f"Not used: no usable fact for {', '.join(g['missing_fields'])}. "
                                "A keyword never adds a fact."),
                     "evidence": {"missing_fields": g["missing_fields"], "topic": g["topic"],
                                  "search_intent": g["search_intent"], "source": g["source"],
                                  "allowed_statuses": list(allowed_statuses)}})
    for c in cands:
        if c["keyword"] not in picked_kw | gap_kw:
            plan.append({"subject": c["keyword"], "action": "skip",
                         "reason": "Backed by facts but ranked below the limits for this page.",
                         "evidence": {"limits": templates["limits"], "topic": c["topic"],
                                      "search_intent": c["search_intent"]}})
    current = {d["subject"] for d in plan}
    existing = load_decisions(decisions_dir, slug)
    now_latest = latest([d for d in existing if d["step"] == "seo"])
    for subject, d in now_latest.items():
        if (d["action"] in ("pick", "gap", "skip") and subject not in current
                and subject != "search_volume"):
            plan.append({"subject": subject, "action": "drop",
                         "reason": "Not a candidate any more (template or source changed).",
                         "evidence": {"previous_decision": d["id"]}})
    no_volume = sum(1 for p in picked if p["volume"] is None)
    if no_volume:
        plan.append({"subject": "search_volume", "action": "gap",
                     "reason": (f"No search volume for {no_volume} of {len(picked)} picked "
                                f"keywords (source: {provider.name}). Ranked by search intent "
                                "and fact backing only."
                                + (" No keyword data source is connected."
                                   if provider.name == "none" else "")),
                     "evidence": {"provider": provider.name, "picked_without_volume": no_volume,
                                  "picked": len(picked), "candidates": len(cands)}})

    def row(p, decision_id):
        return {"keyword": p["keyword"], "topic": p["topic"], "search_intent": p["search_intent"],
                "volume": p["volume"], "volume_source": p["volume_source"], "target": p["target"],
                "section": p["section"], "priority": p["priority"], "source": p["source"],
                "must_appear": p["must_appear"], "decision_id": decision_id}

    # 1. Check with planned decisions before anything is written.
    planned = [{"id": f"planned:{d['subject']}", "step": "seo", **d} for d in plan]
    draft = {"programme": slug, "decided_at": now or "planned",
             "keywords": [row(p, f"planned:{p['keyword']}") for p in picked]}
    problems = validate_keyword_file(draft, section_keys, existing + planned, facts,
                                     allowed_statuses)
    if problems:
        raise ValueError("keyword file not written: " + "; ".join(problems))

    # 2. Log (skipping decisions that repeat the latest one for that subject), then write.
    ids = {}
    for d in plan:
        prev = now_latest.get(d["subject"])
        rec = prev if prev and _same(prev, d["action"], d["reason"], d["evidence"]) else \
            append_decision(decisions_dir, slug, step="seo", who="pipeline", **d)
        ids[d["subject"]] = rec["id"]
    rows = [row(p, ids[p["keyword"]]) for p in picked]
    out = Path(out_dir) / f"{slug}.json"
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    stamp = old["decided_at"] if old and old.get("keywords") == rows and not now else \
        now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {"programme": slug, "decided_at": stamp, "keywords": rows}
    problems = validate_keyword_file(doc, section_keys, load_decisions(decisions_dir, slug),
                                     facts, allowed_statuses)
    if problems:                                  # should not happen after step 1
        raise ValueError("keyword file not written: " + "; ".join(problems))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return doc

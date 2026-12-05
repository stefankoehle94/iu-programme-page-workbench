"""Run the keyword service for one programme and check its output file.

Output: data/keywords/<slug>.json (shape agreed with the page builder, 2026-12-02).
Every pick and gap is a decision in data/decisions/<slug>.jsonl (pipeline/decisions.py).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from pipeline.decisions import (EXCEPTION_KINDS, append_decision, latest, load_decisions,
                                open_exceptions)
from pipeline.keywords.candidates import (build_candidates, placeable_target, programme_words,
                                          section_heading_words)
from pipeline.keywords.pick import (backing, is_close_variant, is_usable_fact, missing_fields,
                                    pick_keywords, pick_score)
from pipeline.keywords.dataforseo import norm
from pipeline.keywords.volume import _valid_volume, apply_volumes
from pipeline.build.safe_path import segment   # no ../ in file paths (audit 2026-12-05)

TOPICS = {"admission", "cost", "time_model", "recognition", "career", "content", "basics",
          "navigational", "study_model"}     # study_model: Control 2026-12-03 (keyword_templates.yaml)
INTENTS = {"informational", "commercial", "transactional", "navigational"}
TARGETS = {"title", "h1", "meta", "heading", "section", "faq", "cta"}
PRIORITIES = ["primary", "primary_variant", "secondary", "long_tail"]
MAX_VARIANTS = 2
FIELDS = ["keyword", "topic", "search_intent", "volume", "volume_source", "target", "section",
          "priority", "source", "must_appear", "decision_id", "fact_ids"]
EXTRA_SECTIONS = {"head", "faq"}


def validate_keyword_file(doc: dict, section_keys, decisions: list[dict], facts: list[dict],
                          allowed_statuses, heading_words: dict | None = None,
                          programme_words: set | None = None) -> list[str]:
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
            elif k["volume"] is not None and k.get("volume_source") in ("none", "declined", None, ""):
                problems.append(f"{name!r}: volume {k['volume']} without a data source (invented)")
        if "fact_ids" in k:
            fids = k["fact_ids"] if isinstance(k["fact_ids"], list) else []
            if not fids:
                problems.append(f"{name!r}: fact_ids empty: no fact behind this keyword")
            for i in fids:
                if i not in usable:
                    problems.append(f"{name!r}: fact_ids cites {i}, unknown or not usable")
            dec = by_id.get(k.get("decision_id"))
            if dec is not None and sorted(fids) != sorted((dec.get("evidence") or {})
                                                          .get("fact_ids") or []):
                problems.append(f"{name!r}: fact_ids differ from its decision's fact_ids")
        if (heading_words is not None and k.get("target") == "heading"
                and placeable_target("heading", k.get("section"), name, programme_words or set(),
                                     heading_words) != "heading"):
            problems.append(f"{name!r}: target heading, but its words don't fit the heading "
                            f"words of section {k.get('section')!r}")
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
    variants = [k for k in doc.get("keywords", []) if k.get("priority") == "primary_variant"]
    prim = next((k["keyword"] for k in doc.get("keywords", []) if k.get("priority") == "primary"),
                None)
    if len(variants) > MAX_VARIANTS:
        problems.append(f"{len(variants)} primary variants; at most {MAX_VARIANTS} per page")
    for v in variants:
        if prim is None:
            problems.append(f"{v.get('keyword')!r}: primary variant without a primary keyword")
            continue
        dec = by_id.get(v.get("decision_id"))
        if dec is not None and (dec.get("evidence") or {}).get("variant_of") != prim:
            problems.append(f"{v.get('keyword')!r}: primary variant, but its decision says "
                            f"variant_of {(dec.get('evidence') or {}).get('variant_of')!r}, "
                            f"not the primary {prim!r}")
    return problems


def volume_shortlist(cands: list[dict], facts: list[dict], templates: dict, allowed_statuses,
                     max_keywords: int) -> list[str]:
    """Keywords worth a paid volume lookup: fact-backed only (never pay for a keyword we cannot
    use), primary candidates first, then by score, at most max_keywords."""
    weights = templates["intent_weight"]
    backed = [(c, len(backing(c, facts, allowed_statuses))) for c in cands]
    backed = sorted(((c, n) for c, n in backed if n),
                    key=lambda cn: (not cn[0].get("primary_candidate"),
                                    -(weights.get(cn[0]["search_intent"], 1) * 10 + min(cn[1], 3)),
                                    cn[0]["keyword"]))
    return [c["keyword"] for c, _ in backed[:max_keywords]]


def _volume_decisions(provider, picked: list[dict], cands: list[dict]) -> list[dict]:
    """One decision about search volume for this run (subject "search_volume")."""
    events = list(getattr(provider, "events", []))
    by_kind = {e["kind"]: e for e in events}
    evidence = {"provider": provider.name, "picked": len(picked), "candidates": len(cands),
                "events": [{"kind": e["kind"], **e["evidence"]} for e in events]}
    if "budget_cap" in by_kind:
        reason = by_kind["budget_cap"]["reason"] + " Keywords ranked without volume."
        if "budget_cap" in EXCEPTION_KINDS:
            return [{"subject": "search_volume", "action": "exception",
                     "exception_kind": "budget_cap", "reason": reason, "evidence": evidence}]
        return [{"subject": "search_volume", "action": "hold", "reason": reason,
                 "evidence": evidence}]
    if "api_error" in by_kind:
        return [{"subject": "search_volume", "action": "hold",
                 "reason": by_kind["api_error"]["reason"] + " Keywords ranked without volume.",
                 "evidence": evidence}]
    no_volume = sum(1 for p in picked if p["volume"] is None)
    if not no_volume:
        return []
    notes = " ".join(e["reason"] for e in events)
    reason = (f"No search volume for {no_volume} of {len(picked)} picked keywords "
              f"(source: {provider.name}). Ranked by search intent and fact backing only."
              + (" No keyword data source is connected." if provider.name == "none" else "")
              + (f" {notes}" if notes else ""))
    return [{"subject": "search_volume", "action": "gap", "reason": reason,
             "evidence": {**evidence, "picked_without_volume": no_volume}}]


USER_ACTIONS = ("drop", "keep_as_primary", "keep_as_secondary")


def _need_text(c: dict) -> str:
    """Which facts are missing, incl. what they would have to say ("study_models stating
    'Fernstudium'")."""
    parts = []
    for n in c["needs"]:
        if n["field"] not in c["missing_fields"]:
            continue
        words = ([n["value_contains"]] if n.get("value_contains") else []) + \
            list(n.get("value_contains_any") or [])
        parts.append(n["field"] + (f" stating {' / '.join(repr(w) for w in words)}"
                                   if words else ""))
    return ", ".join(dict.fromkeys(parts)) or ", ".join(c["missing_fields"])


def _missing_fields(kw, cands, facts, allowed_statuses):
    c = next(c for c in cands if c["keyword"] == kw)
    return missing_fields(c, facts, allowed_statuses)


def user_overrules(decisions: list[dict]) -> dict[str, dict]:
    """Per keyword, the user's latest seo overrule. Binding even if pipeline lines follow it.

    Only the LAST keep_as_primary in the log is primary (one per page); an earlier
    keep_as_primary on another keyword counts as keep_as_secondary.
    """
    out: dict[str, dict] = {}
    for d in decisions:
        if d.get("step") == "seo" and d.get("who") == "user" and d.get("action") in USER_ACTIONS:
            out.pop(d["subject"], None)              # re-insert: dict order = log order
            out[d["subject"]] = d
    primaries = [k for k, d in out.items() if d["action"] == "keep_as_primary"]
    for k in primaries[:-1]:
        out[k] = {**out[k], "action": "keep_as_secondary"}
    return out


def _apply_overrules(cands, picked, facts, templates, allowed_statuses, overrules):
    """Make the picks follow the user's keep overrules. Returns (picked, conflicts)."""
    by_kw = {c["keyword"]: c for c in cands}
    field_of = {f["id"]: f["field"] for f in facts}
    conflicts = []
    for kw, o in overrules.items():
        if o["action"] == "drop" or kw not in by_kw:
            continue
        want = "primary" if o["action"] == "keep_as_primary" else "secondary"
        ids = backing(by_kw[kw], facts, allowed_statuses)
        picked = [p for p in picked if p["keyword"] != kw]
        if not ids:
            conflicts.append((kw, o))
            continue
        c = by_kw[kw]
        fields = list(dict.fromkeys(field_of[i] for i in ids))
        extra = {"target": "title", "section": "head"} if want == "primary" else {}
        if want == "secondary" and c["section"] in ("head", "next_step", "contact"):
            extra = {}
        picked.append({**c, **extra, "fact_ids": ids, "priority": want, "must_appear": True,
                       "score": pick_score(c, len(ids), templates["intent_weight"]),
                       "user_overrule": o["id"],
                       "reason": (f"Kept as {want} by the user's overrule ({o['id']}); backed by "
                                  f"usable fact(s) for {', '.join(fields)}.")})
    return sorted(picked, key=lambda p: PRIORITIES.index(p["priority"])), conflicts


def _add_variants(picked, cands, facts, templates, allowed_statuses, overrules,
                  prog_words: set[str] = frozenset()):
    """Up to max_variants close variants of the final primary become "primary_variant"."""
    primary = next((p for p in picked if p["priority"] == "primary"), None)
    limit = min(templates["limits"].get("max_variants", MAX_VARIANTS), MAX_VARIANTS)  # user: max 2
    if primary is None or limit <= 0:
        return picked
    field_of = {f["id"]: f["field"] for f in facts}
    found = []
    for c in cands:
        if c["keyword"] in overrules or c["target"] == "faq":   # user ruling wins; FAQ stays FAQ
            continue
        why = is_close_variant(c, primary)
        ids = backing(c, facts, allowed_statuses) if why else []
        if ids:
            found.append((c, ids, why))
    found.sort(key=lambda t: (t[0].get("volume") is None, -(t[0].get("volume") or 0),
                              -pick_score(t[0], len(t[1]), templates["intent_weight"]),
                              t[0]["keyword"]))
    chosen = found[:limit]
    names = {c["keyword"] for c, _, _ in chosen}
    picked = [p for p in picked if p["keyword"] not in names]
    for i, (c, ids, why) in enumerate(chosen):
        sec = templates["topics"][c["topic"]]["section"]
        place = ({"target": "h1", "section": "head"} if i == 0 else
                 {"target": placeable_target("heading", sec, c["keyword"], prog_words,
                                             section_heading_words()), "section": sec})
        fields = list(dict.fromkeys(field_of[x] for x in ids))
        picked.append({**c, **place, "fact_ids": ids, "priority": "primary_variant",
                       "must_appear": True, "variant_of": primary["keyword"],
                       "score": pick_score(c, len(ids), templates["intent_weight"]),
                       "reason": f"{why} Backed by usable fact(s) for {', '.join(fields)}."})
    return sorted(picked, key=lambda p: PRIORITIES.index(p["priority"]))


def _same(prev: dict, action: str, reason: str, evidence: dict) -> bool:
    return (prev["action"], prev["reason"], prev["evidence"]) == (action, reason, evidence)


def run_keywords(programme: dict, *, facts_path, sources_dir, templates: dict, section_keys,
                 allowed_statuses, provider, out_dir, decisions_dir, now: str | None = None,
                 sections: dict | None = None, max_keywords: int = 20,
                 declined: set[str] | None = None) -> dict:
    """One run. Plans every decision, checks the file against them, and only then writes the
    log and the file. A failed check writes nothing (log and file stay in step)."""
    slug = programme["slug"]
    facts = json.loads(Path(facts_path).read_text(encoding="utf-8"))["facts"]
    existing = load_decisions(decisions_dir, slug)
    overrules = user_overrules(existing)
    dropped = {k for k, o in overrules.items() if o["action"] == "drop"}
    keep_primary = [k for k, o in overrules.items() if o["action"] == "keep_as_primary"]
    cands = [c for c in build_candidates(programme, templates, sources_dir, sections)
             if c["keyword"] not in dropped]                      # the user's drop is final
    for c in cands:              # the user's choice of primary decides who may be primary
        if keep_primary:
            c["primary_candidate"] = c["keyword"] == keep_primary[-1]
        elif overrules.get(c["keyword"], {}).get("action") == "keep_as_secondary":
            c["primary_candidate"] = False
    shortlist = set(volume_shortlist(cands, facts, templates, allowed_statuses, max_keywords))
    shortlist |= {c["keyword"] for c in cands if c["keyword"] in overrules}   # kept ones too
    cands = apply_volumes(cands, provider, only=shortlist)
    picked, gaps = pick_keywords(cands, facts, templates, allowed_statuses)
    picked, conflicts = _apply_overrules(cands, picked, facts, templates, allowed_statuses,
                                         {k: o for k, o in overrules.items() if k not in dropped})
    prog_words = programme_words(programme)
    head_words = section_heading_words()
    picked = _add_variants(picked, cands, facts, templates, allowed_statuses, overrules,
                           prog_words)
    conflict_kw = {kw for kw, _ in conflicts}
    gaps = [g for g in gaps if g["keyword"] not in conflict_kw]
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
                                  "intent_weight": templates["intent_weight"]}
                     | ({"user_overrule": p["user_overrule"]} if p.get("user_overrule") else {})
                     | ({"variant_of": p["variant_of"]} if p.get("variant_of") else {})})
    open_exc = {(e["subject"], e.get("exception_kind")) for e in open_exceptions(existing)}
    for kw, o in conflicts:
        if (kw, "unresolved_conflict") not in open_exc:
            plan.append({"subject": kw, "action": "exception",
                         "exception_kind": "unresolved_conflict",
                         "reason": (f"The user kept this keyword ({o['action']}), but no usable "
                                    "fact backs it any more, so it is not on the page."),
                         "evidence": {"user_overrule": o["id"],
                                      "missing_fields": _missing_fields(kw, cands, facts,
                                                                        allowed_statuses)}})
    for g in gaps:
        plan.append({"subject": g["keyword"], "action": "gap",
                     "reason": (f"Not used: no usable fact for {_need_text(g)}. "
                                "A keyword never adds a fact."),
                     "evidence": {"missing_fields": g["missing_fields"], "topic": g["topic"],
                                  "search_intent": g["search_intent"], "source": g["source"],
                                  "allowed_statuses": list(allowed_statuses)}})
    for c in cands:
        if c["keyword"] not in picked_kw | gap_kw | conflict_kw:
            plan.append({"subject": c["keyword"], "action": "skip",
                         "reason": "Backed by facts but ranked below the limits for this page.",
                         "evidence": {"limits": templates["limits"], "topic": c["topic"],
                                      "search_intent": c["search_intent"]}})
    current = {d["subject"] for d in plan} | set(overrules)   # never "drop" what the user ruled on
    now_latest = latest([d for d in existing if d["step"] == "seo"])
    for subject, d in now_latest.items():
        if (d["action"] in ("pick", "gap", "skip") and subject not in current
                and subject != "search_volume"):
            plan.append({"subject": subject, "action": "drop",
                         "reason": "Not a candidate any more (template or source changed).",
                         "evidence": {"previous_decision": d["id"]}})
    plan += _volume_decisions(provider, picked, cands)

    def row(p, decision_id):
        src = p["volume_source"]
        if p["volume"] is None and declined and norm(p["keyword"]) in declined:
            src = "declined"              # the user skipped the paid check: not checked, not 0
        return {"keyword": p["keyword"], "topic": p["topic"], "search_intent": p["search_intent"],
                "volume": p["volume"], "volume_source": src, "target": p["target"],
                "section": p["section"], "priority": p["priority"], "source": p["source"],
                "must_appear": p["must_appear"], "decision_id": decision_id,
                "fact_ids": list(p["fact_ids"])}

    # 1. Check with planned decisions before anything is written.
    planned = [{"id": f"planned:{d['subject']}", "step": "seo", **d} for d in plan]
    draft = {"programme": slug, "decided_at": now or "planned",
             "keywords": [row(p, f"planned:{p['keyword']}") for p in picked]}
    problems = validate_keyword_file(draft, section_keys, existing + planned, facts,
                                     allowed_statuses, head_words, prog_words)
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
    out = Path(out_dir) / f"{segment(slug)}.json"
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    stamp = old["decided_at"] if old and old.get("keywords") == rows and not now else \
        now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {"programme": slug, "decided_at": stamp, "keywords": rows}
    problems = validate_keyword_file(doc, section_keys, load_decisions(decisions_dir, slug),
                                     facts, allowed_statuses, head_words, prog_words)
    if problems:                                  # should not happen after step 1
        raise ValueError("keyword file not written: " + "; ".join(problems))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return doc

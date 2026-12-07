"""Open checks: every check still failing (or not run) after the build, explained for the user
(the user, 2026-12-02: "you are here to make conscious content decisions").

    open_checks(report, build_cfg, max_rounds) -> [item, …]

Each item: name, group, status, owner, tried (per round: agent, status, issue count), changed
("3 → 2 → 1 issues"), why_not_fixed, user_action {label, button}, also [...], and for
keyword_minimum the reason per missing keyword. Owners and actions: config/build.yaml
check_fixes. A writer-owned check open while rounds remained is owner "pipeline_error": the
pipeline could have fixed it, so it is never handed to the user as theirs.
Template text only, no model: everything comes from the report and config.
"""
from __future__ import annotations

UNGROUPED = "Not in a group"


# a readability gap smaller than this is never offered as "accept" (Control 2026-12-04)
READABILITY_NEAR = 2.0

def _final_round(report: dict) -> dict | None:
    rounds = report.get("rounds") or []
    n = report.get("passed_round") or report.get("kept_round") or len(rounds)
    return rounds[n - 1] if rounds and 0 < n <= len(rounds) else (rounds[-1] if rounds else None)


def _group_of(name: str, cfg: dict) -> str:
    """The group of a catalogue row, or of the row a code check is a member of
    (faq_questions -> row faq, keyword_fit -> row keywords_on_page; Control 2026-12-03)."""
    rows = [name] + [r for r, c in (cfg.get("checks") or {}).items()
                     if name in (c or {}).get("members") or []]
    return next((g["label"] for r in rows for g in cfg.get("check_groups") or []
                 if r in g.get("checks", [])), UNGROUPED)


def _fmt(x) -> str:
    x = round(float(x), 1)
    return str(int(x)) if x.is_integer() else str(x)


def _tried(report: dict, name: str, upto: int) -> list[dict]:
    out = []
    for r in (report.get("rounds") or [])[:upto]:
        g = next((g for g in r.get("gates") or [] if g.get("name") == name), None)
        if g is not None:
            out.append({"round": r.get("round"), "agent": r.get("agent"), "status": g.get("status"),
                        "issues": len(g.get("issues") or [])})
    return out


def _action(fix: dict, fields: list[str]) -> tuple[dict, list]:
    act = dict(fix.get("action") or {})
    if "{field}" in act.get("label", ""):
        act["label"] = act["label"].replace("{field}", " and ".join(fields) or "missing fact")
    return act, [dict(a) for a in fix.get("also") or []]


def _keywords(report: dict) -> list[dict]:
    rows = [{"keyword": k.get("keyword"), "why": k.get("reason") or "skipped by the keyword plan"}
            if isinstance(k, dict) else {"keyword": str(k), "why": "skipped by the keyword plan"}
            for k in report.get("keywords_skipped") or []]
    rows += [{"keyword": k, "why": "not at its target on the page after the reviser rounds"}
             for k in report.get("keywords_missing") or []
             if k not in {r["keyword"] for r in rows}]
    return rows


def open_checks(report: dict, build_cfg: dict, max_rounds: int, *,
                accepted=frozenset(), inputs=None) -> list[dict]:
    """accepted: checks the user accepted for these inputs (never listed as open). inputs: the
    content fingerprint; an item the user can accept offers accept_evidence to record."""
    items = [i for i in _open(report, build_cfg, max_rounds) if i["name"] not in set(accepted)]
    fps = inputs if isinstance(inputs, dict) else {"inputs": inputs}
    for i in items:
        buttons = [i["user_action"].get("button")] + [a.get("button") for a in i["also"]]
        scope = ((build_cfg.get("check_fixes") or {}).get(i["name"]) or {}).get(
            "accept_scope", "inputs")
        if fps.get(scope) and any(str(b or "").startswith("accept_") for b in buttons):
            i["accept_evidence"] = {"check": i["name"], "inputs": fps[scope]}
    return items


def _open(report: dict, build_cfg: dict, max_rounds: int) -> list[dict]:
    fixes = build_cfg.get("check_fixes") or {}
    final = _final_round(report)
    items = []
    n_rounds = len(report.get("rounds") or [])
    gates = [g for g in (final or {}).get("gates") or [] if g.get("status") in ("fail", "not_run")]
    page_status = report.get("status") or (report.get("decision") or {}).get("status")
    conflict = (report.get("escalation") or {}).get("conflict") or {}
    for g in gates:
        name, st = g["name"], g["status"]
        fix = fixes.get(name) or {"owner": "writer",
                                  "action": {"label": "Rebuild the page", "button": "rebuild"}}
        owner = fix.get("owner", "writer")
        upto = (final or {}).get("round") or n_rounds
        tried = _tried(report, name, upto)
        counts = [t["issues"] for t in tried]
        changed = (" → ".join(str(c) for c in counts) + " issue(s) over "
                   f"{len(counts)} round(s)") if counts else "not tried"
        last = (g.get("issues") or ["no detail"])[-1]
        stalled = False         # the loop tried and stopped: a Rebuild alone won't fix it
        gaps = list((report.get("decision") or {}).get("top_fact_gaps") or [])
        if st == "not_run":
            why = f"it could not run: {last.removeprefix('not run: ')}"
        elif owner == "pipeline":
            owner = "pipeline_error"
            why = (f"this is a pipeline bug, not yours to fix: a rebuild would repeat it; {last}")
        elif page_status == "auto_released":
            why = (f"the page was released after {n_rounds} round(s); this check doesn't block "
                   f"the release, so no more rounds were spent on it; still: {last}")
        elif owner == "writer" and "no progress" in str(report.get("stopped") or ""):
            stalled = True
            why = (f"{n_rounds} round(s) of revising, the last ones without progress "
                   f"({report['stopped']}); still: {last}")
        elif owner == "writer" and n_rounds < max_rounds:
            owner = "pipeline_error"
            why = (f"the pipeline stopped after {n_rounds} of {max_rounds} rounds although the "
                   f"reviser could fix it: {last}")
        elif owner == "writer":
            stalled = True
            why = f"{len(counts)} round(s) of writing and revising did not fix it; still: {last}"
        elif owner == "code":
            why = f"this part is built by code from config, the reviser can't change it: {last}"
        elif owner == "facts":
            why = (f"the sources give no usable fact for: {', '.join(gaps)}" if gaps
                   else f"a needed fact is missing: {last}")
        elif owner == "keywords":
            why = f"some keywords could not be placed: {last}"
        else:
            why = last
        act, also = _action(fix, gaps)
        item = {"name": name, "group": _group_of(name, build_cfg), "status": st, "owner": owner,
                "tried": tried, "changed": changed, "why_not_fixed": why,
                "user_action": act, "also": also}
        # the check whose fix the facts tier (or another higher check) kept undoing
        fixed = "tone_voice" if str(conflict.get("fixed")).startswith("tone") else conflict.get("fixed")
        if st == "fail" and fixed == name and conflict.get("broke"):
            item["blocked_by"] = conflict["broke"]
            stalled = True
        if stalled:
            item["stalled"] = True
        if name == "tone_voice" and st == "fail":
            # tone reaches the user only with the sentence and the facts it cites
            # (the user 2026-12-03); a paraphrase keeps the value (Control 2026-12-03)
            cites = {t.get("id"): [f.get("fact_id") for f in t.get("facts") or []]
                     for t in report.get("trace") or []}
            sents = [{"id": f.get("id"), "evidence": f.get("evidence"),
                      "cites": cites.get(f.get("id"), [])}
                     for f in g.get("findings") or [] if f.get("source") == "judge"]
            if sents:
                item["sentences"] = sents
                item["why_not_fixed"] = (
                    f"{len(counts)} round(s) of rewriting kept these wordings: "
                    + "; ".join(f"{s['id']} '{s['evidence']}' (cites "
                                f"{', '.join(s['cites']) or 'no fact'})" for s in sents)
                    + ". The reviser was told to paraphrase them in plain words (same fact value); the judge did not accept a paraphrase yet.")
        if name == "keyword_minimum":
            item["keywords"] = _keywords(report)
        items.append(item)
    unmet = report.get("readability_unmet")
    if unmet:
        fix = fixes.get("readability") or {}
        act, also = _action(fix, [])
        scores = [t["score"] for t in unmet.get("tried") or []]
        hardest = list(unmet.get("hardest") or [])
        gap = float(unmet["target"]) - float(unmet["score"])
        why = unmet.get("why") or "the rounds ran out"
        near = gap < READABILITY_NEAR
        if near or unmet.get("tone_open"):
            # never "accept" a score that is almost there, or one tone rewrites are still moving
            # (Control 2026-12-04): say how far off and which sentences pull it down
            act, also = {"label": "Rebuild the page (the reviser rewrites the hardest sentences)",
                         "button": "rebuild"}, []
            why = (f"{_fmt(unmet['score'])} of {_fmt(unmet['target'])}"
                   + (f", {_fmt(round(gap, 1))} points short" if near else "")
                   + ("; tone & voice was still open in that round" if unmet.get("tone_open") else "")
                   + ("; the sentences that pull it down most: "
                      + "; ".join(f"{s['id']} „{s['text']}“ ({_fmt(s['score'])})" for s in hardest)
                      if hardest else ""))
        item = {"name": "readability", "group": _group_of("readability", build_cfg),
                "status": "fail", "owner": fix.get("owner", "writer"),
                "tried": [{"round": t["round"], "score": t["score"]}
                          for t in unmet.get("tried") or []],
                "changed": " → ".join(_fmt(s) for s in scores)
                           + f" (target {_fmt(unmet['target'])})",
                "why_not_fixed": why, "user_action": act, "also": also,
                "stalled": True}      # the rounds ran out on it: a plain Rebuild may repeat it
        if hardest:
            item["sentences"] = hardest
        items.append(item)
    return items

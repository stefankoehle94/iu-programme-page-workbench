"""Routing and the stop card (the user's plan, 2026-12-03, items 3 and 7).

route(item, cfg)   where an open check goes: config/build.yaml `routing` maps each owner
                   (check_fixes) to who fixes it: the reviser, the keyword step, Facts research,
                   a Lighthouse round or the pipeline team. Only a source/host approval or spend
                   is the user's.
stop_card(report, cfg)
                   for a page the loop did not release: ONE card with what each round tried,
                   why it stopped (an escalation names the conflict), the route and the user
                   action of every open check, and ONE action with its button (the first open
                   check in config `stop_card_priority` order).
Template text only, no model.
"""
from __future__ import annotations


def route(item: dict, cfg: dict) -> str:
    owner = "pipeline" if item.get("owner") == "pipeline_error" else item.get("owner")
    return (cfg.get("routing") or {}).get(owner, "pipeline_team")


REBUILD_TEXT = "Nothing to decide: click Rebuild and the reviser fixes it."


def recommendation(item: dict) -> dict:
    """The agents' recommendation for ONE open check: always one of its own ways out, never
    "Rebuild fixes it" for something a rebuild cannot fix (Control 2026-12-07). Its way out is
    not a rebuild (edit a rule, open the facts, accept …), or it is a rebuild but the loop
    already tried and stopped on it (item["stalled"], item["blocked_by"]).
    -> {text, button, label}"""
    act = item.get("user_action") or {}
    button, label = act.get("button") or "rebuild", act.get("label") or "Rebuild the page"
    if item.get("owner") == "pipeline_error" or button == "report_bug":
        # the pipeline's own bug: a rebuild repeats it (app/advice.py says the same)
        return {"text": "Report it: this is a pipeline bug, not yours.", "button": "report_bug",
                "label": label if button == "report_bug" else "Report it"}
    if item.get("status") == "not_run":
        # it could not run (a timeout, a missing input): nothing was judged, so run it again
        return {"text": "The check did not run: click Rebuild to run it again.",
                "button": "rebuild", "label": "Rebuild this page"}
    blocked = item.get("blocked_by")
    why = (f"fixing it breaks {blocked}, which ranks higher" if blocked else
           "the agents already tried it and stopped" if item.get("stalled") else None)
    if button == "rebuild":
        if not (blocked or item.get("stalled")):
            return {"text": REBUILD_TEXT, "button": "rebuild", "label": "Rebuild this page"}
        return {"text": f"{label}: the agents already tried and stopped on it ({why}), so a "
                        "Rebuild may repeat it; the sentences under “What the agents tried” "
                        "say where.", "button": "rebuild", "label": label}
    return {"text": f"{label}: a Rebuild would not fix it" + (f" ({why})." if why else "."),
            "button": button, "label": label}


def _rounds(report: dict) -> list[dict]:
    out, prev = [], None
    for r in report.get("rounds") or []:
        failed = list(r.get("failed") or [])
        row = {"round": r.get("round"), "agent": r.get("agent"), "failed": failed,
               "score": (r.get("score") or {}).get("total")}
        if prev is not None:
            row["fixed"] = sorted(set(prev) - set(failed))
            row["new"] = sorted(set(failed) - set(prev))
        if r.get("rejected"):
            row["rejected"] = r["rejected"]
        out.append(row)
        if not r.get("rejected"):          # a reverted round isn't the page the next one patches
            prev = failed
    for fc in report.get("fresh_checks") or []:
        hit = next((x for x in out if x["round"] == fc.get("round")), None)
        if hit is not None and not fc.get("agree"):
            hit["fresh_check"] = fc.get("findings")
    return out


def stop_card(report: dict, cfg: dict) -> dict | None:
    status = report.get("status") or (report.get("decision") or {}).get("status")
    if status == "auto_released":
        return None
    items = report.get("open_checks") or []
    order = cfg.get("stop_card_priority") or []
    rank = {o: i for i, o in enumerate(order)}
    first = min(items, key=lambda i: rank.get(i.get("owner"), len(order)), default=None)
    action = dict(first["user_action"]) if first else {"label": "Rebuild the page",
                                                         "button": "rebuild"}
    if first:
        action["for"] = first["name"]
        action["why"] = first.get("why_not_fixed")
    card = {"title": "Not released",
            "stopped": report.get("stopped") or (report.get("decision") or {}).get("reason"),
            "rounds": _rounds(report),
            "routes": {i["name"]: route(i, cfg) for i in items},
            # one user action per open check (job 1, the user 2026-12-06)
            "open": [{"check": i["name"], "action": dict(i["user_action"]),
                      "recommendation": recommendation(i)["text"]} for i in items],
            "action": action}
    card["recommendation"] = recommendation(first or {})["text"]
    esc = report.get("escalation")
    if esc:               # the loop gave up on a conflict: say which pair, and why
        card["conflict"] = esc.get("conflict")
    # term research (2026-12-04): a host only the user can approve, or a term no approved host
    # defines (the reviser used a plainer word meanwhile)
    tr = report.get("term_research") or []
    approvals = [{"host": h, "term": t["term"], "question": f"Approve {h} as a source?"}
                 for t in tr if t.get("result") == "unapproved_host" for h in t.get("hosts") or []]
    gaps = [{"term": t["term"], "why": t.get("why")} for t in tr if t.get("result") == "not_found"]
    if approvals:
        card["approvals"] = approvals
    if gaps:
        card["term_gaps"] = gaps
    return card

"""ONE issue list per page (the user 2026-12-07: "it should always go through the check loops as
well so we know all the issues and can resolve or accept them and then it should move to a green
state").

    issue_list(report, decisions, slug, page_id, inputs_fp, build_cfg) -> [issue, ...]
    effective(report, decisions, ...) -> {status, green, how, issues, open}
    accept_check / accept_step / accept_fact(...)   the user's "Accept" with a typed reason
    settle(decisions_dir, ...)                      page turned green: log it, close the verdict cards

An issue is one of
  fact   a top fact the page has as a gap (report decision.top_fact_gaps; the missing-facts card)
  step   a create step that failed, is not built, or missed its gate (the run's open step_failed /
         not_built card, pipeline/create.py)
  check  a check still failing or not run (report open_checks)
Each has a state: open | accepted. Resolve = its own action (config build.yaml check_fixes, the
missing-facts form, Run again); Accept = the user's reason, logged as a decision (subject
"check:<name>", "step:<step>"; a fact gap uses the existing top-fact-gap accept, so the build
honours it). A fact error (pipeline/build/accepted.py FACT_ERRORS) can't be accepted. An accepted check
holds only while the page's inputs / page text are unchanged (pipeline/build/accepted.py).

effective(): when every issue is accepted or resolved, the page is green WITHOUT a rebuild
(report.json + the decision log are all it reads; no model call). Read only; nothing here runs
a build. A page the build itself released stays released.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pipeline.build.accepted import never_accept
from pipeline.decisions import append_decision, load_decisions, open_exceptions

VERDICT_KINDS = ("release_blocked", "hard_fail_3x")     # summaries of the report, not issues
# a block the issue list can explain (report decision.blocked_by -> the issues that cover it)
COVERS = {"top_fact_gap": ("fact",), "not_run": ("check",), "gates": ("check",)}
TRY_AGAIN = {"label": "Try again", "button": "rebuild"}


def _when(text) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def _step_of(e: dict) -> str:
    ev = e.get("evidence") if isinstance(e.get("evidence"), dict) else {}
    subject = str(e.get("subject") or "")
    return str(ev.get("step") or (subject.removeprefix("run:") if subject.startswith("run:") else "")
               or "write")


def _scope_fp(report: dict, name: str, build_cfg: dict, inputs_fp) -> str | None:
    """What an accept of this check is tied to: the facts + keywords (default) or the page text."""
    scope = (((build_cfg or {}).get("check_fixes") or {}).get(name) or {}).get(
        "accept_scope", "inputs")
    return report.get("page_text_fp") if scope == "page_text" else \
        (inputs_fp or report.get("accept_inputs"))


def accept_evidence(report: dict, name: str, build_cfg: dict, page_id: str, inputs_fp=None) -> dict:
    """What an accept of this check records: tied to the inputs (or text) AND the page text."""
    ev = {"check": name, "page": page_id}
    fp = _scope_fp(report, name, build_cfg, inputs_fp)
    if fp:
        ev["inputs"] = fp
    if report.get("page_text_fp"):
        ev["page_text"] = report["page_text_fp"]
    return ev


def _accept_holds(d: dict, report: dict, name: str, build_cfg: dict, page_id: str,
                  inputs_fp) -> bool:
    ev = d.get("evidence") or {}
    if ev.get("page") not in (None, page_id):
        return False
    if ev.get("page_text") and ev["page_text"] != report.get("page_text_fp"):
        return False                                    # the page text changed: reopened
    if ev.get("inputs"):
        return ev["inputs"] == _scope_fp(report, name, build_cfg, inputs_fp)
    at, built = _when(d.get("at")), _when(report.get("built_at"))
    return bool(at and built and at >= built and
                (not inputs_fp or inputs_fp == report.get("accept_inputs")))


def _check_accepts(decisions: list[dict], report: dict, build_cfg: dict, page_id: str,
                   inputs_fp) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for d in decisions or []:
        if str(d.get("subject") or "").startswith("check:"):
            latest[d["subject"].removeprefix("check:")] = d          # file order = time order
    return {n: d for n, d in latest.items()
            if d.get("who") == "user" and d.get("action") == "accept"
            and n not in never_accept()
            and _accept_holds(d, report, n, build_cfg, page_id, inputs_fp)}


def _fact_field(e: dict) -> str:
    return (e.get("evidence") or {}).get("field") or str(e.get("subject", "")).removeprefix("field:")


def issue_list(report: dict | None, decisions: list[dict] | None, *, slug: str, page_id: str,
               inputs_fp: str | None = None, build_cfg: dict | None = None) -> list[dict]:
    """Facts first, then steps, then checks. Each: id, kind, name, state (open | accepted),
    acceptable, reason, action {label, button}, also [...], item (the open check), card (the
    decision-log card behind it), accepted {decision_id, reason}."""
    from pipeline.build.loop import accepted_gaps
    report = report if isinstance(report, dict) else {}
    cfg = build_cfg or {}
    decisions = [d for d in decisions or [] if isinstance(d, dict)]
    fixes = cfg.get("check_fixes") or {}
    out: list[dict] = []
    # ---- facts
    dec = report.get("decision") if isinstance(report.get("decision"), dict) else {}
    cards = open_exceptions(decisions)
    asked = {f["key"]: (c, f) for c in cards if c.get("exception_kind") == "missing_facts"
             for f in (c.get("evidence") or {}).get("fields") or []
             if isinstance(f, dict) and f.get("key")}
    gaps = list(dict.fromkeys(list(dec.get("top_fact_gaps") or []) + list(asked)))
    taken = {a["field"]: a for a in accepted_gaps(decisions, slug, gaps)}
    for g in report.get("accepted_gaps") or []:           # accepted when the page was built
        if isinstance(g, dict) and g.get("field") and g["field"] not in taken \
                and g["field"] not in gaps:
            taken[g["field"]] = {"decision_id": g.get("decision_id"), "reason": g.get("reason")}
            gaps.append(g["field"])
    for f in gaps:
        card = asked.get(f, (None, {}))[0] or next(
            (c for c in cards if c.get("exception_kind") == "top_fact_gap" and _fact_field(c) == f),
            None)
        a = taken.get(f)
        out.append({"id": f"fact:{f}", "kind": "fact", "name": f, "state": "accepted" if a else "open",
                    "acceptable": True,
                    "reason": f"Top fact missing: {f}. The page shows it as a gap, never a guess.",
                    "action": {"label": "Answer this fact", "button": "answer_fact"}, "also": [],
                    "item": None, "card": card,
                    "accepted": {"decision_id": a.get("decision_id"), "reason": a.get("reason")} if a else None})
    # ---- steps: the run's open cards, and the ones the user accepted after the page was built
    built = _when(report.get("built_at"))
    for e in cards:
        if e.get("exception_kind") in ("step_failed", "not_built"):
            step = _step_of(e)
            if any(i["id"] == f"step:{step}" for i in out):
                continue                                  # one issue per step
            out.append({"id": f"step:{step}", "kind": "step", "name": step, "state": "open",
                        "acceptable": step != "write",    # a Write that made no page: Try again
                        "reason": e.get("reason") or f"{step} did not finish",
                        "action": dict(TRY_AGAIN), "also": [], "item": None, "card": e,
                        "accepted": None})
    by_id = {d.get("id"): d for d in decisions}
    for d in decisions:
        ev = d.get("evidence") if isinstance(d.get("evidence"), dict) else {}
        if d.get("who") == "user" and d.get("action") == "resolve" \
                and str(ev.get("accepted") or "").startswith("step:") \
                and built and (_when(d.get("at")) or built) >= built:
            card = by_id.get(d.get("overrules")) or {}
            if card.get("exception_kind") in ("step_failed", "not_built") \
                    and not any(i["id"] == ev["accepted"] for i in out):
                out.append({"id": ev["accepted"], "kind": "step", "name": _step_of(card),
                            "state": "accepted", "acceptable": True, "reason": card.get("reason") or "",
                            "action": dict(TRY_AGAIN), "also": [], "item": None, "card": card,
                            "accepted": {"decision_id": d.get("id"), "reason": d.get("reason")}})
    # ---- checks
    ok = _check_accepts(decisions, report, cfg, page_id, inputs_fp)
    gap_fields = {i["name"] for i in out if i["kind"] == "fact"}
    for it in report.get("open_checks") or []:
        if not isinstance(it, dict) or not it.get("name"):
            continue
        n = it["name"]
        if n == "top_facts" and gap_fields:               # the fact issues are this check
            continue
        act = it.get("user_action") if isinstance(it.get("user_action"), dict) else {}
        a = ok.get(n)
        out.append({"id": f"check:{n}", "kind": "check", "name": n,
                    "state": "accepted" if a else "open",
                    "acceptable": n not in never_accept(),
                    "reason": it.get("why_not_fixed") or "", "action": act,
                    "also": [x for x in it.get("also") or [] if isinstance(x, dict)],
                    "item": it, "card": None,
                    "accepted": {"decision_id": a.get("id"), "reason": a.get("reason")} if a else None})
    seen = {i["id"] for i in out}
    for c in report.get("accepted_checks") or []:         # accepted when the page was built
        n = c.get("name") if isinstance(c, dict) else None
        if not n or f"check:{n}" in seen:
            continue
        a = ok.get(n)
        fix = fixes.get(n) or {}
        out.append({"id": f"check:{n}", "kind": "check", "name": n,
                    "state": "accepted" if a else "open", "acceptable": n not in never_accept(),
                    "reason": "" if a else "The facts, keywords or page text changed since you "
                    "accepted this: it is open again. Rebuild the page.",
                    "action": (fix.get("action") if a else {"label": "Rebuild the page",
                                                            "button": "rebuild"}) or {},
                    "also": [], "item": None, "card": None,
                    "accepted": {"decision_id": a.get("id"), "reason": a.get("reason")} if a else None})
    return out


def effective(report: dict | None, decisions: list[dict] | None, *, slug: str, page_id: str,
              inputs_fp: str | None = None, build_cfg: dict | None = None,
              target_score: float | None = None) -> dict:
    """{status, green, how, issues, open}. status is the report's own status, or "auto_released"
    when the build blocked the page and every issue is now accepted or resolved. how: "build" |
    "settled" | None."""
    report = report if isinstance(report, dict) else {}
    dec = report.get("decision") if isinstance(report.get("decision"), dict) else {}
    status = report.get("status") or dec.get("status")
    items = issue_list(report, decisions, slug=slug, page_id=page_id, inputs_fp=inputs_fp,
                       build_cfg=build_cfg)
    open_ = [i for i in items if i["state"] == "open"]
    run_open = [i for i in open_ if i["kind"] in ("step", "fact")]
    res = {"status": status, "green": False, "how": None, "issues": items, "open": len(open_)}
    if status == "auto_released":
        # what the build released stays released, unless a step or a fact is still an open issue
        if not run_open:
            res.update(green=True, how="build")
        else:
            res["status"] = "exception"
        return res
    covers = COVERS.get(dec.get("blocked_by"))
    if status != "exception" or not covers or open_ or not any(i["kind"] in covers for i in items):
        return res
    if (report.get("fresh_check") or {}).get("agree") is False:
        return res                                        # the fresh read still disagrees
    if target_score is not None and not any(i["name"] == "readability" for i in items):
        rounds = report.get("rounds") or []
        kept = report.get("kept_round") or report.get("passed_round") or len(rounds)
        total = ((rounds[kept - 1].get("score") or {}).get("total")
                 if rounds and isinstance(kept, int) and 0 < kept <= len(rounds) else None)
        if not isinstance(total, (int, float)) or total < target_score:
            return res                                    # the score isn't there: not green
    res.update(status="auto_released", green=True, how="settled")
    return res


# ---------- the user's Accept ----------

def _reason(text) -> str:
    r = " ".join(str(text or "").split())
    if not r:
        raise ValueError("Accepting needs your reason, in a few words")
    return r


def accept_check(decisions_dir: Path, slug: str, report: dict, name: str, reason, *, page_id: str,
                 build_cfg: dict, inputs_fp: str | None = None, who: str = "user") -> dict:
    """Log the user's accept of an open check. A fact error (never_accept) is refused."""
    if name in never_accept():
        raise ValueError(f"{name} is about a wrong or unproven fact: it can't be accepted, only "
                         "fixed")
    reason = _reason(reason)
    return append_decision(decisions_dir, slug, step="write", subject=f"check:{name}",
                           action="accept", who=who, reason=reason,
                           evidence=accept_evidence(report, name, build_cfg, page_id, inputs_fp))


def accept_step(decisions_dir: Path, slug: str, step: str, reason, *, who: str = "user") -> dict:
    """The user accepts a failed / not built step: its card closes with the reason (subject
    "step:<step>"). A Write that made no page can't be accepted: nothing exists to release."""
    if step == "write":
        raise ValueError("A Write that made no page can't be accepted: use Try again")
    reason = _reason(reason)
    cards = [e for e in open_exceptions(load_decisions(decisions_dir, slug))
             if e.get("exception_kind") in ("step_failed", "not_built") and _step_of(e) == step]
    if not cards:
        raise ValueError(f"no open issue for the {step} step: reload the page")
    last = None
    for e in cards:
        last = append_decision(decisions_dir, slug, step=e["step"], subject=f"step:{step}",
                               action="resolve", who=who, overrules=e["id"], reason=reason,
                               evidence={"accepted": f"step:{step}"})
    return last


def accept_fact(decisions_dir: Path, slug: str, field: str, reason, *, who: str = "user") -> dict:
    """The user accepts a missing top fact as a gap: the page says nothing about it. Same record
    the build already honours (pipeline/build/loop.accepted_gaps)."""
    reason = _reason(reason)
    log = load_decisions(decisions_dir, slug)
    e = next((c for c in open_exceptions(log) if c.get("exception_kind") == "top_fact_gap"
              and _fact_field(c) == field), None) or append_decision(
        decisions_dir, slug, step="facts", subject=f"field:{field}", action="exception",
        exception_kind="top_fact_gap", reason=f"Top fact missing: {field}.",
        evidence={"field": field, "from": "issue list"})
    return append_decision(decisions_dir, slug, step="facts", subject=f"field:{field}",
                           action="resolve", who=who, overrules=e["id"], reason=reason,
                           evidence={"accepted": f"fact:{field}"})


def settle(decisions_dir: Path, slug: str, eff: dict, *, report_path: str = "") -> bool:
    """When effective() says the page is green by the user's decisions (how == "settled"): close
    the verdict cards (release_blocked, hard_fail_3x) and open ONE "ready to publish" card, as a
    build that released the page would. Idempotent. Returns whether it logged anything."""
    if not (eff.get("green") and eff.get("how") == "settled"):
        return False
    log = load_decisions(decisions_dir, slug)
    live = open_exceptions(log)
    did = False
    for e in live:
        if e.get("exception_kind") in VERDICT_KINDS and e.get("who") == "pipeline":
            append_decision(decisions_dir, slug, step=e["step"], subject=e["subject"],
                            action="resolve", who="pipeline", overrules=e["id"],
                            reason="Every issue is resolved or accepted: the page is released.",
                            evidence={"issues": [i["id"] for i in eff["issues"]]})
            did = True
    if not any(e.get("exception_kind") == "ready_to_publish" for e in live):
        append_decision(decisions_dir, slug, step="write", subject="run:write", action="exception",
                        exception_kind="ready_to_publish", who="pipeline",
                        reason="Every issue on the page is resolved or accepted, so it is "
                               "released without a rebuild. Publish it?",
                        evidence={"report": report_path, "issues": [
                            {"id": i["id"], "state": i["state"],
                             "reason": (i.get("accepted") or {}).get("reason")}
                            for i in eff["issues"]]})
        did = True
    return did

"""The release loop in plain words (the user, 2026-12-03: "is the loop properly shown and explain
to the users whats going on?" → "Yes, build it"). Reads only what the pipeline wrote:
report.rounds (failed, rejected, readability), fresh_checks / fresh_check, stopped, stop_card,
data/requests/<slug>__facts.result.json (research) and data/pages/<slug>/progress.json (live).
A field that is missing says "not recorded"; nothing is guessed.

  stop_sentence(report)            "Released after 3 rounds" / "Stopped after round 4: 2 rounds
                                   without progress" / "Stopped: 6 rounds used"
  round_lines(report, cfg)         one line per round: failed, fixed, newly failing, rejected,
                                   fresh-check findings
  research_lines(result, labels)   per missing fact: found / not found / needs you
  fresh_line(report)               the fresh check's verdict
  readability_line(round, target)  "Readability 58 (with fixed terms: 45) · target 60"
  progress_line(progress, cfg)     "Round 2 of 6 · reviser fixing … · 3 checks still open"
  stop_card_context(report, programme, cfg)
                                   report.stop_card in the 4-part card format
"""
from __future__ import annotations

import re

from app.page_checks import NAMES, check_ui, row_of

NR = "not recorded"


# pseudo-names in progress.json "fixing" (Build pages, 2026-12-03)
PSEUDO = {"partly_backed": "partly backed sentences", "fresh_check": "the fresh check's findings"}


def _label(name: str, cfg) -> str:
    if name in PSEUDO:
        return PSEUDO[name]
    key = row_of(cfg).get(name)
    return ((check_ui(cfg).get(key) or {}).get("name") if key else None) \
        or NAMES.get(name) or str(name).replace("_", " ").capitalize()


def _labels(names, cfg) -> str:
    out = []
    for n in names:
        lab = _label(n, cfg)
        if lab not in out:
            out.append(lab)
    return ", ".join(out)


def _rounds(report) -> list[dict]:
    r = report.get("rounds") if isinstance(report, dict) else None
    return [x for x in r if isinstance(x, dict)] if isinstance(r, list) else []


def stop_sentence(report) -> str:
    report = report if isinstance(report, dict) else {}
    n = len(_rounds(report))
    status = report.get("status") or (report.get("decision") or {}).get("status")
    if status == "auto_released":
        done = report.get("passed_round") or n
        return f"Released after {done} round{'s' if done != 1 else ''}" if done else \
            "Released (rounds not recorded)"
    why = report.get("stopped")
    if not isinstance(why, str) or not why.strip():
        return f"Why it stopped: {NR}"
    m = re.match(r"no progress in (\d+) rounds(?: after round (\d+))?", why)
    if m:
        k = int(m.group(1))
        at = int(m.group(2)) + k if m.group(2) else (n or None)   # the stall, not the last round
        return (f"Stopped after round {at}: {k} rounds without progress" if at else
                f"Stopped (round not recorded): {k} rounds without progress")
    m = re.match(r"rounds ran out \((\d+)\)", why)
    if m:
        return f"Stopped: {m.group(1)} rounds used"
    return f"Stopped: {why.strip()}"


def round_lines(report, cfg) -> list[str]:
    fresh = {fc.get("round"): fc for fc in (report or {}).get("fresh_checks") or []
             if isinstance(fc, dict)}
    out, prev = [], None
    for i, r in enumerate(_rounds(report), 1):
        n = r.get("round") or i
        parts = [f"Round {n}", r.get("agent") or f"agent {NR}"]
        failed = r.get("failed") if isinstance(r.get("failed"), list) else None
        if failed is None:
            parts.append(f"failed: {NR}")
        else:
            parts.append(f"failed: {_labels(failed, cfg) or 'nothing'}")
            if prev is not None:
                fixed = [x for x in prev if x not in failed]
                new = [x for x in failed if x not in prev]
                if fixed:
                    parts.append(f"fixed: {_labels(fixed, cfg)}")
                if new:
                    parts.append(f"newly failing: {_labels(new, cfg)}")
        rej = r.get("rejected")
        if rej:
            parts.append("rejected: " + (", ".join(map(str, rej)) if isinstance(rej, (list, tuple))
                                         else str(rej)))
        fc = fresh.get(n)
        if fc and not fc.get("agree"):
            k = len(fc.get("findings") or [])
            parts.append(f"fresh check: {k} finding{'s' if k != 1 else ''}")
        out.append(" · ".join(parts))
        prev = failed if failed is not None else prev
    return out


_RESEARCH = {"found": "found", "not_found": "not found", "needs_hand_save": "needs you",
             "needs_approval": "needs you"}


def research_lines(result, labels: dict) -> list[str]:
    res = (result or {}).get("results") if isinstance(result, dict) else None
    out = []
    for field, r in (res.items() if isinstance(res, dict) else []):
        if not isinstance(r, dict):
            continue
        word = _RESEARCH.get(r.get("status"), r.get("status") or NR)
        out.append(f"{labels.get(field, field)}: {word}"
                   + (f" ({r['reason']})" if r.get("reason") and word == "needs you" else ""))
    return out


def fresh_line(report) -> str:
    fc = (report or {}).get("fresh_check")
    if not isinstance(fc, dict):
        return f"Fresh check: {NR}"
    k = len(fc.get("findings") or [])
    head = f"Fresh check (a new reader, round {fc.get('round', NR)})"
    return f"{head}: agrees" if fc.get("agree") else \
        f"{head}: disagrees · {k} finding{'s' if k != 1 else ''}"


def readability_line(rnd, target) -> str:
    r = (rnd or {}).get("readability") if isinstance(rnd, dict) else None
    t = f" · target {target:g}" if isinstance(target, (int, float)) else f" · target {NR}"
    if not isinstance(r, dict) or not isinstance(r.get("prose_score"), (int, float)):
        return f"Readability: {NR}{t}"
    allw = r.get("prose_score_all_words")
    return (f"Readability {r['prose_score']:.0f}"
            + (f" (with fixed terms: {allw:.0f})" if isinstance(allw, (int, float)) else "") + t)


def progress_line(p, cfg) -> str | None:
    if not isinstance(p, dict) or p.get("done") or not isinstance(p.get("round"), int):
        return None
    parts = [f"Round {p['round']} of {p.get('max_rounds') or NR}",
             f"{p.get('agent') or f'agent {NR}'}"
             + (f" fixing {_labels(p['fixing'], cfg)}" if p.get("fixing") else "")]
    if isinstance(p.get("open"), int):
        parts.append(f"{p['open']} check{'s' if p['open'] != 1 else ''} still open")
    return " · ".join(parts)


def stop_card_context(report, programme: str, cfg) -> dict | None:
    card = (report or {}).get("stop_card")
    if not isinstance(card, dict):
        return None
    act = card.get("action") if isinstance(card.get("action"), dict) else {}
    why = stop_sentence(report)
    if act.get("for") and act.get("why"):
        why += f" · {_label(act['for'], cfg)}: {act['why']}"
    return {"about": f"{programme} · overview page",
            "tried": round_lines(report, cfg) or [NR],
            "why_not": why,
            "ways": [f"{act.get('label') or 'Rebuild the page'}"
                     + (f": for {_label(act['for'], cfg)}" if act.get("for") else "")]}


def kept_round(report) -> dict | None:
    """The round the page comes from (passed_round, else kept_round); None if not recorded:
    another round's numbers are never shown as the page's."""
    want = (report or {}).get("passed_round") or (report or {}).get("kept_round")
    return next((r for r in _rounds(report) if r.get("round") == want), None) if want else None


def research_title(result, when: str | None) -> str:
    """Research is kept per programme, not per run: say when it ran, never claim it is this
    run's."""
    return ("Latest research for missing facts ("
            + (f"ran {when}" if isinstance(result, dict) and result.get("at") and when
               else "time not recorded") + ")")


RUN_KINDS = {"hard_fail_3x", "release_blocked"}


def _ts(x):
    from datetime import datetime
    from datetime import timezone
    try:
        t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)     # naive = UTC, never a crash


def replaced_by_stop_card(exc: dict, report: dict) -> bool:
    """Only THIS run's run card gives way to the stop card: a write exception of a run kind,
    logged at or after the report was built. Without both times it stays visible."""
    if exc.get("step") != "write" or exc.get("exception_kind") not in RUN_KINDS:
        return False
    at, built = _ts(exc.get("at")), _ts((report or {}).get("built_at"))
    return bool(at and built and at >= built)


def superseded(exc: dict, report: dict, stop_enabled: bool = True) -> bool:
    """A run card (hard_fail_3x / release_blocked) stops speaking once a report exists: an
    older one is superseded by the newer run; this run's gives way to report.stop_card, but
    only when the stop card's action can be clicked."""
    if exc.get("step") != "write" or exc.get("exception_kind") not in RUN_KINDS:
        return False
    at, built = _ts(exc.get("at")), _ts((report or {}).get("built_at"))
    if not (at and built):
        return False
    return at < built or (bool((report or {}).get("stop_card")) and stop_enabled)


def stop_action_enabled(report: dict, open_gap: bool) -> bool:
    """Can report.stop_card's one action be clicked? An accept needs the check's open item in
    the report; accepting a gap needs an open gap."""
    card = (report or {}).get("stop_card")
    act = card.get("action") if isinstance(card, dict) and isinstance(card.get("action"), dict) else {}
    b = act.get("button")
    if b == "accept_gap":
        return open_gap
    if b in ("accept_keyword_skip", "accept_readability"):
        return any(isinstance(i, dict) and i.get("name") == act.get("for")
                   for i in (report or {}).get("open_checks") or [])
    return bool(card)


# create steps before Write (pipeline/create.py STEP_LABEL); a stop there leaves the old page
STEP_LABEL = {"research": "Research", "facts": "Facts", "images": "Images", "seo": "Keywords",
              "write": "Write"}


def stale_run(report: dict, progress) -> str | None:
    """The step a finished create run stopped at, when it stopped before Write and after this
    page was built: the page on screen is older than the last run. None otherwise (a live
    run, a stop at Write, an older run, or a time not recorded)."""
    if not isinstance(progress, dict) or not progress.get("done"):
        return None
    step = progress.get("stopped_at")
    if not isinstance(step, str) or step not in STEP_LABEL or step == "write":
        return None
    at, built = _ts(progress.get("at")), _ts((report or {}).get("built_at"))
    return step if at and built and at > built else None


def stale_line(report: dict, progress, when) -> str | None:
    step = stale_run(report, progress)
    if not step:
        return None
    made = progress.get("page_from") or (report or {}).get("built_at")   # Build pages' page_from
    return (f"This page is from {when(made)}. "
            f"The last rebuild stopped at {STEP_LABEL[step]}.")

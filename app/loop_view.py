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
  running_step(progress)           the loop step a running build is on (progress.json "step")
  overview_dot / loop_dot          How it works pictures 1 and 2 as Graphviz DOT (drawn by
                                   Streamlit itself, nothing online); route_rows/routes_html: 3
"""
from __future__ import annotations

import re

from app.page_checks import NAMES, check_ui, row_of
from pipeline.util import load_yaml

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
    m = re.match(r"no progress in (\d+) rounds(?: after round (\d+))?", why)   # kept for old reports (before job 1)
    if m:
        k = int(m.group(1))
        at = int(m.group(2)) + k if m.group(2) else (n or None)   # the stall, not the last round
        return (f"Stopped after round {at}: {k} rounds without progress" if at else
                f"Stopped (round not recorded): {k} rounds without progress")
    m = re.match(r"no progress: (.+?)(?: \((.*)\))?$", why)
    if m:          # the loop's escalation (job 1, the user 2026-12-06)
        return (f"Stopped after round {n}: " if n else "Stopped: ") + m.group(1) \
            + (f" ({m.group(2)})" if m.group(2) else "")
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


EVENT_LINE = {"code_checks_done": "code checks done", "judge_running": "judge reading changed text",
              "checks_done": "all checks done", "patch_kept": "patch kept",
              "patch_reverted": "patch reverted: it broke a check",
              "fresh_check_running": "fresh check reading the page",
              "fresh_check_done": "fresh check done"}


def progress_line(p, cfg) -> str | None:
    if not isinstance(p, dict) or p.get("done") or not isinstance(p.get("round"), int):
        return None
    parts = [f"Round {p['round']} of {p.get('max_rounds') or NR}",
             f"{p.get('agent') or f'agent {NR}'}"
             + (f" fixing {_labels(p['fixing'], cfg)}" if p.get("fixing") else "")]
    if isinstance(p.get("open"), int):
        parts.append(f"{p['open']} check{'s' if p['open'] != 1 else ''} still open")
    if p.get("check_event") in EVENT_LINE:      # live per check and per patch (job 1, 2026-12-06)
        parts.append(EVENT_LINE[p["check_event"]])
    return " · ".join(parts)


def stop_card_context(report, programme: str, cfg) -> dict | None:
    card = (report or {}).get("stop_card")
    if not isinstance(card, dict):
        return None
    act = card.get("action") if isinstance(card.get("action"), dict) else {}
    why = stop_sentence(report)
    if act.get("for") and act.get("why"):
        why += f" · {_label(act['for'], cfg)}: {act['why']}"
    conflict = card.get("conflict") if isinstance(card.get("conflict"), dict) else None
    return {"about": f"{programme} · overview page",
            # the pair the loop gave up on, and one action for every open check (job 1)
            "conflict": (f"{_label(conflict.get('fixed'), cfg)} vs {_label(conflict.get('broke'), cfg)}: "
                         "fixing one broke the other") if conflict and conflict.get("fixed")
            and conflict.get("broke") else None,
            "open": [f"{_label(o['check'], cfg)}: {o['action'].get('label') or 'Rebuild the page'}"
                     for o in card.get("open") or []
                     if isinstance(o, dict) and o.get("check") and isinstance(o.get("action"), dict)],
            "tried": round_lines(report, cfg) or [NR],
            "why_not": why,
            "ways": [f"{act.get('label') or 'Rebuild the page'}"
                     + (f": for {_label(act['for'], cfg)}" if act.get("for") else "")],
            # term research (Control 2026-12-04): listed only, no button until the user says
            # which approval flow a host goes to
            "approvals": [a for a in card.get("approvals") or []
                          if isinstance(a, dict) and a.get("host")],
            "term_gaps": [g for g in card.get("term_gaps") or [] if isinstance(g, dict)]}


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


# ---------- How the agents work (Control 2026-12-03) ----------

def loop_parts():
    """(LOOP_STEPS, LOOP_EDGES) from pipeline/build/fix_loop.py."""
    from pipeline.build.fix_loop import LOOP_EDGES, LOOP_STEPS
    return LOOP_STEPS, LOOP_EDGES


def build_state(p, alive: bool) -> str | None:
    """'running' / 'stopped' for an unfinished progress.json, None when finished or unknown.
    alive = the run's process still lives (pipeline/create.page_lock, or a Workbench run of
    this page): an unfinished file whose process is gone was killed (audit 2026-12-05)."""
    if not isinstance(p, dict) or p.get("done"):
        return None
    return "running" if alive else "stopped"


def error_line(p) -> str | None:
    """A build that died with an error (progress.json done, status "error", written by
    pipeline/build/command.py): the step it died in and why. None otherwise."""
    if not isinstance(p, dict) or not p.get("done") or p.get("status") != "error":
        return None
    labels = loop_parts()[0]
    step = labels.get(p.get("step")) if isinstance(p.get("step"), str) else None
    rnd = f" in round {p['round']}" if isinstance(p.get("round"), int) else ""
    where = f" at {step}{rnd}" if step else (rnd or " at a step that wasn't recorded")
    why = str(p.get("error") or "no reason recorded")
    return f"The last build stopped with an error{where}: {why}"


STOPPED_LINE = ("The last build stopped without finishing: its process ended (killed, or the "
                "computer slept). Rebuild this page starts it again.")


def running_step(p) -> str | None:
    """The build-loop step a running build is on; None when done or unknown. A progress.json
    from before the step field: writer = write, reviser = revise."""
    steps, _ = loop_parts()
    if not isinstance(p, dict) or p.get("done"):
        return None
    if "step" in p:
        if p["step"] == "write" and p.get("agent") == "reviser":   # a rebuild starts revising
            return "revise"
        return p["step"] if p["step"] in steps else None
    return {"writer": "write", "reviser": "revise"}.get(p.get("agent"))


# ---------- How it works: three pictures (the user 2026-12-04: "Yes, build it") ----------
# Read from the code and config, never drawn by hand. 1 the create steps (pipeline/create.py
# STEP_ORDER) each with its "good enough?" gate (pipeline/step_gates.py, settings step_gates);
# 2 the build loop (pipeline/build/fix_loop.py LOOP_STEPS, LOOP_EDGES); 3 where a check still open
# after the loop goes (config/build.yaml checks[].owner, routing).

STEP_NOTES = {"research": "iu.de + allowed sources", "facts": "facts with quotes",
              "images": "IU pictures", "seo": "keyword plan"}
# picture 3 reads each check's own stop-card action (config/build.yaml check_fixes) and its
# owner's route (routing, pipeline/build/stop_card.route). Only Facts research runs on its own,
# and only for the checks pipeline/create.facts_to_research really researches.
AUTO_TEXT = ("Facts research looks once on the allowed sources; found: Write runs again. "
             "Not found, or it needs a saved page or an approval: ")


# the agent each box runs, its model from config/models.yaml (the user 2026-12-04: "Yes, show
# models"). Boxes not listed are code only.
AGENT_NODE = {"request_agent": "define", "extractor": "step:facts", "writer": "write",
              "judge": "checks", "reviser": "revise", "fresh_check": "fresh_check"}
# the model a call really gets when it differs from its own entry: none since command.py passes
# fresh_check to the loop (Control 2026-12-04)
EFFECTIVE: dict = {}


def model_name(model_id: str) -> str:
    """claude-sonnet-5-5 -> Sonnet 5.5; any other id as it is."""
    m = re.fullmatch(r"claude-([a-z]+)-(\d+)-(\d+)", str(model_id))
    return f"{m.group(1).capitalize()} {m.group(2)}.{m.group(3)}" if m else str(model_id)


def _agent_lines(name: str, models: dict) -> str:
    out = []
    for agent, node in AGENT_NODE.items():
        mid = models.get(EFFECTIVE.get(agent, agent))
        if node == name and mid:
            note = f" ({EFFECTIVE[agent]}'s model)" if agent in EFFECTIVE else ""
            out.append("\\n" + _q(f"{agent}: {model_name(mid)}{note}"))
    return "".join(out)


def _q(text: str) -> str:
    return str(text).replace('"', '\\"')


def _tries_text(n: int) -> str:
    return "no re-run" if not n else f"{n} re-run" + ("s" if n != 1 else "")


def _load_cfg(name: str) -> dict:
    import yaml
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    return load_yaml(root / "config" / name)


def _running_set(step) -> set:
    return {step} if isinstance(step, str) else set(step or ())


def _dot(out: list, name: str, label: str, models: dict, mark: bool, extra: str = "") -> None:
    """One node; label lines joined with \\n (DOT's own line break), the agent's model added."""
    text = _q(label) + _agent_lines(name, models)
    if mark:
        text += "\\n(running now)"
        extra += ', fillcolor="#ffd54f", penwidth=2'
    out.append(f'  "{name}" [label="{text}"{extra}];')


def overview_dot(step=None, models: dict | None = None, tries: dict | None = None) -> str:
    """Picture 1: Define, the create steps, Publish. Each step before Write shows its gate and
    how often it may re-run; Write is the build loop (picture 2), marked while it runs."""
    from pipeline.create import STEP_LABEL, STEP_ORDER
    rules = (_load_cfg("settings.yaml").get("step_gates") or {}).get("labels") or {}
    models = models if models is not None else (_load_cfg("models.yaml").get("agents") or {})
    if tries is None:
        tries = (_load_cfg("settings.yaml").get("step_gates") or {}).get("tries") or {}
    running = _running_set(step)
    out = ["digraph overview {", "  rankdir=TB; nodesep=0.3; ranksep=0.45;",
           '  node [shape=box, style="rounded,filled", fillcolor="#eeeeee", fontname="Helvetica", fontsize=12];',
           '  edge [fontname="Helvetica", fontsize=10];']
    _dot(out, "define", "Define\\nchat, page request", models, False)
    for s in STEP_ORDER:
        if s == "write":
            _dot(out, "step:write", "Build loop\\nsee picture 2", models, bool(running),
                 ', fillcolor="#e8e3ff"')
            continue
        gate = (f"\\ngate: {rules[s]}\\n{_tries_text(int(tries.get(s, 0)))}"
                if s in rules else "")
        _dot(out, f"step:{s}", f"{STEP_LABEL[s]}\\n{STEP_NOTES.get(s, '')}{gate}", models, False,
             ', fillcolor="#e3f2fd"')
    _dot(out, "publish", "Publish (local)\\nthe user clicks", models, False)
    chain = ["define", *[f"step:{s}" for s in STEP_ORDER], "publish"]
    half = (len(chain) + 1) // 2           # two rows, so it reads without sideways scrolling:
    for i, (a, b) in enumerate(zip(chain, chain[1:])):     # row 2 runs right to left (a snake)
        out.append(f'  "{b}" -> "{a}" [dir=back];' if i >= half else f'  "{a}" -> "{b}";')
    for row in (chain[:half], chain[half:]):
        out.append("  { rank=same; " + " ".join(f'"{n}";' for n in row) + " }")
    out.append("}")
    return "\n".join(out)


def loop_dot(step=None, models: dict | None = None, max_rounds: int | None = None) -> str:
    """Picture 2: the build loop's own steps and moves (pipeline/build/fix_loop.py), each agent
    with its model; the step a running build is on is marked."""
    models = models if models is not None else (_load_cfg("models.yaml").get("agents") or {})
    if max_rounds is None:
        max_rounds = int(_load_cfg("settings.yaml").get("max_rounds", 3))
    running = _running_set(step)
    loop_steps, loop_edges = loop_parts()
    from app.how_view import tier_order_text
    tiers = tier_order_text(_load_cfg("build.yaml"))
    out = ["digraph loop {", "  rankdir=TB; nodesep=0.5; ranksep=0.4;",
           '  node [shape=box, style="rounded,filled", fillcolor="#e8e3ff", fontname="Helvetica", fontsize=12];',
           '  edge [fontname="Helvetica", fontsize=10];',
           f'  label="Build loop: up to {max_rounds} rounds. Priority: {_q(tiers)}"; labelloc=t; fontname="Helvetica"; fontsize=12;']
    for name, label in loop_steps.items():
        _dot(out, name, label, models, name in running)
    _dot(out, "done", "Release decision\\nfresh check first", models, False,
         ', fillcolor="#eeeeee"')
    _dot(out, "open", "Checks still open\\nsee picture 3", models, False,
         ', fillcolor="#ffffff", style="rounded,dashed"')
    for a, b, label in loop_edges:
        if a == "start":
            continue
        attrs = ([f'label="{_q(label)}"'] if label else []) + \
            (["constraint=false"] if (a, b) == ("revise", "checks") else [])
        out.append(f'  "{a}" -> "{b}"' + (f" [{', '.join(attrs)}]" if attrs else "") + ";")
    out.append('  "done" -> "open" [style=dashed, label="not released"];')
    out.append("}")
    return "\n".join(out)


def _researched(check: str) -> bool:
    """Does Create page research this check's fact on its own? Asks the code itself."""
    from pipeline.create import facts_to_research
    rep = {"stop_card": {"routes": {check: "facts_research"}},
           "decision": {"top_fact_gaps": ["any"]}}
    return bool(facts_to_research(rep))


def _check_name(check: str, cfg: dict) -> str:
    """The catalogue row's label when the row is just this check, else the code check's name."""
    single = {e["members"][0]: str(e.get("label") or "")
              for e in (cfg.get("checks") or {}).values()
              if isinstance(e, dict) and e.get("members") and len(e["members"]) == 1}
    return single.get(check) or NAMES.get(check) or check.replace("_", " ")


def route_rows(build_cfg: dict | None = None) -> list[dict]:
    """Picture 3: one row per thing that happens to a check still open after the loop: the
    checks, what happens next (their stop-card action from check_fixes) and who starts it.
    Only Facts research runs on its own; every other row waits for the user's click."""
    from pipeline.build.stop_card import route
    cfg = build_cfg if build_cfg is not None else _load_cfg("build.yaml")
    rows: dict[tuple, dict] = {}
    for check, fix in (cfg.get("check_fixes") or {}).items():
        if not isinstance(fix, dict):
            continue
        target = route(fix, cfg)
        act = fix.get("action") if isinstance(fix.get("action"), dict) else {}
        label = str(act.get("label") or f"goes to {target}").replace("{field}", "fact")
        also = [str(x.get("label")) for x in fix.get("also") or []
                if isinstance(x, dict) and x.get("label")]
        auto = target == "facts_research" and _researched(check)
        nxt = (AUTO_TEXT if auto else "The stop card offers: ") + " or ".join([label, *also])
        row = rows.setdefault((auto, nxt), {"target": target, "checks": [], "next": nxt,
                                            "auto": auto})
        name = _check_name(check, cfg)
        if name not in row["checks"]:
            row["checks"].append(name)
    return sorted(rows.values(), key=lambda r: (not r["auto"], r["next"]))


def routes_html(rows: list[dict]) -> str:
    from html import escape
    body = "".join(
        f"<tr><td>{escape(', '.join(r['checks']))}</td><td>{escape(r['next'])}</td>"
        f"<td>{'On its own, then your click' if r['auto'] else 'Your click'}</td></tr>"
        for r in rows)
    return ("<table class='wb-pages wb-routes'><thead><tr><th>Checks still open</th>"  # html-safe: body is built above with escape()
            "<th>What happens next</th><th>Who starts it</th></tr></thead><tbody>"
            + body + "</tbody></table>")


def gate_results_html(runs: dict) -> str:
    """The last run's step gates per programme (data/pages/<slug>/step_gates.json, written by
    pipeline/create.py): passed / passed after N re-runs / not good enough, with the reason.
    A broken file or entry is skipped, never guessed."""
    from html import escape
    from pipeline.create import STEP_LABEL
    rows = []
    for name, doc in runs.items():
        gates = doc.get("gates") if isinstance(doc, dict) else None
        for g in gates if isinstance(gates, list) else []:
            if not isinstance(g, dict) or g.get("step") not in STEP_LABEL:
                continue
            n = int(g.get("tries_used") or 0) if str(g.get("tries_used") or 0).isdigit() else 0
            if g.get("ok") is True:
                state = "passed" + (f" after {_tries_text(n)}" if n else "")
            else:
                state = "not good enough" + (f" after {_tries_text(n)}" if n else "")
            why = str(g.get("reason") or "")
            missing = [str(m) for m in g.get("missing") or [] if isinstance(m, (str, int))]
            if missing and not g.get("ok"):
                why += f" ({', '.join(missing[:5])})"
            rows.append(f"<tr><td>{escape(str(name))}</td><td>{escape(STEP_LABEL[g['step']])}</td>"
                        f"<td>{escape(state)}</td><td>{escape(why)}</td></tr>")
    if not rows:
        return "<p class='wb-small'>No run has gate results yet: the next Create page or Rebuild writes them.</p>"
    return ("<table class='wb-pages'><thead><tr><th>Programme</th><th>Step</th><th>Result</th>"
            "<th>Why</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


# ---------- 'What the agents did': two short lines (Control 2026-12-04, the user: "easy to read
# and the section should be quite short") ----------

def _count(c) -> tuple[int, int] | None:
    if isinstance(c, dict) and isinstance(c.get("passed"), int) and isinstance(c.get("total"), int):
        return c["passed"], c["total"]
    return None


def _gate_reason(gate: dict) -> str:
    """The rejection in a few words: from the counts, else from the logged reason."""
    counts = gate.get("counts") if isinstance(gate.get("counts"), dict) else {}
    reason = str(gate.get("reason") or "")
    j = _count(counts.get("judge"))
    m = re.search(r"judge eval (\d+)/(\d+)", reason)
    if reason.startswith("judge eval") and (j or m):
        p, t = j or (int(m.group(1)), int(m.group(2)))
        need = re.search(r"below (\d+%)", reason)
        return f"{p}/{t} judge cases passed" + (f", {need.group(1)} needed" if need else "")
    if reason.startswith("loop regression"):
        lo = _count(counts.get("loop"))
        if lo:
            return f"{lo[1] - lo[0]} of {lo[1]} repair cases failed"
        n = len(reason.split(" — ")[0].split(": ", 1)[-1].split("; "))
        return f"{n} repair case{'s' if n != 1 else ''} failed"
    return "see the prompt gate log"


def prompt_gate_line(gate) -> str | None:
    """report.prompt_gate in one line, or None (no gate ran for this build)."""
    if not isinstance(gate, dict):
        return None
    status = gate.get("status")
    used = ("the last good version was used" if gate.get("use") == "active"
            else "no earlier good version, so the new one was used")
    if status == "unchanged":
        return "Prompt tests: no change since the last build"
    if status == "accepted":
        counts = gate.get("counts") if isinstance(gate.get("counts"), dict) else {}
        parts = [f"{c[0]}/{c[1]} {label} cases" for key, label in (("judge", "judge"), ("loop", "repair"))
                 if (c := _count(counts.get(key)))]
        return "Prompt tests: passed" + (f" ({', '.join(parts)})" if parts else "")
    if status == "rejected":
        return f"Prompt tests: new prompt rejected ({_gate_reason(gate)}); {used}"
    if status == "not_run":
        return f"Prompt tests: not run (the tests didn't finish); {used}"
    return None


_FIT = {"image_fit_other_page": "from another programme's page",
        "image_fit_other_programme": "names another programme"}


def picture_skips(sel_log) -> dict | None:
    """The image fit (E6) in one line plus details for the fold, or None. Counted: distinct
    pictures left out for coming from another programme's page or naming another programme.
    A slot misfit (fit entries) is only a try for one spot, the picture may sit in another:
    it shows in the fold, never in the count. Seals, logos and SVGs were always left out."""
    if not isinstance(sel_log, dict):
        return None
    rows = [r for key in ("candidates", "fit")
            for r in (sel_log.get(key) if isinstance(sel_log.get(key), list) else [])
            if isinstance(r, dict) and isinstance(r.get("rule"), str)]
    skipped, seen = [], set()
    for r in rows:
        if r["rule"] in _FIT and not r.get("kept") and (r.get("image_id"), r["rule"]) not in seen:
            seen.add((r.get("image_id"), r["rule"]))
            skipped.append(r)
    tries = [r for r in rows if r["rule"] == "image_fit_slot"]
    if skipped:
        by: dict = {}
        for r in skipped:
            by[r["rule"]] = by.get(r["rule"], 0) + 1
        why = (_FIT[next(iter(by))] if len(by) == 1
               else ", ".join(f"{n} {_FIT[k]}" for k, n in by.items()))
        details = [str(r.get("reason") or r["rule"]) for r in skipped] + \
            [f"Tried for the {r.get('slot') or 'a'} spot, not used there: {r.get('reason') or 'no reason logged'}"
             for r in tries]
        return {"line": f"Pictures: {len(skipped)} skipped ({why})", "details": details}
    if any(r["rule"] == "image_fit_hub_unknown" for r in rows):
        return {"line": "Pictures: page check not run (this programme's own page is unknown)", "details": []}
    return None


def agents_did_extra_html(gate, sel_log) -> str:
    """At most two short lines for 'What the agents did'; the picture details in a fold.
    Empty when there's nothing to say."""
    from html import escape
    out = []
    line = prompt_gate_line(gate)
    if line:
        out.append(f"<p class='wb-small'>{escape(line)}</p>")
    pics = picture_skips(sel_log)
    if pics:
        out.append(f"<p class='wb-small'>{escape(pics['line'])}</p>")
        if pics["details"]:
            out.append("<details class='wb-small'><summary>Which pictures and why</summary><ul>"
                       + "".join(f"<li>{escape(d)}</li>" for d in pics["details"]) + "</ul></details>")
    return "".join(out)

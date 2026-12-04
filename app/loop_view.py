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
  pipeline_dot(step)               the whole page pipeline as Graphviz DOT, that step marked;
                                   drawn by Streamlit itself, nothing online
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


# ---------- How the agents work (Control 2026-12-03) ----------

def loop_parts():
    """(LOOP_STEPS, LOOP_EDGES) from pipeline/build/loop.py."""
    from pipeline.build.loop import LOOP_EDGES, LOOP_STEPS
    return LOOP_STEPS, LOOP_EDGES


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


# ---------- the whole pipeline (the user 2026-12-03: "Show the whole pipeline") ----------
# Read from the code and config, never drawn by hand: the create steps (pipeline/create.py
# STEP_ORDER), the build loop (pipeline/build/loop.py LOOP_STEPS, LOOP_EDGES), the checks and their groups and
# where an open check goes (config/build.yaml check_groups, checks, routing).

PIPELINE_NODES = {   # the steps around the create run; source in brackets
    "define": "Define the page\\n(Workbench chat, page request)",
    "questions": "FAQ questions research\\n(when stale, before the steps)",
    "facts_research": "Facts research\\nfor missing facts (allowed sources)",
    "lighthouse": "Lighthouse fix round",
    "pipeline_team": "Bug report\\n(pipeline team)",
    "publish": "Publish (local)\\nthe user marks the live version",
    "refresh": "Refresh loop\\n(sources re-checked, rebuild what changed)",
}
STEP_NOTES = {"research": "snapshots of iu.de + allowed sources",
              "facts": "agents extract facts with quotes; coded gates",
              "images": "IU pictures reused", "seo": "keyword plan, cached volumes",
              "write": "the build loop below"}
ROUTE_NODE = {"keywords_step": "step:seo", "facts_research": "facts_research",
              "lighthouse_round": "lighthouse", "pipeline_team": "pipeline_team"}
NOT_BUILT = {   # cut in the reset (git e657b47, 2026-12-02); not rebuilt on this branch
    "ab_test": "A/B test + learnings\\nnot built: cut in reset 2026-12-02",
    "personalisation": "Personalisation (variants, flows)\\nnot built: cut in reset 2026-12-02",
}


# the agent each box runs, its model from config/models.yaml (the user 2026-12-04: "Yes, show
# models"). Boxes not listed are code only.
AGENT_NODE = {"request_agent": "define", "extractor": "step:facts", "writer": "write",
              "judge": "checks", "reviser": "revise", "fresh_check": "done"}
# the model a call really gets: pipeline/build/command.py hands the loop only writer, judge and
# reviser, so the fresh check falls back to the judge's model (loop.py fresh())
EFFECTIVE = {"fresh_check": "judge"}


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


def pipeline_dot(step: str | set[str] | None, build_cfg: dict | None = None,
                 models: dict | None = None) -> str:
    """The whole page pipeline as Graphviz DOT, the running build-loop step(s) marked: one
    step name, a set of them (several programmes building), or None."""
    import yaml
    from pathlib import Path
    from pipeline.create import STEP_LABEL, STEP_ORDER
    root = Path(__file__).resolve().parents[1]
    if build_cfg is None:
        build_cfg = yaml.safe_load((root / "config/build.yaml").read_text(encoding="utf-8"))
    if models is None:
        models = (yaml.safe_load((root / "config/models.yaml").read_text(encoding="utf-8"))
                  or {}).get("agents") or {}
    running = {step} if isinstance(step, str) else set(step or ())
    out = ["digraph pipeline {", "  rankdir=TB; compound=true; newrank=true;",
           '  node [shape=box, style="rounded,filled", fillcolor="#f2f0ff", fontname="Helvetica", fontsize=11];',
           '  edge [fontname="Helvetica", fontsize=9];']

    def node(name, label, extra=""):
        out.append(f'  "{name}" [label="{_q(label)}{_agent_lines(name, models)}"{extra}];')

    def edge(a, b, label=None, dashed=False, back=False):
        attrs = ([f'label="{_q(label)}"'] if label else []) + (["style=dashed"] if dashed else [])
        if back:                         # a way back: drawn, but it doesn't move the boxes
            attrs.append("constraint=false")
        out.append(f'  "{a}" -> "{b}"' + (f" [{', '.join(attrs)}]" if attrs else "") + ";")

    node("define", PIPELINE_NODES["define"])
    node("questions", PIPELINE_NODES["questions"])
    for s in STEP_ORDER:
        node(f"step:{s}", f"{STEP_LABEL[s]}\\n{STEP_NOTES.get(s, '')}", ', fillcolor="#e3f2fd"')
    edge("define", "questions")
    edge("questions", f"step:{STEP_ORDER[0]}")
    for a, b in zip(STEP_ORDER, STEP_ORDER[1:]):
        edge(f"step:{a}", f"step:{b}")

    # the build loop, from the steps and moves the loop itself declares
    loop_steps, loop_edges = loop_parts()
    out.append('  subgraph cluster_loop { label="Build loop (Write)"; style="rounded"; color="#9e9e9e";')
    for name in [*loop_steps, "done"]:
        label = ("Release decision\\nreleased, or a top-fact gap for the user"
                 if name == "done" else loop_steps[name])
        extra = ""
        if name in running:
            label += "\\n(running now)"
            extra = ', fillcolor="#ffd54f", penwidth=2'
        node(name, label, extra)
    out.append('    subgraph cluster_checks { label="The checks (each blocks on its own)"; style="dashed"; color="#bdbdbd";')
    checks = build_cfg.get("checks") or {}
    for grp in build_cfg.get("check_groups") or []:
        lines = "\\l".join("• " + _q((checks.get(c) or {}).get("label") or c) for c in grp["checks"])
        out.append(f'      "group:{grp["key"]}" [label="{_q(grp["label"])}\\l{lines}\\l", '
                   'fillcolor="#ffffff", fontsize=10];')
    keys = [g["key"] for g in build_cfg.get("check_groups") or []]
    for a, b in zip(keys, keys[1:]):                  # one column, top to bottom
        out.append(f'      "group:{a}" -> "group:{b}" [style=invis];')
    out.append("    }")
    out.append("  }")
    edge(f"step:{STEP_ORDER[-1]}", "write")
    for a, b, label in loop_edges:
        if a == "start" or (a, b) == ("keep_best", "done"):    # Write leads in; stop card after
            continue
        edge(a, b, label, a == "decide", back=(a, b) == ("revise", "checks"))
    if keys:
        out.append(f'  "checks" -> "group:{keys[0]}" [lhead=cluster_checks, arrowhead=none, '
                   'color="#bdbdbd", label="runs"];')

    # open checks after the loop: the stop card sends each to its owner (config routing)
    for name, label in PIPELINE_NODES.items():
        if name not in ("define", "questions"):
            node(name, label)
    seen = set()
    for owner, target in (build_cfg.get("routing") or {}).items():
        to = ROUTE_NODE.get(target)
        if to and to not in seen:
            seen.add(to)
            owners = [o for o, t in build_cfg["routing"].items() if t == target]
            edge("keep_best", to, "open " + "/".join(owners) + " check", True,
                 back=to == "step:seo")
    edge("facts_research", "write", "write again", back=True)
    edge("done", "publish", "released: the user clicks")
    edge("publish", "refresh")
    edge("refresh", f"step:{STEP_ORDER[0]}", "sources changed", True, back=True)
    for name, label in NOT_BUILT.items():
        node(name, label, ', style="dashed,rounded", fillcolor="#ffffff", fontcolor="#9e9e9e", color="#9e9e9e"')
    out.append('  "publish" -> "ab_test" [style=dashed, color="#9e9e9e"];')
    out.append('  "ab_test" -> "personalisation" [style=dashed, color="#9e9e9e"];')
    out.append("}")
    return "\n".join(out)

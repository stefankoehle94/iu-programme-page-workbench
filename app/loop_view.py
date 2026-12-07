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
  readability_line(round, target)  "Readability 58 (with fixed terms: 45) · target 50"
  progress_line(progress, cfg)     "Round 2 of 6 · reviser fixing … · 3 checks still open"
  stop_card_context(report, programme, cfg)
                                   report.stop_card in the 4-part card format
  running_step(progress)           the loop step a running build is on (progress.json "step")
  overview_dot / loop_dot          How it works pictures 1 and 2 as Graphviz DOT (drawn by
                                   Streamlit itself, nothing online)
  AGENT_JOB / AGENT_WHY / AGENT_EVALS / AGENT_FAILS   the agent table (how_view.agent_rows)
  STEP_EVALS                       the evals that check each create step (picture 1, how_view)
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


# ---------- How it works: two pictures (the user 2026-12-04: "Yes, build it"; v2 2026-12-06) ----------
# Read from the code and config, never drawn by hand. 1 the create steps (pipeline/create.py
# STEP_ORDER) as one left-to-right row, each with its "good enough?" gate (pipeline/step_gates.py,
# settings step_gates) and the evals that check it (STEP_EVALS below); 2 the build loop
# (pipeline/build/fix_loop.py LOOP_STEPS, LOOP_EDGES).

# The evals that check each create step: (short name for the picture, what it checks, the module
# or file that does it, when it runs). tests/test_how_it_works_v2.py: every create step has
# entries, every path exists and every "when" is one of WHEN, so a renamed module or a new step
# fails a test instead of a stale screen.
WHEN = ("every time", "before a real build", "in the automatic test suite, offline",
        "when asked, from the command line")
STEP_EVALS = {
    "research": [("source checks (source evals)", "a new source website (host) is used only after it "
                  "passes a fixed list of tests; websites a person lists in config/sources.yaml "
                  "are used as listed (run by: python -m pipeline.run source-evals)",
                  "pipeline/source_evals.py", "when a new website is first needed")],
    "facts": [("fact checks", "each fact against its quote: extra words, a negation, a wrong degree",
               "pipeline/fact_decide.py", WHEN[0]),
              ("fact-reader tests (extractor evals)", "how many extracted facts are right and how "
               "many real facts are found (precision and recall) on labelled facts; the automatic "
               "test suite fails when the fact reader's instructions (extractor prompt) changed "
               "without a passing test run",
               "pipeline/extractor_evals.py", WHEN[2])],
    "images": [("picture fit", "a picture must fit this programme and its place on the page (slot); "
                "every skipped picture is written down (logged) with its rule",
                "pipeline/images/select.py", WHEN[0])],
    "seo": [("keyword list check", "no fact, no keyword; the keyword list is checked before it "
             "is saved", "pipeline/keywords/service.py", WHEN[0])],
    "write": [("page checks", "every page check, must-pass rules (hard gates) first, on every try "
               "(round)", "config/build.yaml", WHEN[0]),
              ("change test (prompt and rule gate)", "changed AI instructions (prompt) or rules "
               "must pass the write-and-check cycle's tests (and the second AI's tests when its "
               "instructions changed) before a real build",
               "pipeline/build/prompt_gate.py", WHEN[1]),
              ("check tests (check evals)", "each check is proven by a deliberately wrong page "
               "(planted error) that must fail it and a known-good page that must pass it",
               "pipeline/build/evals.py", WHEN[2])],
}


# the agent each box runs, its model from config/models.yaml (the user 2026-12-04: "Yes, show
# models"). Boxes not listed are code only.
AGENT_NODE = {"request_agent": "define", "extractor": "step:facts", "writer": "write",
              "judge": "checks", "reviser": "revise", "fresh_check": "fresh_check"}
# one line per agent for the How it works block (a drift test needs a job for every agent above)
AGENT_JOB = {
    "request_agent": "Talks with the user in the Workbench chat and turns the request into a page brief.",
    "extractor": "Reads the saved sources and pulls out facts, each with a word-for-word quote (verbatim quote).",
    "writer": "Writes the page from the facts, in the style guide.",
    "judge": "Checks that every claim is backed by its facts and the page follows the rules. Only real "
             "breaks block the release (Sie to the reader, pressure, an unsupported claim); "
             "style points are notes for the fixer.",
    "reviser": "Rewrites only the sections the checks marked as failed, one call per try (round).",
    "fresh_check": "Reads the finished page again as a new reader with no memory of earlier tries "
                   "(fresh context) before it can be released.",
}
# plain job name first, the agent's own name in brackets (How it works table and pictures)
AGENT_PLAIN = {"request_agent": "Chat helper (request agent)", "extractor": "Fact finder (extractor)",
               "writer": "Page writer (writer)", "judge": "Second AI reviewer (judge)",
               "reviser": "Fixer (reviser)", "fresh_check": "Final reader (fresh check)"}
# why each agent exists (the table on How it works; a drift test needs one for every agent)
AGENT_WHY = {
    "request_agent": "The user defines a page in plain words; the agent turns that into a "
                     "brief the system can build from, which the user confirms.",
    "extractor": "Facts are the only thing a page may say, so reading them from the sources is "
                 "its own job, kept apart from writing.",
    "writer": "One draft from the saved facts keeps later tries cheap: they fix only parts of "
              "it (patch).",
    "judge": "The checker is not the writer: it reads the claims separately from the draft.",
    "reviser": "It fixes only what the checks marked as failed, so a fix does not rewrite what "
               "already passed.",
    "fresh_check": "A reader with no memory of the earlier tries catches what the try-by-try "
                   "view got used to.",
}
# the evals that check each agent's outcome: (what it checks, the module that does it). Every
# path must exist (tests/test_how_it_works_v2.py). Nothing own = said so, never hidden.
AGENT_EVALS = {
    "request_agent": [("labelled chat test cases, graded by code; a minimum pass rate must be met",
                       "app/chat_evals.py")],
    "extractor": [("how many extracted facts are right and how many real facts are found "
                   "(precision and recall) on labelled facts", "pipeline/extractor_evals.py"),
                  ("each extracted fact checked against its quote", "pipeline/fact_decide.py")],
    "writer": [("the page checks, on every try (round)", "config/build.yaml"),
               ("test pages with deliberate faults (planted failures) must be fixed with the "
                "current instructions to the AI (prompt) (test E1)", "pipeline/build/prompt_gate.py"),
               ("every page check has a deliberately wrong test page (planted error) that must "
                "fail it", "pipeline/build/evals.py")],
    "judge": [("a set of labelled example sentences (test E2): below the required pass rate the "
               "judge's instructions (prompt) are rejected", "pipeline/build/evals.py")],
    "reviser": [("test pages with deliberate faults must be fixed within the limit on tries "
                 "(test E1)", "pipeline/build/prompt_gate.py"),
                ("the safety check (regression guard) undoes a fix that breaks a check of "
                 "equal or higher priority", "pipeline/build/fix_loop.py")],
    "fresh_check": [("no test of its own: it shares the judge's marking scheme and answer format, "
                     "so the judge's tests cover that part; its own instructions (prompt) are "
                     "not in the change test (prompt gate)", "pipeline/build/evals.py")],
}
# what happens when an agent fails: only what the code does. Texts are built in
# how_view.agent_failure from the real constants, so a changed pause or retry shows up.
AGENT_FAILS = {
    "request_agent": ("app/request_agent.py", "The chat says the AI model could not be reached "
                      "and saves nothing; the user tries again."),
    "extractor": ("pipeline/extract.py", "A broken answer is asked for once more; a temporary "
                  "error (overload, usage limit, timeout) waits {extract_pause} s and asks again. "
                  "A second failure marks that source as failed and the build goes on with the "
                  "others; facts already saved from it are kept. Not logged in stops the build "
                  "and saves nothing."),
    "writer": ("pipeline/build/agents.py", "An empty or garbled answer, a timeout or an "
               "overload is asked once more after {retry_pause} s. A second failure ends "
               "the build, with the error shown on the page's Workbench view; not logged "
               "in is never retried and stops the build."),
    "judge": ("pipeline/build/agents.py", "Same as the writer: one retry after {retry_pause} "
              "s, then the build ends with the error shown on the page's Workbench view."),
    "reviser": ("pipeline/build/agents.py", "Same as the writer: one retry after "
                "{retry_pause} s, then the build ends with the error shown on the page's Workbench "
                "view."),
    "fresh_check": ("pipeline/build/agents.py", "Same as the writer: one retry after "
                    "{retry_pause} s, then the build ends with the error shown on the page's Workbench view."),
}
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


def _wrap(text: str, width: int) -> str:
    """Text wrapped to short lines, joined with DOT's own line break."""
    import textwrap
    return "\\n".join(_q(x) for x in textwrap.wrap(str(text), width) or [""])


# The "OK if" line of each step in plain words, for this picture only: config/settings.yaml
# step_gates.labels stays as it is (a change there changes the golden report). Keyed by the
# config's own label; a label without an entry is shown as it is.
GATE_PLAIN = {"hub page saved intact": "the main iu.de page was saved",
              "every top fact found": "every key fact (top fact) was found",
              "picture list written": "the list of pictures was written",
              "a main keyword": "there is a main keyword"}

NODE_WIDTH = 18          # characters per line in a picture node: keeps both pictures narrow
LOOP_NODE_WIDTH = 15     # the loop picture is wider (more columns): narrower nodes keep its text readable
EDGE_WIDTH = 12          # characters per line of an arrow label in the loop picture


def overview_dot(step=None, models: dict | None = None) -> str:
    """Picture 1: Define, the create steps, Publish: one plain left-to-right chain. A step node
    shows only its name, its gate and the names of its evals (STEP_EVALS), a few short lines;
    the detail is in the list under the picture (how_view.step_eval_rows). Write is the build
    loop (picture 2), marked while it runs. Re-runs are in the caption."""
    from pipeline.create import STEP_LABEL, STEP_ORDER
    rules = {k: GATE_PLAIN.get(v, v) for k, v in
             ((_load_cfg("settings.yaml").get("step_gates") or {}).get("labels") or {}).items()}
    models = models if models is not None else (_load_cfg("models.yaml").get("agents") or {})
    running = _running_set(step)
    out = ["digraph overview {", "  rankdir=LR; nodesep=0.25; ranksep=0.35;",
           '  node [shape=box, style="rounded,filled", fillcolor="#eeeeee", fontname="Helvetica", fontsize=11, margin="0.1,0.05"];',
           '  edge [fontname="Helvetica", fontsize=10];']
    _dot(out, "define", "Define the page\\n(chat)", models, False)
    for s in STEP_ORDER:
        evals = "".join("\\n+ " + _wrap(e[0], NODE_WIDTH - 2).replace("\\n", "\\n  ")
                        for e in STEP_EVALS.get(s, []))
        if s == "write":
            _dot(out, "step:write", "Write and check\\n(picture 2)" + evals, models, bool(running),
                 ', fillcolor="#e8e3ff"')
            continue
        gate = ("\\nOK if: " + _wrap(rules[s], NODE_WIDTH - 6).replace("\\n", "\\n  ")) if s in rules else ""
        _dot(out, f"step:{s}", f"{_q(STEP_LABEL[s])}{gate}{evals}", models, False,
             ', fillcolor="#e3f2fd"')
    _dot(out, "publish", "Mark live\\n(Publish, local only)", models, False)
    chain = ["define", *[f"step:{s}" for s in STEP_ORDER], "publish"]
    for a, b in zip(chain, chain[1:]):
        out.append(f'  "{a}" -> "{b}";')
    out.append("}")
    return "\n".join(out)


# The drawing of the loop (layout and merging only, never a new move). LOOP_EDGES has 16 moves; the
# picture draws fewer arrows: every move is drawn directly, or stands in MERGED for the arrow
# that carries it. tests/test_how_it_works_v2.py fails on a move that is neither, and on an
# arrow that is neither a move nor a merge target.
#   guard -> decide twice (kept / undone): one arrow, both outcomes go to decide.
#   fresh_check -> revise / other_approach / keep_best: pipeline/build/fix_loop.py's loop treats
#   the fresh check's findings as failures and applies decide's own rules (revise, other approach
#   on the same findings, keep_best when rounds are used), so one arrow back to decide stands
#   for the three (fix_loop LOOP_EDGES comments: "findings join the list", "the same findings
#   again", "rounds used, or the same failures again").
MERGED = {("fresh_check", "revise"): ("fresh_check", "decide"),
          ("fresh_check", "other_approach"): ("fresh_check", "decide"),
          ("fresh_check", "keep_best"): ("fresh_check", "decide")}
# short edge labels for the picture (3 to 4 words at most); the reasons are in the step text
LOOP_SHORT = {("checks", "decide"): "first time", ("checks", "guard"): "after a fix",
              ("guard", "decide"): "fix kept or undone", ("decide", "fresh_check"): "all checks pass",
              ("decide", "revise"): "something failed",
              ("decide", "other_approach"): "same problems came back",
              ("decide", "keep_best"): "out of tries ({max_rounds})",
              ("fresh_check", "done"): "reviewer agrees",
              ("fresh_check", "decide"): "reviewer found problems",
              ("other_approach", "revise"): "a different way", ("keep_best", "done"): "best version",
              ("done", "open"): "not released"}
# the bold cycle: checks, guard, decide, reviser, and back to the checks
LOOP_CYCLE = {("checks", "guard"), ("guard", "decide"), ("decide", "revise"), ("revise", "checks")}
# layout only: the row write, checks, guard, decide runs left to right; the reviser and the exits
# share the next column, so the bold cycle reads decide -> reviser -> back to the checks
LOOP_BRANCHES = ("fresh_check", "revise", "other_approach", "keep_best")


def loop_arrows(loop_edges) -> list[tuple[str, str]]:
    """The arrows the picture draws, in order: each move once, merged moves as their target."""
    out = []
    for a, b, _ in loop_edges:
        if a == "start":
            continue
        pair = MERGED.get((a, b), (a, b))
        if pair not in out:
            out.append(pair)
    return out + [("done", "open")]


def loop_dot(step=None, models: dict | None = None, max_rounds: int | None = None) -> str:
    """Picture 2: the build loop's own steps and moves (pipeline/build/fix_loop.py), each agent
    with its model; the step a running build is on is marked. The main cycle is one row, left to
    right (bold arrows, the last one back to the checks); the exits hang below it as short
    branches (dashed): release, another approach, keep the best page."""
    models = models if models is not None else (_load_cfg("models.yaml").get("agents") or {})
    if max_rounds is None:
        max_rounds = int(_load_cfg("settings.yaml").get("max_rounds", 3))
    running = _running_set(step)
    loop_steps, loop_edges = loop_parts()
    from app.how_view import tier_order_text
    tiers = tier_order_text(_load_cfg("build.yaml"))
    out = ["digraph loop {", "  rankdir=LR; nodesep=0.25; ranksep=0.3;",
           '  node [shape=box, style="rounded,filled", fillcolor="#e8e3ff", fontname="Helvetica", fontsize=11, margin="0.1,0.05"];',
           '  edge [fontname="Helvetica", fontsize=10];',
           f'  label="Write-and-check cycle (loop): up to {max_rounds} tries (rounds)\\nIf checks clash, the first one wins: {_q(tiers)}"; labelloc=t; fontname="Helvetica"; fontsize=11;']
    for name, label in loop_steps.items():
        text = _wrap(label, LOOP_NODE_WIDTH)
        mark = "\\n(running now)" if name in running else ""
        out.append(f'  "{name}" [label="{text}{_agent_lines(name, models)}{mark}"'
                   + (', fillcolor="#ffd54f", penwidth=2' if name in running else "") + "];")
    out.append('  "done" [label="Release decision\\n(released or not)", fillcolor="#eeeeee"];')
    out.append('  "open" [label="Something still failing:\\nask the user (stop card)", fillcolor="#ffffff", style="rounded,dashed"];')
    out.append("  { rank=same; " + " ".join(f'"{n}";' for n in LOOP_BRANCHES) + " }")
    out.append('  { rank=same; "done"; "open"; }')          # "not released" drops below, one column less
    out.append('  { rank=same; "checks"; "guard"; }')       # the safety check sits under the checks
    for a, b in loop_arrows(loop_edges):
        attrs = ([f'label="{_wrap(LOOP_SHORT[(a, b)].format(max_rounds=max_rounds), EDGE_WIDTH)}"']
                 if (a, b) in LOOP_SHORT else [])
        if (a, b) in LOOP_CYCLE:
            attrs.append("penwidth=2.2")
        elif b in ("done", "keep_best", "open") or a == "fresh_check":
            attrs.append("style=dashed")
        if (a, b) == ("revise", "checks"):
            attrs.append("constraint=false")
        out.append(f'  "{a}" -> "{b}"' + (f" [{', '.join(attrs)}]" if attrs else "") + ";")
    out.append("}")
    return "\n".join(out)


# ---------- Personalisation (How it works, section 4): generated from config/personalisation.yaml
# and config/page_types.yaml, never from a hard-coded list (the user 2026-12-06) ----------

def _pers_cfg(spec: dict | None, page_types: dict | None) -> tuple[dict, dict]:
    return (spec if spec is not None else _load_cfg("personalisation.yaml"),
            page_types if page_types is not None else _load_cfg("page_types.yaml"))


def _words(key: str) -> str:
    return str(key).replace("_", " ")


def _button(page_types: dict, key: str) -> str:
    """A secondary button's visible label (page_types next_steps); none = no second button."""
    if key in (None, "none"):
        return "no second button"
    return str(((page_types.get("next_steps") or {}).get(key) or {}).get("label") or _words(key))


def journey_rows(spec: dict | None = None, page_types: dict | None = None) -> list[dict]:
    """The journey strip, one row per stage in the spec's order: what moves a visitor into the
    stage (starting entries and in-visit moves, from stage_rules) and what changes on the page
    (the secondary button). The primary button never changes."""
    spec, page_types = _pers_cfg(spec, page_types)
    rules = (spec.get("signals") or {}).get("stage_rules") or {}
    rows = []
    for stage, rule in (spec.get("stages") or {}).items():
        rows.append({
            "stage": stage,
            "starts": [_words(k) for k, v in (rules.get("start") or {}).items() if v == stage],
            "moves": [_words(k) for k, v in (rules.get("moves_up") or {}).items() if v == stage],
            "secondary": _button(page_types, (rule or {}).get("secondary", "none")),
        })
    return rows


def _dv(value) -> str:
    """A config value inside a DOT label: quotes escaped, backslashes dropped (DOT's own line
    break is written by the picture code, never by a config value)."""
    return _q(str(value).replace("\\", ""))


def personalisation_dot(spec: dict | None = None, page_types: dict | None = None) -> str:
    """Picture: signals -> interest + stage -> the checked view. Every node comes from the spec:
    the referrer categories, the ad-keyword rows, the entry and in-visit stage rules, each
    interest (with the section it moves up) and each stage (with its secondary button). The gate
    sits on the interest side: an interest version is served only when it is listed live."""
    spec, page_types = _pers_cfg(spec, page_types)
    sig = spec.get("signals") or {}
    rules = sig.get("stage_rules") or {}
    cats = sig.get("referrer_categories") or {}
    interests = spec.get("interests") or {}
    stages = spec.get("stages") or {}
    box = '  node [shape=box, style="rounded,filled", fillcolor="#eeeeee", fontname="Helvetica", fontsize=11, margin="0.1,0.05"];'
    out = ["digraph personalisation {", "  rankdir=LR; nodesep=0.2; ranksep=0.5;", box,
           '  edge [fontname="Helvetica", fontsize=10];']
    out.append('  "link" [label="Link: ?intent, ?stage, ?ch", fillcolor="#e3f2fd"];')
    out.append('  "profile" [label="Saved profile\\n(only after Ja)", fillcolor="#e3f2fd"];')
    for cat in cats:
        text = ("No referrer\\n(or a site in no list)" if cat == "none"
                else f"Referrer: {_dv(_words(cat))}\\n(host only)")
        out.append(f'  "ref:{_q(cat)}" [label="{text}", fillcolor="#e3f2fd"];')
    for i, row in enumerate(spec.get("ad_keyword_interest") or []):
        what = f'Ad keyword: {_words(row.get("topic"))}' + (f' + "{row["contains"]}"' if row.get("contains") else "")
        out.append(f'  "ad:{i}" [label="{_dv(what)}", fillcolor="#e3f2fd"];')
        if row.get("interest") in interests:
            out.append(f'  "ad:{i}" -> "interest:{_q(row["interest"])}";')
    for key in (rules.get("start") or {}):
        if key not in cats:
            out.append(f'  "entry:{_q(key)}" [label="Entry: {_dv(_words(key))}", fillcolor="#e3f2fd"];')
    for key in (rules.get("moves_up") or {}):
        out.append(f'  "move:{_q(key)}" [label="In visit: {_dv(_words(key))}", fillcolor="#fff3e0"];')
    out.append('  "gate" [label="Interest gate:\\ndefault page until the\\ninterest is listed live", fillcolor="#fff9c4"];')
    for name, rule in interests.items():
        up = (rule or {}).get("move_up")
        out.append(f'  "interest:{_q(name)}" [label="Interest: {_dv(_words(name))}'
                   + (f'\\nmoves up: {_dv(_words(up))}' if up else "") + '", fillcolor="#e8e3ff"];')
        out.append(f'  "link" -> "interest:{_q(name)}" [style=dashed, label="?intent"];')
        out.append(f'  "profile" -> "interest:{_q(name)}" [style=dashed];')
        out.append(f'  "interest:{_q(name)}" -> "gate";')
    for name, rule in stages.items():
        out.append(f'  "stage:{_q(name)}" [label="Stage: {_dv(name)}\\n2nd button: '
                   f'{_dv(_button(page_types, (rule or {}).get("secondary", "none")))}", fillcolor="#e8e3ff"];')
        out.append(f'  "link" -> "stage:{_q(name)}" [style=dashed, label="?stage, ?ch"];')
        out.append(f'  "profile" -> "stage:{_q(name)}" [style=dashed];')
        out.append(f'  "stage:{_q(name)}" -> "view";')
    for key, stage in (rules.get("start") or {}).items():
        src = f"ref:{key}" if key in cats else f"entry:{key}"
        if stage in stages:
            out.append(f'  "{_q(src)}" -> "stage:{_q(stage)}";')
    for key, stage in (rules.get("moves_up") or {}).items():
        if stage in stages:
            out.append(f'  "move:{_q(key)}" -> "stage:{_q(stage)}" [style=dashed];')
    out.append('  "gate" -> "view";')
    out.append('  "view" [label="One checked view\\n(each interest x stage)", fillcolor="#c8e6c9"];')
    out.append("}")
    return "\n".join(out)


# The data levels of spec section 6.2 (docs/superpowers/specs/2026-12-06-personalisation-design.md).
# The levels are a design decision, not config; the picture is code so it is never stored as a file.
# What each level holds is read from the code: templates/personalise.js (level 1),
# pipeline/serve/leads.py (level 2). Level 3 is not built: leads.py stores only the brochure form.
DATA_LEVELS = [("Level 0: anonymous", "link, referrer category, in-visit behaviour:\\nthis visit only, no device storage", True),
               ("Level 1: consented", "visitor ID, visits, interest, stage,\\nfinder answers, model: browser storage,\\nonly after Ja, 30 days", True),
               ("Level 2: brochure lead", "first and last name, email, phone,\\ninterest, finder answers: kept in\\na local mock file", True),
               ("Level 3: application", "planned: iu.de's own Studienplatz\\nfields (not built)", False)]


def data_levels_dot() -> str:
    """Picture: what is stored at each data level, a plain chain from least to most personal.
    A level that is not built is drawn dashed and says so."""
    out = ["digraph data_levels {", "  rankdir=LR; nodesep=0.25; ranksep=0.4;",
           '  node [shape=box, style="rounded,filled", fillcolor="#eeeeee", fontname="Helvetica", fontsize=11, margin="0.1,0.05"];']
    for i, (name, what, built) in enumerate(DATA_LEVELS):
        extra = "" if built else ', style="rounded,dashed", fillcolor="#ffffff"'
        out.append(f'  "l{i}" [label="{_q(name)}\\n{what}"{extra}];')
    out += [f'  "l{i}" -> "l{i + 1}";' for i in range(len(DATA_LEVELS) - 1)]
    out.append("}")
    return "\n".join(out)


PLAN_D = "docs/superpowers/plans/2026-12-06-personalisation.md, Part D"


def personalisation_text(spec: dict | None = None, page_types: dict | None = None) -> list[str]:
    """The five parts of spec 6.10 as short markdown paragraphs, read from the spec and limited to
    what is built (invent nothing): what it is and what never changes, where it comes from, how
    the views are made, what is stored, what exists for learning and what is planned."""
    from app.how_view import _md
    spec, page_types = _pers_cfg(spec, page_types)
    interests = list((spec.get("interests") or {}))
    stages = list((spec.get("stages") or {}))
    ups = sorted({_words(r["move_up"]) for r in (spec.get("interests") or {}).values() if (r or {}).get("move_up")})
    slots = list(spec.get("test_slots") or {})
    primary = _button(page_types, "secure_place")
    n_levels = len(DATA_LEVELS)
    built = sum(1 for *_, ok in DATA_LEVELS if ok)
    return [
        f"**What it is.** One page per programme with a few swappable parts, not separate pages. "
        f"A view changes only: the hook line (by interest: {_md(', '.join(_words(i) for i in interests))}), "
        f"the section placed right after the hero ({_md(', '.join(ups))}), the order of the study-model "
        f"cards, the tool slot, and the second button (by stage: {_md(', '.join(stages))}). "
        f"**Never changes:** the main button stays \"{_md(primary)}\" (except in the CTA-swap test "
        f"arm), no section or fact is removed or altered, and no pressure tactics are used. "
        f"The visitor never picks an interest.",
        "**Where it comes from.** Precedence for the interest: saved profile (applied by the page script as a redirect, only after Ja), then "
        "the link (`?intent`), then an ad keyword looked up in the programme's keyword map "
        "(keyword, then topic, then interest), then the default. The stage is the highest of: "
        "the link (`?stage`), the entry (`?ch` or the referrer category: the host only, never the "
        "full address), the saved profile, and a known lead; it only moves up. Entry rules, "
        "in-visit moves and the ad table come from config/personalisation.yaml. No signal "
        "means the default page, and that is what Google sees: every URL with "
        "a link signal carries a canonical link to the plain page.",
        "**How a view is made.** The spec lists each interest with the facts it needs; an "
        "interest whose facts are missing is skipped and recorded. The writer writes one hook "
        "per interest from those facts, code applies the order rules, and the checks run on each "
        "reachable view (interest × stage), never on all alternatives at once. The server "
        "serves a personalised interest only when it is listed live; otherwise the default page. "
        "Nothing in the Workbench lists versions as live today; its preview shows every version. "
        f"The user approving a winner is planned ({PLAN_D}).",
        f"**What is stored.** {built} of {n_levels} data levels are built, from least to most "
        "personal (picture below). Nothing is written to the browser before the visitor says "
        "Ja; Nein gives exactly the same page. Everything is local: no CRM, no consent "
        "platform, no real traffic yet.",
        "**How the system learns.** Test slots are defined in the spec: "
        + _md(", ".join(_words(k) for k in slots))
        + ". Running the tests, the tracker, simulated visitors and the user approving winners "
        f"are planned ({PLAN_D}).",
    ]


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

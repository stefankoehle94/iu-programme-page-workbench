"""Workbench page view, folded "How the agents work" (Control 2026-12-03): the whole page pipeline
drawn from code and config, the step a running build is on marked from progress.json."""
from app import loop_view


def test_running_step_comes_from_progress_json():
    assert loop_view.running_step({"round": 2, "agent": "reviser", "step": "checks"}) == "checks"
    assert loop_view.running_step({"done": True, "status": "exception", "step": "decide"}) is None
    assert loop_view.running_step({"round": 1, "agent": "writer"}) == "write"     # older file
    assert loop_view.running_step({"round": 3, "agent": "reviser"}) == "revise"
    assert loop_view.running_step(None) is None
    assert loop_view.running_step({"round": 1, "step": "nonsense"}) is None
    # a rebuild from an existing page: round 1 is the reviser
    assert loop_view.running_step({"round": 1, "agent": "reviser", "step": "write"}) == "revise"


# ---------- the whole pipeline (the user 2026-12-03: "Show the whole pipeline") ----------

import re  # noqa: E402

import yaml  # noqa: E402

from pathlib import Path  # noqa: E402
from pipeline import create  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BUILD = yaml.safe_load((ROOT / "config/build.yaml").read_text(encoding="utf-8"))


def _edges(dot):
    return set(re.findall(r'"([^"]+)" -> "([^"]+)"', dot))


def test_pipeline_runs_the_create_steps_in_their_order():
    dot = loop_view.pipeline_dot(None)
    for label in create.STEP_LABEL.values():
        assert label in dot
    e = _edges(dot)
    order = list(create.STEP_ORDER)
    for a, b in zip(order, order[1:]):
        assert (f"step:{a}", f"step:{b}") in e or (a == "write"), (a, b)
    assert ("questions", "step:research") in e        # FAQ questions refresh before the steps
    assert ("step:write", "write") in e               # Write = the build loop
    for a, b, _ in loop_view.loop_parts()[1]:        # every move of the loop is drawn
        if a != "start" and (a, b) != ("keep_best", "done"):
            assert (a, b) in e, (a, b)


def test_every_check_shows_inside_its_group_in_the_checks_step():
    dot = loop_view.pipeline_dot(None)
    for g in BUILD["check_groups"]:
        assert g["label"] in dot
        for name in g["checks"]:
            assert BUILD["checks"][name]["label"] in dot, name
    assert ("checks", "group:facts_trust") in _edges(dot)


def test_open_checks_route_back_as_configured_and_missing_facts_are_researched():
    dot = loop_view.pipeline_dot(None)
    e = _edges(dot)
    assert ("keep_best", "step:seo") in e              # routing keywords -> keywords_step
    assert ("keep_best", "facts_research") in e        # routing facts -> facts_research
    assert ("facts_research", "write") in e            # then Write again
    assert ("done", "publish") in e and "Publish (local)" in dot
    assert ("publish", "refresh") in e and ("refresh", "step:research") in e


def test_cut_parts_are_shown_as_not_built():
    dot = loop_view.pipeline_dot(None)
    for node in ("ab_test", "personalisation"):
        line = next(x for x in dot.splitlines() if x.strip().startswith(f'"{node}" ['))
        assert "not built" in line and "style=\"dashed" in line, line


def test_pipeline_marks_the_running_loop_step_once():
    dot = loop_view.pipeline_dot("decide")
    assert dot.count("(running now)") == 1
    assert "(running now)" not in loop_view.pipeline_dot(None)

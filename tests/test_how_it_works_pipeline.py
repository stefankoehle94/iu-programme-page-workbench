"""Sidebar "How it works" (the user 2026-12-04: "Yes, replace it", then "Yes, build it" for the
pictures; v2 2026-12-06): 1 the whole pipeline in one row with a gate and evals per step, 2 the
build loop, then the list of checks. The page view keeps one line that links here."""
import json
import os
import re
from pathlib import Path


from app import loop_view, theme, workflow
from tests.test_sixth_programme import MAIN, SLUG, NAME, _run, _text, root  # noqa: F401
from pipeline.util import read_yaml

RUNNING = {"round": 2, "agent": "reviser", "step": "checks"}


def _line(dot, node):
    return next(x for x in dot.splitlines() if x.strip().startswith(f'"{node}" ['))


def _charts(at):
    """The screen's own pictures, without the case slide's picture."""
    from app import how_view
    slides = {make() for make in how_view.GRAPHICS.values()}
    return [c.proto.spec for c in at.get("graphviz_chart") if c.proto.spec not in slides]


def _running(root, prog=RUNNING):  # noqa: F811
    folder = root / "data/pages" / SLUG
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "progress.json").write_text(json.dumps(prog))
    # a running build has a live process (audit 2026-12-05: progress.json alone is not enough)
    (folder / "build.lock").write_text(str(os.getpid()))


def test_how_it_works_draws_the_pipeline_not_the_old_boxes(root):  # noqa: F811
    at = _run(screen="how")
    charts = _charts(at)
    # pipeline, loop, then the two personalisation pictures (section 4)
    assert len(charts) == 4 and "step:research" in charts[0] and '"revise"' in charts[1]
    assert "(running now)" not in "".join(charts)
    assert not [h for h in at.html if "wb-routes" in h.proto.body]
    t = _text(at)
    assert "Publish is local: no content system (CMS) is connected, nothing goes to iu.de." in t
    assert "Exceptions go to the user" in t and "No build is running." in t
    from pipeline.create import _max_rounds
    assert f"({_max_rounds()} tries, or the same problems again after a different approach)" in t
    assert not [h for h in at.html if "wb-box" in h.proto.body or "wb-flow" in h.proto.body]


def test_plant_a_running_build_is_marked_on_the_how_screen(root):  # noqa: F811
    _running(root)
    at = _run(screen="how")
    overview, loop = _charts(at)[:2]
    assert loop.count("(running now)") == 1 and "(running now)" in _line(loop, "checks")
    assert overview.count("(running now)") == 1 and "(running now)" in _line(overview, "step:write")
    assert f"Running now: {NAME} at {loop_view.loop_parts()[0]['checks']}" in _text(at)


def test_plant_a_finished_build_is_not_marked(root):  # noqa: F811
    _running(root, {"done": True, "status": "released", "step": "decide"})
    at = _run(screen="how")
    assert "(running now)" not in "".join(_charts(at))
    assert "No build is running." in _text(at)


def test_page_view_has_one_line_and_no_diagram(root):  # noqa: F811
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert _charts(at) == []
    lines = [m.proto.body for m in at.markdown if "?screen=how" in m.proto.body]
    assert len(lines) == 1 and "No build is running." in lines[0], lines


def test_plant_page_view_names_the_running_step(root):  # noqa: F811
    _running(root)
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert _charts(at) == []
    lines = [m.proto.body for m in at.markdown if "?screen=how" in m.proto.body]
    assert len(lines) == 1, lines
    assert f"Running now: {loop_view.loop_parts()[0]['checks']}" in lines[0]


def test_loop_can_mark_several_running_steps():
    dot = loop_view.loop_dot({"checks", "revise"})
    assert dot.count("(running now)") == 2
    assert loop_view.loop_dot("decide").count("(running now)") == 1


def test_old_four_box_view_is_gone():
    for name in ("how_it_works_html", "FLOW", "EXCEPTION_LANE", "HAND_SAVED"):
        assert not hasattr(workflow, name), name
    assert ".wb-flow" not in theme.RULES and ".wb-exc-lane" not in theme.RULES


def test_both_diagrams_fill_the_column():
    """Both graphs scale to the column width (a wide svg is not cut off)."""
    rule = theme.RULES.split(".st-key-wb-pipeline [data-testid", 1)[1][:260]
    assert ".st-key-wb-loop" in rule and "width:100%" in rule and "max-width:100%" in rule


def test_every_workflow_step_is_in_the_diagram():
    """The old boxes named every step of config/workflow.yaml; the diagram must too."""
    dot = loop_view.overview_dot(None)
    for s in workflow.load_steps():
        node = s["key"] if s["key"] == "define" else f"step:{s['key']}"
        assert f'"{node}" [' in dot, s["key"]



# ---------- models under each agent's box (the user 2026-12-04: "Yes, show models") ----------

REPO = Path(__file__).resolve().parents[1]
MODELS = read_yaml(REPO / "config/models.yaml")["agents"]
# the box each agent runs in, written out once so a wrong mapping fails
EXPECTED_NODE = {"request_agent": "define", "extractor": "step:facts", "writer": "write",
                 "judge": "checks", "reviser": "revise", "fresh_check": "fresh_check"}
CALL = re.compile(r'\["agents"\]\["([a-z_]+)"\]|\bmodels(?:\[|\.get\()\s*"([a-z_]+)"'
                  r'|\.get\("agents"(?:, \{\})?\)\.get\("([a-z_]+)"\)')


def _both(models=None):
    """Picture 1 and picture 2 together: every agent box is in one of them."""
    return loop_view.overview_dot(None, models=models) + "\n" + loop_view.loop_dot(None, models=models)


def test_short_model_name_comes_from_the_id():
    assert loop_view.model_name("claude-sonnet-5-5") == "Sonnet 5.5"
    assert loop_view.model_name("claude-opus-5-5") == "Opus 5.5"
    assert loop_view.model_name("fake-writer") == "fake-writer"        # unknown shape: as is


def test_plant_changing_a_model_changes_the_label():
    dot = _both({**MODELS, "writer": "claude-haiku-9-1"})
    assert "writer: Haiku 9.1" in _line(dot, "write")
    assert "writer: Haiku 9.1" not in _both(MODELS)


def test_plant_a_quote_in_a_model_id_keeps_the_dot_valid():
    dot = _both({**MODELS, "judge": 'x"y'})
    assert 'judge: x\\"y' in _line(dot, "checks")


def test_every_agent_the_pipeline_calls_is_drawn_with_its_model():
    src = "\n".join(f.read_text(encoding="utf-8")
                    for d in ("pipeline", "app") for f in (REPO / d).rglob("*.py"))
    used = {next(g for g in m if g) for m in CALL.findall(src)} & set(MODELS)
    assert {"extractor", "writer", "reviser", "judge", "request_agent", "fresh_check"} <= used
    assert loop_view.AGENT_NODE == EXPECTED_NODE
    dot = _both(MODELS)
    for a in used:
        assert a in EXPECTED_NODE, f"{a} calls a model but has no box in the diagram"
        want = loop_view.model_name(MODELS[loop_view.EFFECTIVE.get(a, a)])
        assert f"{a}: {want}" in _line(dot, EXPECTED_NODE[a]), a


def test_fresh_check_fallback_note_goes_when_build_passes_its_model():
    """command.py hands the loop only writer/judge/reviser, so the fresh check runs on the
    judge's model. When Build passes fresh_check, delete loop_view.EFFECTIVE["fresh_check"]."""
    src = (REPO / "pipeline/build/command.py").read_text(encoding="utf-8")
    passed = re.search(r"models = \{k: agents\[k\] for k in \(([^)]*)\)\}", src)
    assert passed, "command.py changed how it picks models: re-check loop_view.EFFECTIVE"
    assert ("fresh_check" in passed.group(1)) is ("fresh_check" not in loop_view.EFFECTIVE)


def test_code_only_steps_show_no_model():
    dot = _both(MODELS)
    for node in ("step:research", "step:images", "step:seo", "decide", "keep_best", "publish"):
        assert ": Sonnet" not in _line(dot, node) and ": Opus" not in _line(dot, node), node

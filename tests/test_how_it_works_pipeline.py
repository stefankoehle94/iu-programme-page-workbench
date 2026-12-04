"""Sidebar "How it works" shows the whole page pipeline (the user 2026-12-04: "Yes, replace it").
The old 4-box picture is gone; the page view keeps one line that links here."""
import json

from app import loop_view, theme, workflow
from tests.test_sixth_programme import MAIN, SLUG, NAME, _run, _text, root  # noqa: F401

RUNNING = {"round": 2, "agent": "reviser", "step": "checks"}


def _charts(at):
    return [c.proto.spec for c in at.get("graphviz_chart")]


def _running(root, prog=RUNNING):  # noqa: F811
    folder = root / "data/pages" / SLUG
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "progress.json").write_text(json.dumps(prog))


def test_how_it_works_draws_the_pipeline_not_the_old_boxes(root):  # noqa: F811
    at = _run(screen="how")
    charts = _charts(at)
    assert len(charts) == 1 and "Build loop (Write)" in charts[0]
    assert "(running now)" not in charts[0]
    t = _text(at)
    assert "Publish is local: no CMS is connected, nothing goes to iu.de." in t
    assert "Exceptions go to the user" in t and "No build is running." in t
    from pipeline.create import _max_rounds
    assert f"({_max_rounds()} rounds, or 2 rounds without progress)" in t
    assert not [h for h in at.html if "wb-box" in h.proto.body or "wb-flow" in h.proto.body]


def test_plant_a_running_build_is_marked_on_the_how_screen(root):  # noqa: F811
    _running(root)
    at = _run(screen="how")
    spec = _charts(at)[0]
    assert spec.count("(running now)") == 1
    line = next(x for x in spec.splitlines() if x.strip().startswith('"checks" ['))
    assert "(running now)" in line
    assert f"Running now: {NAME} at {loop_view.loop_parts()[0]['checks']}" in _text(at)


def test_plant_a_finished_build_is_not_marked(root):  # noqa: F811
    _running(root, {"done": True, "status": "released", "step": "decide"})
    at = _run(screen="how")
    assert "(running now)" not in _charts(at)[0]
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


def test_pipeline_can_mark_several_running_steps():
    dot = loop_view.pipeline_dot({"checks", "revise"})
    assert dot.count("(running now)") == 2
    assert loop_view.pipeline_dot("decide").count("(running now)") == 1


def test_old_four_box_view_is_gone():
    for name in ("how_it_works_html", "FLOW", "EXCEPTION_LANE", "HAND_SAVED"):
        assert not hasattr(workflow, name), name
    assert ".wb-flow" not in theme.RULES and ".wb-exc-lane" not in theme.RULES


def test_diagram_keeps_its_size_and_scrolls():
    """Readable without zooming: the chart keeps its own size in a scrolling box."""
    rule = theme.RULES.split(".st-key-wb-pipeline", 1)[1][:300]
    assert "overflow" in rule and "min-width" in rule


def test_every_workflow_step_is_in_the_diagram():
    """The old boxes named every step of config/workflow.yaml; the diagram must too."""
    dot = loop_view.pipeline_dot(None)
    for s in workflow.load_steps():
        node = s["key"] if s["key"] == "define" else f"step:{s['key']}"
        assert f'"{node}" [' in dot, s["key"]


"""How it works: the "You do 3 things / Agents do the rest" block and the page order (the user
2026-12-06). Behaviour only: every pointer must exist in code, every agent needs a job and a
model, and the screen order is the plan's order."""
import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import how_view, loop_view
from pipeline import create
from tests.test_sixth_programme import root  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "app" / "main.py"
MODELS = {"extractor": "claude-sonnet-5-5", "writer": "claude-sonnet-5-5",
          "reviser": "claude-sonnet-5-5", "judge": "claude-opus-5-5",
          "fresh_check": "claude-opus-5-5", "request_agent": "claude-sonnet-5-5"}


def _walk(node, out):
    for child in getattr(node, "children", {}).values():
        if hasattr(child, "children") and not hasattr(child, "value"):
            _walk(child, out)
        else:
            out.append((child.type, str(getattr(child, "value", ""))))
    return out


def _screen():
    at = AppTest.from_file(str(MAIN), default_timeout=60)
    at.query_params["screen"] = "how"
    at.run()
    assert not at.exception, at.exception
    return at, _walk(at.main, [])


def _first(items, needle):
    """Index of the heading with exactly this text, else of the first element that has it."""
    exact = [i for i, (_, v) in enumerate(items) if v.strip() == needle]
    return exact[0] if exact else next(i for i, (_, v) in enumerate(items) if needle in v)


# ---- the 3 things point at real code ----

def test_there_are_three_things_and_each_points_at_real_code():
    assert len(how_view.THREE_THINGS) == 3
    assert how_view.missing_targets(how_view.THREE_THINGS) == []


def test_each_pointed_to_thing_is_used_by_the_screen_code():
    src = MAIN.read_text("utf-8")
    for t in how_view.THREE_THINGS:
        assert t["points_to"][1] in src, t["points_to"]


def test_plant_a_removed_feature_fails_the_pointer_check():
    planted = [*how_view.THREE_THINGS,
               {"title": "x", "text": "y", "points_to": ("app.request_agent", "NoSuchThing")},
               {"title": "x", "text": "y", "points_to": ("app.no_such_module", "Chat")}]
    assert len(how_view.missing_targets(planted)) == 2


# ---- the agents ----

def test_every_agent_in_the_picture_has_a_job_and_nothing_extra():
    assert set(loop_view.AGENT_JOB) == set(loop_view.AGENT_NODE)
    assert all(j.strip() for j in loop_view.AGENT_JOB.values())


def test_agent_rows_take_the_model_from_config():
    rows = {a: (job, m) for a, job, m in how_view.agent_rows(MODELS)}
    assert set(rows) == set(loop_view.AGENT_NODE)
    assert rows["judge"][1] == loop_view.model_name("claude-opus-5-5")
    planted = {a: (job, m) for a, job, m in how_view.agent_rows({**MODELS, "writer": "claude-haiku-9-1"})}
    assert planted["writer"][1] == "Haiku 9.1"


def test_agent_without_a_model_is_said_so_not_hidden():
    rows = {a: m for a, _, m in how_view.agent_rows({})}
    assert set(rows) == set(loop_view.AGENT_NODE) and set(rows.values()) == {how_view.NR}


def test_plant_an_agent_without_a_job_is_caught(monkeypatch):
    monkeypatch.setitem(loop_view.AGENT_NODE, "new_agent", "write")
    assert {a for a, j, _ in how_view.agent_rows(MODELS) if j == how_view.NR} == {"new_agent"}


# ---- picture 1 follows the code ----

def test_plant_a_new_step_in_the_order_adds_a_node(monkeypatch):
    monkeypatch.setattr(create, "STEP_ORDER", [*create.STEP_ORDER[:1], "zzz", *create.STEP_ORDER[1:]])
    monkeypatch.setitem(create.STEP_LABEL, "zzz", "Zed step")
    assert "Zed step" in loop_view.overview_dot(None)


def test_plant_a_gate_label_shows_in_its_node(monkeypatch):
    real = loop_view._load_cfg

    def planted(name):
        cfg = real(name)
        if name == "settings.yaml":
            cfg = {**cfg, "step_gates": {**cfg["step_gates"],
                                         "labels": {**cfg["step_gates"]["labels"], "facts": "PLANTEDGATE"}}}
        return cfg
    monkeypatch.setattr(loop_view, "_load_cfg", planted)
    assert "PLANTEDGATE" in loop_view.overview_dot(None)


# ---- the screen ----

def test_last_runs_table_is_gone():
    assert not hasattr(loop_view, "gate_results_html")


def test_screen_order_and_content(root):  # noqa: F811
    at, items = _screen()
    text = "\n".join(v for _, v in items)
    assert "Last run's checks" not in text
    for t in how_view.THREE_THINGS:
        assert t["title"] in text
    for agent, job, model in how_view.agent_rows(
            loop_view._load_cfg("models.yaml").get("agents") or {}):
        assert all(how_view._md(x) in text for x in (agent, job, model))
    case = _first(items, how_view.case_answer()[0])
    you = _first(items, how_view.YOU_TITLE)
    agents = _first(items, how_view.AGENTS_TITLE)
    p1 = _first(items, "The whole pipeline")
    loop = _first(items, "The build loop, step by step")
    p3 = _first(items, "A check still open after the loop goes to")
    trust = _first(items, "Why you can trust it")
    assert case < you <= agents < p1 < loop < p3 < trust

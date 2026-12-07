"""How it works: the "Input needed / Agents running" block and the page order (the user
2026-12-06, v2). Behaviour only: every pointer must exist in code, every agent needs a job, a why,
evals, a failure line and a model, and the screen order is the plan's order."""
import importlib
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

def test_each_input_points_at_real_code():
    assert how_view.INPUT_NEEDED
    for t in how_view.INPUT_NEEDED:
        mod, name = t["points_to"]
        assert hasattr(importlib.import_module(mod), name), t["points_to"]


# ---- the agents ----

def test_every_agent_in_the_picture_has_a_job_and_nothing_extra():
    assert set(loop_view.AGENT_JOB) == set(loop_view.AGENT_NODE)
    assert all(j.strip() for j in loop_view.AGENT_JOB.values())


def _rows(models):
    return {r["agent"]: r for r in how_view.agent_rows(models)}


def test_agent_rows_take_the_model_from_config():
    rows = _rows(MODELS)
    assert set(rows) == set(loop_view.AGENT_NODE)
    assert rows["judge"]["model"] == loop_view.model_name("claude-opus-5-5")
    assert _rows({**MODELS, "writer": "claude-haiku-9-1"})["writer"]["model"] == "Haiku 9.1"


def test_agent_rows_use_the_effective_model_like_the_picture(monkeypatch):
    monkeypatch.setitem(loop_view.EFFECTIVE, "fresh_check", "judge")
    rows = _rows({**MODELS, "fresh_check": "claude-haiku-9-1", "judge": "claude-opus-5-5"})
    assert rows["fresh_check"]["model"] == loop_view.model_name("claude-opus-5-5")


def test_agent_without_a_model_is_said_so_not_hidden():
    rows = _rows({})
    assert set(rows) == set(loop_view.AGENT_NODE) and {r["model"] for r in rows.values()} == {how_view.NR}


def test_plant_an_agent_without_a_job_is_caught(monkeypatch):
    monkeypatch.setitem(loop_view.AGENT_NODE, "new_agent", "write")
    row = _rows(MODELS)["new_agent"]
    assert row["job"] == how_view.NR and row["why"] == how_view.NR
    assert row["evals"] == [] and row["failure"] == how_view.NR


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
    for t in how_view.INPUT_NEEDED:
        assert t["title"] in text
    expected = how_view.agent_table(how_view.agent_rows(loop_view._load_cfg("models.yaml").get("agents") or {}))
    (table,) = at.table
    assert list(table.value.columns) == list(how_view.AGENT_COLUMNS)
    assert table.value.to_dict("records") == expected
    case = _first(items, how_view.case_slides()[0][0])
    you = _first(items, how_view.INPUT_TITLE)
    agents = _first(items, how_view.AGENTS_TITLE)
    p1 = _first(items, "From request to live page")
    loop = _first(items, "The write-and-check cycle (loop), step by step")
    p2 = _first(items, "How a page is written and checked")
    checks = _first(items, "The checks")
    trust = _first(items, "Why you can trust it")
    pers = _first(items, "4 · Personalisation")
    assert case < you < agents < p1 < p2 < loop < checks < pers < trust   # section 2: picture, then the steps
    from app import how_view as hv
    slides = {make() for make in hv.GRAPHICS.values()}
    own = [c for c in at.get("graphviz_chart") if c.proto.spec not in slides]
    assert len(own) == 4   # pipeline, loop, personalisation, data levels (the slide picture aside)
    assert not [h for h in at.html if "wb-routes" in h.proto.body]

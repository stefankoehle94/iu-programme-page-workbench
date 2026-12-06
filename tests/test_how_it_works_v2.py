"""How it works v2 (the user 2026-12-06): the removable case block, the agent table, the evals
per create step, the left-to-right pictures, the checks list and the trust list. Behaviour and
drift only, never pinned wording: every named module must exist, every agent and step must be
covered, every number comes from config, and the case doc labels every claim."""
import re
from pathlib import Path

import pytest
import yaml

from app import how_view, loop_view
from pipeline import create, extract
from pipeline.build import agents as build_agents
from pipeline.build import fix_loop
from pipeline.util import load_yaml
from tests.test_sixth_programme import root  # noqa: F401
from tests.test_how_view import _run, _text, _doc_sections

ROOT = Path(__file__).resolve().parents[1]
BUILD = load_yaml(ROOT / "config" / "build.yaml")
MODELS = load_yaml(ROOT / "config" / "models.yaml")
SETTINGS = load_yaml(ROOT / "config" / "settings.yaml")
LABELS = ("[built]", "[being built]", "[planned]", "[given]")
PATH = re.compile(r"\b((?:docs|config|pipeline|app|tests|transcripts)/[\w./-]*\w|LEARNINGS\.md)")


def _exists(path: str) -> bool:
    return (ROOT / path).exists()


# ---- the agent table is complete and sourced ----

def test_every_agent_has_job_why_evals_and_a_failure_line():
    keys = set(loop_view.AGENT_NODE)
    for table in (loop_view.AGENT_JOB, loop_view.AGENT_WHY, loop_view.AGENT_EVALS, loop_view.AGENT_FAILS):
        assert set(table) == keys
    for row in how_view.agent_rows(MODELS["agents"]):
        assert row["job"] != how_view.NR and row["why"] != how_view.NR, row["agent"]
        assert row["evals"] and row["failure"] != how_view.NR and row["failure_in"], row["agent"]


def test_every_module_an_agent_row_names_exists():
    for row in how_view.agent_rows(MODELS["agents"]):
        for _what, path in row["evals"]:
            assert _exists(path), (row["agent"], path)
        assert _exists(row["failure_in"]), (row["agent"], row["failure_in"])


def test_plant_a_renamed_eval_module_is_caught(monkeypatch):
    monkeypatch.setitem(loop_view.AGENT_EVALS, "judge", [("x", "pipeline/build/gone.py")])
    paths = [p for r in how_view.agent_rows(MODELS["agents"]) for _, p in r["evals"]]
    assert not all(_exists(p) for p in paths)


def test_the_agent_without_its_own_eval_says_so():
    fresh = {r["agent"]: r for r in how_view.agent_rows(MODELS["agents"])}["fresh_check"]
    assert "no eval of its own" in fresh["evals"][0][0]


def test_failure_lines_read_the_real_pauses(monkeypatch):
    monkeypatch.setattr(build_agents, "RETRY_PAUSE_S", 77)
    monkeypatch.setattr(extract, "PAUSE_S", 55)
    rows = {r["agent"]: r["failure"] for r in how_view.agent_rows(MODELS["agents"])}
    assert "77 s" in rows["writer"] and "55 s" in rows["extractor"]


def test_extractor_waits_the_published_pause(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "PAUSE_S", 5)
    assert extract.Extractor(lambda **k: None, "m", tmp_path).pause_s == 5


def test_agents_retry_once_then_raise_like_the_table_says(monkeypatch):
    """The table says one retry, then the build ends: the code does exactly that."""
    monkeypatch.setattr(build_agents.time, "sleep", lambda s: None)
    calls = []

    def runner(**kw):
        calls.append(1)
        return None
    with pytest.raises(build_agents.AnswerError):
        build_agents.write(runner, "m", {})
    assert len(calls) == 2


# ---- evals per create step ----

def _steps_without_evals():
    return [s for s in create.STEP_ORDER if not loop_view.STEP_EVALS.get(s)]


def test_every_create_step_has_evals_and_every_path_exists():
    assert _steps_without_evals() == []
    for label, evals in how_view.step_eval_rows():
        assert evals, label
        assert all(_exists(path) for _what, path in evals), label


def test_plant_a_new_step_without_evals_is_caught(monkeypatch):
    monkeypatch.setattr(create, "STEP_ORDER", (*create.STEP_ORDER, "zzz"))
    assert _steps_without_evals() == ["zzz"]


def test_each_step_node_lists_its_evals_and_its_gate():
    dot = loop_view.overview_dot(None)
    labels = SETTINGS["step_gates"]["labels"]
    for step in create.STEP_ORDER:
        line = next(x for x in dot.splitlines() if x.strip().startswith(f'"step:{step}" ['))
        assert all(short in line for short, _, _ in loop_view.STEP_EVALS[step]), step
        if step in labels:
            assert labels[step] in line


def test_plant_an_eval_changes_the_picture(monkeypatch):
    monkeypatch.setitem(loop_view.STEP_EVALS, "images", [("PLANTEDEVAL", "x", "app/main.py")])
    assert "PLANTEDEVAL" in loop_view.overview_dot(None)


# ---- the loop picture: only real moves, left to right ----

def _pairs(dot):
    return [(a, b) for a, b, _ in re.findall(r'"([^"]+)" -> "([^"]+)"(?: \[([^\]]*)\])?', dot)]


def test_loop_picture_draws_every_move_and_invents_none():
    dot = loop_view.loop_dot(None)
    real = [(a, b) for a, b, _ in fix_loop.LOOP_EDGES if a != "start"] + [("done", "open")]
    assert sorted(_pairs(dot)) == sorted(real)
    assert "rankdir=LR" in dot and "invis" not in dot


def test_plant_a_new_move_shows_and_an_unlisted_one_does_not(monkeypatch):
    monkeypatch.setattr(fix_loop, "LOOP_EDGES", (*fix_loop.LOOP_EDGES, ("guard", "keep_best", "x")))
    assert ("guard", "keep_best") in _pairs(loop_view.loop_dot(None))
    assert ("write", "guard") not in _pairs(loop_view.loop_dot(None))


def test_layout_columns_name_only_real_nodes_and_all_of_them():
    named = {n for col in loop_view.LOOP_COLUMNS for n in col}
    assert named == set(fix_loop.LOOP_STEPS) | {"done", "open"}
    assert {tuple(e) for e in loop_view.LOOP_CYCLE} <= {(a, b) for a, b, _ in fix_loop.LOOP_EDGES}


def test_the_cycle_is_drawn_bold():
    dot = loop_view.loop_dot(None)
    for a, b in loop_view.LOOP_CYCLE:
        assert next(x for x in dot.splitlines() if f'"{a}" -> "{b}"' in x).count("penwidth") == 1


# ---- the checks list ----

def test_every_visible_check_has_a_why_and_its_sources_exist():
    for key, row in BUILD["checks"].items():
        if row.get("hidden_unless_fail"):
            continue
        assert str(row.get("why") or "").strip(), key
        for path in PATH.findall(row["why"]):
            assert _exists(path), (key, path)


def test_checks_are_grouped_by_the_tier_the_loop_ranks_them_in():
    groups, hidden = how_view.check_rows(BUILD)
    assert [t for t, _ in groups] == [t for t in BUILD["loop"]["tiers"] if t in {g for g, _ in groups}]
    shown = {r["name"] for _, rows in groups for r in rows}
    visible = {r["label"] for r in BUILD["checks"].values() if not r.get("hidden_unless_fail")}
    assert shown == visible
    assert hidden == sum(1 for r in BUILD["checks"].values() if r.get("hidden_unless_fail"))


def test_plant_a_row_takes_the_highest_tier_among_its_checks():
    cfg = {"loop": {"tiers": ["hard_gate", "seo"], "default_tier": "seo",
                    "checks": {"a": {"tier": "seo"}, "b": {"tier": "hard_gate"}}},
           "checks": {"r": {"label": "R", "members": ["a", "b"], "ui_line": "u", "why": "w"},
                      "h": {"label": "H", "members": ["a"], "hidden_unless_fail": True}}}
    groups, hidden = how_view.check_rows(cfg)
    assert groups == [("hard_gate", [{"name": "R", "what": "u", "why": "w"}])] and hidden == 1


def test_a_check_without_a_why_says_not_recorded():
    cfg = {"loop": {"tiers": ["seo"], "checks": {}}, "checks": {"r": {"label": "R", "members": ["r"]}}}
    assert how_view.check_rows(cfg)[0][0][1][0]["why"] == how_view.NR


# ---- why you can trust it ----

def test_every_trust_line_names_modules_that_exist():
    rows = how_view.trust_rows(BUILD, MODELS)
    assert rows and all(mods for _, mods in rows)
    for _text_, mods in rows:
        assert all(_exists(m) for m in mods), mods


def test_trust_numbers_come_from_config():
    settings = {"evals": {"gate_on_change": True, "judge_min_pass_rate": 0.77},
                "chat_evals": {"pass_rate": 0.66}}
    text = " ".join(t for t, _ in how_view.trust_rows(
        BUILD, MODELS, settings, {"min_precision": 0.55, "min_recall": 0.44}))
    for n in ("77 %", "66 %", "55 %", "44 %"):
        assert n in text
    off = " ".join(t for t, _ in how_view.trust_rows(BUILD, MODELS, {"evals": {"gate_on_change": False}}))
    assert "switched off" in off


def test_the_check_eval_count_is_the_catalogue_size():
    text = " ".join(t for t, _ in how_view.trust_rows(BUILD, MODELS))
    assert f"each of the {len(BUILD['checks'])} checks" in text


# ---- the case block can be removed ----

def test_case_block_switch_reads_settings():
    assert SETTINGS["how_it_works"]["case_block"] is True
    assert how_view.case_block_enabled({"how_it_works": {"case_block": False}}) is False
    assert how_view.case_block_enabled({"how_it_works": {"case_block": True}}) is True
    assert how_view.case_block_enabled({}) is True and how_view.case_block_enabled(None) is True


def _with_case_block(monkeypatch, on: bool):
    import pipeline.util as u
    real = u.load_yaml

    def patched(path, *a, **k):
        data = real(path, *a, **k)
        if Path(path).name == "settings.yaml" and isinstance(data, dict):
            data = {**data, "how_it_works": {"case_block": on}}
        return data
    monkeypatch.setattr(u, "load_yaml", patched)


def test_screen_shows_the_case_block_when_on_and_all_of_it_goes_when_off(root, monkeypatch):  # noqa: F811
    _with_case_block(monkeypatch, True)
    on = _text(_run(screen="how"))
    assert how_view.case_answer()[0] in on and all(h in on for h in _doc_sections())
    _with_case_block(monkeypatch, False)
    off = _text(_run(screen="how"))
    assert how_view.case_answer()[0] not in off and not any(h in off for h in _doc_sections())
    assert how_view.INPUT_TITLE in off and "Why you can trust it" in off


def test_screen_shows_checks_agents_and_evals(root):  # noqa: F811
    text = _text(_run(screen="how"))
    groups, _ = how_view.check_rows(BUILD)
    for tier, rows in groups:
        assert how_view.tier_name(tier) in text
        assert all(how_view._md(r["name"]) in text and how_view._md(r["why"]) in text for r in rows)
    for label, evals in how_view.step_eval_rows():
        assert how_view._md(label) in text and all(how_view._md(p) in text for _, p in evals)
    for _, mods in how_view.trust_rows(BUILD, MODELS):
        assert all(how_view._md(m) in text for m in mods)
    assert "who starts" not in text.lower() and "Your click" not in text


# ---- the case doc: every claim labelled, every named file real ----

def _doc():
    return (ROOT / "docs" / "case_answer.md").read_text("utf-8")


def _items(section: str) -> list[str]:
    """The list items of one section, an item with its indented continuation lines."""
    body = dict(how_view.case_answer()[1])[section]
    items, cur = [], None
    for line in body.splitlines():
        if re.match(r"^(- |\d+\. )", line):
            cur = [line]
            items.append(cur)
        elif cur is not None and (line.startswith("  ") or not line.strip()):
            cur.append(line)
        elif cur is not None:
            cur = None
    return ["\n".join(i) for i in items]


CLAIM_SECTIONS = ("How we do it", "How it connects to data and improves over time", "What success means",
                  "IU's five principles, and where the code enforces them", "Assumptions")


def test_every_claim_in_the_case_doc_carries_a_label():
    for sec in CLAIM_SECTIONS:
        items = _items(sec)
        assert items, sec
        for it in items:
            if sec == "Assumptions" and "Why:" in it:
                continue               # an assumption is a stance; the labels sit on its parts
            assert any(lab in it for lab in LABELS), it


def test_every_assumption_has_why_and_what_it_rests_on():
    for it in _items("Assumptions"):
        assert "Why:" in it


def test_a_planned_claim_names_the_file_that_plans_it():
    for sec in CLAIM_SECTIONS:
        for it in _items(sec):
            if "[planned]" in it:
                assert any(_exists(p) for p in PATH.findall(it)), it


def test_every_file_the_case_doc_names_exists():
    paths = PATH.findall(_doc())
    assert paths
    for p in paths:
        assert _exists(p), p


def test_every_interest_and_stage_in_the_spec_is_named_in_the_case_doc():
    spec = load_yaml(ROOT / "config" / "personalisation.yaml")
    doc = _doc()
    for name in [*spec["interests"], *spec["stages"]]:
        assert name in doc, name


def test_plant_an_unlabelled_claim_is_caught(monkeypatch):
    monkeypatch.setattr(how_view, "case_answer", lambda path=None: ("t", [("How we do it", "- A claim with no label")]))
    assert not any(lab in _items("How we do it")[0] for lab in LABELS)


def test_the_old_wrong_lines_are_gone_from_the_case_doc():
    doc = _doc()
    for gone in ("not built yet (see assumptions)", "Publish is local", "Up to 10 rounds",
                 "Snapshots are fresh", "designed but not built"):
        assert gone not in doc, gone

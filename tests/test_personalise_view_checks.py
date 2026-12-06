"""Personalisation Part B1: the checks run on every resolved view (pipeline/personalise/view_checks.py).
A page that still holds `variants` is never checked as a whole (not_run); each reachable
interest x stage view and each test arm is rendered and checked; results merge per check name.
Fixtures only (tests/planted_errors/build/fixtures.py), no live data."""
import copy
import json
from pathlib import Path

import pytest

from pipeline.build.gates import check_numbers, run_gates, status
from pipeline.build.guide_checks import check_hook_chips
from pipeline.build.render import render
from pipeline.personalise.resolve import resolve
from pipeline.personalise.view_checks import run_view_gates
from tests.planted_errors.build import fixtures as fx

PLANT = json.loads((Path(__file__).parent / "planted_errors" / "personalise"
                    / "two_hooks_visible.json").read_text(encoding="utf-8"))
STEPS = {"pricing": {"label": "Preise ansehen", "href": "#cost_time"},
         "brochure": {"label": "Studienbroschüre anfordern", "href": "#brochure"}}
ROW = {"label": "Fernstudium", "price": 359, "months": 48, "fact_ids": ["f_price_fern"]}


def with_variants(page, *, stages=None, interests=("default", "cost"), arms=True):
    p = copy.deepcopy(page)
    p["cta"]["secondary"] = {**STEPS["brochure"], "places": ["next_step"]}
    hooks = {i: {"text": f"Hook {i}"} for i in interests}
    tool = {i: {"kind": "finder", "preset": {}, "block": {"kind": "finder", "questions": []}}
            for i in interests}
    slots = {"hero_hook": {"group": "interest", "alternatives": hooks},
             "slot_tool": {"group": "interest", "alternatives": tool},
             "second_cta": {"group": "stage", "alternatives": stages or {"default": "keep"}},
             "sticky_bar": {"group": "test", "alternatives": {"default": {"value": "off"}}}}
    if arms:
        slots["slot_tool"]["arm_blocks"] = {"calculator": {"kind": "calculator", "questions": [],
                                                           "rows": [dict(ROW)]}}
        slots["sticky_bar"]["alternatives"]["on"] = {"value": "on"}
    p["variants"] = {"slots": slots, "rules": {}, "steps": STEPS, "skipped": []}
    return p


@pytest.fixture
def env(tmp_path):
    return {"facts": fx.facts_by_id(), "urls": fx.make_sources(tmp_path)}


def view_gates(page, env, judge="ok", **kw):
    judge = fx.judge_ok(page) if judge == "ok" else judge
    html = render(page, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    return {g.name: g for g in run_view_gates(
        page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **fx.gate_cfg(),
        judge=judge, glossary=fx.CLEAN_GLOSSARY, keyword_map=fx.keyword_map_primary(), **kw)}


def test_unresolved_page_is_not_run(env):
    page = with_variants(fx.good_page())
    html = render(page, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    out = run_gates(page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **fx.gate_cfg())
    assert [(g.name, status(g)) for g in out] == [("variants_unresolved", "not_run")]
    assert not out[0].passed


def test_default_only_page_runs(env):
    page = with_variants(fx.good_page(), interests=("default",), arms=False)
    res = view_gates(page, env)
    assert res and all(g.input["views"] == 3 for g in res.values())
    # a default-only page checks like today's page: same status per check as its one default view
    base = resolve(page, "default", "exploring")
    html = render(base, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    plain = {g.name: status(g) for g in run_gates(
        base, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **fx.gate_cfg(),
        judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY, keyword_map=fx.keyword_map_primary())}
    assert {n: status(g) for n, g in res.items()} == plain


def test_page_without_variants_unchanged(env):
    page = fx.good_page()
    html = render(page, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    kw = dict(**fx.gate_cfg(), judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
              keyword_map=fx.keyword_map_primary())
    plain = run_gates(page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **kw)
    viewed = run_view_gates(page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **kw)
    assert viewed == plain


def test_views_counted_with_arms(env):
    page = with_variants(fx.good_page(), interests=("default", "cost"))
    res = view_gates(page, env)
    # 2 interests x 3 stages + one view per arm (sticky_bar=on, slot_tool=calculator)
    assert {g.input["views"] for g in res.values()} == {8}


def test_issue_names_view(env):
    stages = {"default": "keep", "exploring": "keep", "comparing": "broken", "deciding": "keep"}
    page = with_variants(fx.good_page(), stages=stages, arms=False)
    page["variants"]["steps"]["broken"] = {"label": "Melden Sie sich an", "href": "#x"}
    tone = view_gates(page, env)["tone_voice"]
    assert status(tone) == "fail"
    assert any(i.startswith("view cost × comparing: ") for i in tone.issues)
    assert not any(i.startswith("view cost × exploring: ") for i in tone.issues)
    assert not any(i.startswith("view cost × deciding: ") for i in tone.issues)


def test_bad_number_in_arm_block_names_the_arm(env):
    page = with_variants(fx.good_page())
    page["variants"]["slots"]["slot_tool"]["arm_blocks"]["calculator"]["rows"][0]["price"] = 299
    res = view_gates(page, env)
    assert status(res["numbers_in_facts"]) == "fail"
    issues = res["numbers_in_facts"].issues
    assert issues and all(i.startswith("view default × exploring [slot_tool=calculator]: ")
                          for i in issues)


def test_unknown_fact_in_arm_block_fails_facts_allowed(env):
    page = with_variants(fx.good_page())
    page["variants"]["slots"]["slot_tool"]["arm_blocks"]["calculator"]["rows"][0]["fact_ids"] = ["f_nope"]
    res = view_gates(page, env)
    assert status(res["facts_allowed"]) == "fail"
    assert res["facts_allowed"].issues[0].startswith("view default × exploring [slot_tool=calculator]: ")


def test_good_calculator_row_passes_numbers():
    page = fx.good_page()
    page["interactive"] = {"kind": "calculator", "rows": [dict(ROW)]}
    assert check_numbers(page, fx.facts_by_id()).passed


def test_judge_rejected_alt_hook_fails_only_its_views(env):
    page = with_variants(fx.good_page(), arms=False)
    judge = fx.judge_ok(page)
    judge["sentences"] += [{"id": "hook:default", "verdict": "framing_ok", "reason": "ok"},
                           {"id": "hook:cost", "verdict": "framing_has_claim", "reason": "promise"}]
    res = view_gates(page, env, judge=judge)
    issues = res["claims_cited"].issues
    assert status(res["claims_cited"]) == "fail"
    assert issues and all(i.startswith("view cost × ") for i in issues)
    assert len(issues) == 3                          # all three stages of the cost view
    assert all("hook:default" in i for i in issues)  # the view's hook is checked as the hero hook


def test_judge_is_not_called_again_and_not_changed(env):
    page = with_variants(fx.good_page(), arms=False)
    judge = fx.judge_ok(page)
    judge["sentences"].append({"id": "hook:cost", "verdict": "framing_has_claim", "reason": "x"})
    before = copy.deepcopy(judge)
    view_gates(page, env, judge=judge)
    assert judge == before


def test_crashing_view_is_not_run_never_pass(env, monkeypatch):
    page = with_variants(fx.good_page(), arms=False)
    import pipeline.personalise.view_checks as vc
    real = vc.resolve

    def boom(p, interest, stage, arms=None):
        if interest == "cost" and stage == "deciding":
            raise RuntimeError("bug")
        return real(p, interest, stage, arms)
    monkeypatch.setattr(vc, "resolve", boom)
    res = view_gates(page, env)
    assert res and all(status(g) != "pass" for g in res.values())
    assert all(g.input["views"] == 6 for g in res.values())   # the crashed view is counted


def test_two_hooks_visible_fails():
    assert check_hook_chips(PLANT["html_ok"]).passed
    res = check_hook_chips(PLANT["html"])
    assert status(res) == "fail"
    assert any("two hook lines are visible at once" in i for i in res.issues)


def test_check_not_applicable_in_some_views_still_passes(env):
    # the calculator arm has no finder questions, so finder_text cannot run there; it must not
    # turn the whole check into "not run" while it ran and passed elsewhere
    from pipeline.personalise.view_checks import _merge
    from pipeline.build.gates import not_run
    from pipeline.checks.text import CheckResult
    ok = CheckResult("c", "gate", True)
    res = _merge("c", [("view a", ok), ("view b", not_run("c", "gate", "nothing here"))], [])
    assert status(res) == "pass" and any("view b" in w for w in res.warnings)
    assert status(_merge("c", [("view b", not_run("c", "gate", "x"))], [])) == "not_run"

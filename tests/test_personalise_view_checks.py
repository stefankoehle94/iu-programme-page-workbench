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
    # (primary_cta_label is the one extra check: the label rule applies on every variants page)
    assert {n: status(g) for n, g in res.items() if n != "primary_cta_label"} == plain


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
    named = [i for i in tone.issues if "cost × comparing" in i]
    assert named and all(i.startswith("views default × comparing, cost × comparing: ") for i in named)
    assert not any("exploring" in i or "deciding" in i for i in tone.issues)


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
    assert len(issues) == 1                          # said once, naming the three views of cost
    assert issues[0].startswith("views cost × exploring, cost × comparing, cost × deciding: ")
    assert "hook:cost" in issues[0] and "hook:default" not in issues[0]   # the id the reviser knows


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


def _nr(label_reason="nothing here"):
    from pipeline.build.gates import not_run
    return not_run("c", "gate", label_reason)


def test_arm_view_not_run_is_only_a_warning():
    from pipeline.checks.text import CheckResult
    from pipeline.personalise.view_checks import _merge
    ok = CheckResult("c", "gate", True)
    res = _merge("c", [("view a", False, ok), ("view default × exploring [x=y]", True, _nr())], [])
    assert status(res) == "pass" and any("[x=y]" in w for w in res.warnings)


def test_default_view_not_run_with_a_passing_arm_stays_not_run():
    from pipeline.checks.text import CheckResult
    from pipeline.personalise.view_checks import _merge
    ok = CheckResult("c", "gate", True)
    res = _merge("c", [("view default × exploring", False, _nr()),
                       ("view default × exploring [x=y]", True, ok)], [])
    assert status(res) == "not_run" and res.issues[0].startswith("not run:")
    # one not-run interest x stage view is enough, even if the default view passed
    res = _merge("c", [("view default × exploring", False, ok), ("view cost × comparing", False, _nr())], [])
    assert status(res) == "not_run"
    assert status(_merge("c", [("view b", True, _nr())], [])) == "not_run"


def test_crash_line_kept_in_warnings_when_another_view_fails():
    from pipeline.checks.text import CheckResult
    from pipeline.personalise.view_checks import _merge
    bad = CheckResult("c", "gate", False, None, ["broken"])
    res = _merge("c", [("view a", False, bad)], ["view b could not be built (X: y)"])
    assert status(res) == "fail" and "view b could not be built (X: y)" in res.warnings


def test_missing_config_stays_an_exception_after_merge(env):
    # price_label has no config in this build_cfg: not run on every view; merged input must stay
    # "nothing was checked" so finish() does not excuse it as a top-fact gap
    from pipeline.build.loop import _ran_with_input
    page = with_variants(fx.good_page(), arms=False)
    cfg = {k: v for k, v in fx.build_cfg().items() if k != "price_label"}
    html = render(page, env["facts"], env["urls"], build_cfg=cfg)
    out = {g.name: g for g in run_view_gates(
        page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, build_cfg=cfg,
        programme_name=fx.PROGRAMME["name"], judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
        keyword_map=fx.keyword_map_primary())}
    g = out["price_label"]
    assert status(g) == "not_run" and g.input["views"] == 6
    assert not _ran_with_input(g)


def test_caller_html_edit_on_the_default_view_is_caught(env):
    page = with_variants(fx.good_page(), arms=False)
    html = render(page, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    edited = html.replace("</body>", "<p>Melden Sie sich an</p></body>")
    res = run_view_gates(page, edited, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG,
                         **fx.gate_cfg(), judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                         keyword_map=fx.keyword_map_primary())
    tone = next(g for g in res if g.name == "tone_voice")
    assert status(tone) == "fail" and tone.issues[0].startswith("view default × exploring: ")
    assert tone.input["views"] == 6                       # the extra html check is not an extra view


# ---------- final review: merged findings, one line per shared issue ----------

def _tone(issues_findings, name="tone_voice"):
    from pipeline.checks.text import CheckResult
    return CheckResult(name, "gate", not issues_findings, None, [i for i, _ in issues_findings],
                       input={"findings": [f for _, f in issues_findings]})


def test_merged_findings_come_from_every_view_and_stay_aligned_with_the_issues():
    from pipeline.build.loop import _tone_split
    from pipeline.personalise.view_checks import _merge
    soft = ("Satz 1: zu vage", {"rule": "vague_filler", "evidence": "irgendwie"})
    hard = ("Hook: Sie", {"rule": "du", "evidence": "Sie"})
    rows = [("view default × exploring", False, _tone([soft])),
            ("view cost × exploring", False, _tone([soft, hard]))]
    res = _merge("tone_voice", rows, [])
    assert [f["rule"] for f in res.input["findings"]] == ["vague_filler", "du"]   # deduplicated
    assert len(res.input["findings"]) == len(res.issues) == 2
    split = _tone_split(res, ("du", "no_pressure"))
    assert len(split["hard"]) == 1 and "Sie" in split["hard"][0] and len(split["soft"]) == 1
    only_soft = _merge("tone_voice", [("view a", False, _tone([soft])), ("view b", False, _tone([soft]))], [])
    assert _tone_split(only_soft, ("du", "no_pressure"))["hard"] == []             # waivable


def test_a_hard_finding_only_in_a_non_default_view_is_seen_by_the_loop(env):
    from pipeline.build.loop import _tone_split
    page = with_variants(fx.good_page(), arms=False)
    page["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]["text"] = "Melden Sie sich an"
    tone = view_gates(page, env)["tone_voice"]
    assert status(tone) == "fail"
    assert any(f["rule"] == "du" for f in tone.input["findings"])
    assert len(tone.input["findings"]) == len(tone.issues)
    assert _tone_split(tone, ("du", "no_pressure"))["hard"]


def test_a_shared_issue_is_one_line_naming_its_views_and_a_specific_one_names_its_view():
    from pipeline.checks.text import CheckResult
    from pipeline.personalise.view_checks import _merge
    def r(*issues):
        return CheckResult("c", "gate", False, None, list(issues))
    rows = [("view default × exploring", False, r("shared")),
            ("view cost × exploring", False, r("shared", "only cost")),
            ("view cost × deciding", False, r("shared"))]
    res = _merge("c", rows, [])
    assert res.issues == ["in all views: shared", "view cost × exploring: only cost"]
    part = _merge("c", rows[:2] + [("view x × y", False, CheckResult("c", "gate", True, None, []))], [])
    assert part.issues == ["views default × exploring, cost × exploring: shared",
                           "view cost × exploring: only cost"]


def test_slot_tool_arm_of_the_default_kind_is_not_a_second_view():
    from pipeline.personalise.view_checks import _view_list
    page = with_variants(fx.good_page())
    page["variants"]["slots"]["slot_tool"]["arm_blocks"]["finder"] = {"kind": "finder", "questions": []}
    labels = [lbl for _, _, _, lbl in _view_list(page)]
    assert any("slot_tool=calculator" in lbl for lbl in labels)
    assert not any("slot_tool=finder" in lbl for lbl in labels)


def test_two_issues_of_one_rule_in_different_sentences_both_survive_the_merge():
    from pipeline.personalise.view_checks import _merge
    a = ("Satz 1: Sie", {"rule": "du", "evidence": "Sie"})
    b = ("Satz 2: Sie", {"rule": "du", "evidence": "Sie"})
    res = _merge("tone_voice", [("view default × exploring", False, _tone([a, b])),
                                ("view cost × exploring", False, _tone([a, b]))], [])
    assert res.issues == ["in all views: Satz 1: Sie", "in all views: Satz 2: Sie"]
    assert len(res.input["findings"]) == 2


def test_merged_result_names_the_views_it_checked(env):
    page = with_variants(fx.good_page(), interests=("default", "cost"), arms=False)
    g = next(iter(view_gates(page, env).values()))
    assert g.input["view_labels"] == sorted(f"view {i} × {s}" for i in ("default", "cost")
                                            for s in ("exploring", "comparing", "deciding"))


def test_view_labels_are_not_an_input_for_the_loop(env):
    from pipeline.build.loop import _ran_with_input
    class G:
        input = {"views": 3, "failing_views": ["x"], "view_labels": ["view a × b"]}
    assert not _ran_with_input(G())


def test_checked_html_carries_the_moves_the_server_serves(env, monkeypatch):
    import pipeline.build.render as R
    from pipeline.personalise.spec import load_spec
    seen = []
    real = R.render
    monkeypatch.setattr(R, "render", lambda v, *a, **k: seen.append(v["view"].get("moves")) or real(v, *a, **k))
    page = with_variants(fx.good_page(), interests=("default",), arms=False)
    spec = load_spec()
    html = render(page, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    run_view_gates(page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, spec=spec,
                   **fx.gate_cfg(), judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                   keyword_map=fx.keyword_map_primary())
    assert seen and all(m == spec["signals"]["stage_rules"]["moves_up"] for m in seen)

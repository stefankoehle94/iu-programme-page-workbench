"""Phase 8: arm statistics, z-test and the winner decision (pipeline/experiments/analyse.py).

Planted errors: tests/planted_errors/experiments/decide_*.py. Each file defines
plant(fx, z_test) -> (stats, plan), EXPECT_ACTION and EXPECT_REASON.
"""
import json
import math
import runpy
from pathlib import Path

import pytest

from pipeline.experiments.analyse import arm_stats, decide, z_test
from tests.planted_errors.experiments import fixtures as fx

PLANTS = Path(__file__).resolve().parent / "planted_errors" / "experiments"
DECIDE_PLANTS = sorted(PLANTS.glob("decide_*.py"))
RUN = "r1"


def two_sided_p(z):
    return math.erfc(abs(z) / math.sqrt(2))


def pooled_z(x1, n1, x2, n2):
    p = (x1 + x2) / (n1 + n2)
    return (x2 / n2 - x1 / n1) / math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))


# ---------- arm_stats ----------

def test_arm_stats_counts_distinct_views_per_variant():
    events = (fx.visit("control", "v1") + fx.visit("control", "v2") + fx.visit("default", "v3"))
    s = arm_stats(events, RUN)
    assert (s["control"]["views"], s["default"]["views"]) == (2, 1)


def test_arm_stats_has_the_agreed_keys():
    s = arm_stats(fx.visit("control", "v1"), RUN)
    assert set(s["control"]) == {"views", "cta", "cta_rate", "bounce_rate", "read_to_end_rate"}


def test_arm_stats_double_page_view_counts_one_view():
    events = fx.visit("control", "v1") + fx.visit("control", "v1")
    assert arm_stats(events, RUN)["control"]["views"] == 1


def test_arm_stats_double_click_counts_once():
    s = arm_stats(fx.visit("control", "v1", cta=2) + fx.visit("control", "v2"), RUN)
    assert (s["control"]["cta"], s["control"]["cta_rate"]) == (1, 0.5)


def test_arm_stats_click_without_page_view_is_not_a_view():
    clicks_only = fx.visit("control", "v1", cta=1)[1:]
    assert "control" not in arm_stats(clicks_only, RUN) or arm_stats(clicks_only, RUN)["control"]["views"] == 0


def test_arm_stats_bounce_is_a_view_without_any_scroll_event():
    events = fx.visit("control", "v1") + fx.visit("control", "v2", depths=(25,))
    assert arm_stats(events, RUN)["control"]["bounce_rate"] == 0.5


def test_arm_stats_scrolling_to_100_is_not_a_bounce_and_reads_to_end():
    s = arm_stats(fx.visit("control", "v1", depths=(25, 50, 75, 100)), RUN)["control"]
    assert (s["bounce_rate"], s["read_to_end_rate"]) == (0.0, 1.0)


def test_arm_stats_scrolling_to_75_does_not_read_to_end():
    s = arm_stats(fx.visit("control", "v1", depths=(25, 50, 75)), RUN)["control"]
    assert s["read_to_end_rate"] == 0.0


def test_arm_stats_ignores_real_events():
    events = fx.visit("control", "v1") + fx.visit("control", "real", simulated=False, cta=1)
    s = arm_stats(events, RUN)["control"]
    assert (s["views"], s["cta"]) == (1, 0)


def test_arm_stats_ignores_other_runs():
    events = fx.visit("control", "v1") + fx.visit("control", "v2", run_id="other", cta=1)
    s = arm_stats(events, RUN)["control"]
    assert (s["views"], s["cta"]) == (1, 0)


def test_arm_stats_ignores_events_without_a_run_id():
    events = fx.visit("control", "v1") + fx.visit("control", "v2", run_id=None)
    assert arm_stats(events, RUN)["control"]["views"] == 1


def test_arm_stats_empty_input_has_no_arms():
    assert arm_stats([], RUN) == {}


def test_arm_stats_only_real_events_has_no_arms():
    assert arm_stats(fx.visit("control", "v1", simulated=False), RUN) == {}


def test_arm_stats_rates_are_zero_when_views_are_zero():
    # a variant that has events of the run but no page_view must not divide by zero
    s = arm_stats(fx.visit("control", "v1", cta=1)[1:], RUN)
    assert s == {} or s["control"]["cta_rate"] == 0.0


def test_arm_stats_rates_are_between_zero_and_one():
    events = []
    for i in range(20):
        events += fx.visit("default", f"v{i}", depths=(25, 50, 75, 100)[: i % 5], cta=i % 3 == 0)
    s = arm_stats(events, RUN)["default"]
    assert all(0 <= s[k] <= 1 for k in ("cta_rate", "bounce_rate", "read_to_end_rate"))


def test_arm_stats_does_not_change_its_input():
    events = fx.visit("control", "v1", cta=1)
    snapshot = json.dumps(events)
    arm_stats(events, RUN)
    assert json.dumps(events) == snapshot


# ---------- z_test ----------

def test_z_test_matches_the_pooled_formula():
    z, p = z_test(50, 1000, 80, 1000)
    assert z == pytest.approx(pooled_z(50, 1000, 80, 1000), rel=1e-6)
    assert p == pytest.approx(two_sided_p(z), rel=1e-6)


def test_z_test_is_two_sided():
    _, p_up = z_test(50, 1000, 80, 1000)
    _, p_down = z_test(80, 1000, 50, 1000)
    assert p_up == pytest.approx(p_down)


def test_z_test_swapping_arms_flips_the_sign_of_z():
    z_up, _ = z_test(50, 1000, 80, 1000)
    z_down, _ = z_test(80, 1000, 50, 1000)
    assert z_up == pytest.approx(-z_down) and z_up != 0


def test_z_test_equal_rates_give_z_zero_and_p_one():
    z, p = z_test(50, 1000, 50, 1000)
    assert z == pytest.approx(0) and p == pytest.approx(1)


def test_z_test_p_is_between_zero_and_one():
    assert 0 <= z_test(5, 100, 9, 120)[1] <= 1


def test_z_test_bigger_gap_gives_smaller_p():
    assert z_test(50, 1000, 90, 1000)[1] < z_test(50, 1000, 70, 1000)[1]


@pytest.mark.parametrize("args", [(0, 0, 5, 100), (5, 100, 0, 0), (0, 0, 0, 0)])
def test_z_test_without_visitors_raises(args):
    with pytest.raises(ValueError):
        z_test(*args)


# ---------- decide: known good ----------

def test_decide_known_good_challenger_wins():
    d = decide(fx.good_stats(), fx.plan())
    assert (d["action"], d["winner"]) == ("winner", fx.CHALLENGER)


def test_decide_result_has_the_agreed_keys():
    assert set(decide(fx.good_stats(), fx.plan())) >= {"action", "winner", "reason", "evidence"}


def test_decide_reason_is_plain_non_empty_text():
    assert decide(fx.good_stats(), fx.plan())["reason"].strip()


def test_decide_evidence_carries_the_thresholds_and_the_plan_hash():
    plan = fx.plan()
    ev = decide(fx.good_stats(), plan)["evidence"]
    assert ev["alpha"] == 0.05 and ev["power"] == 0.8 and ev["guardrail_tolerance"] == 0.02
    assert ev["min_per_arm"] == plan["min_per_arm"]
    assert plan["hash"] in json.dumps(ev)


def test_decide_evidence_carries_z_p_and_both_arms():
    ev = decide(fx.good_stats(), fx.plan())["evidence"]
    assert ev["z"] == pytest.approx(pooled_z(100, 2000, 160, 2000), rel=1e-6)
    assert ev["p"] == pytest.approx(two_sided_p(ev["z"]), rel=1e-6)
    assert set(ev["arms"]) == {fx.CURRENT, fx.CHALLENGER}


def test_decide_evidence_carries_one_result_per_guardrail():
    ev = decide(fx.good_stats(), fx.plan())["evidence"]
    assert len(ev["guardrails"]) == 2
    assert "bounce_rate" in json.dumps(ev["guardrails"])
    assert "read_to_end_rate" in json.dumps(ev["guardrails"])


def test_decide_evidence_is_plain_json_data():
    json.dumps(decide(fx.good_stats(), fx.plan())["evidence"])


def test_decide_guardrail_slightly_worse_but_within_tolerance_still_wins():
    stats = fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                     fx.arm(2000, cta=160, bounce=420, read=590))
    assert decide(stats, fx.plan())["action"] == "winner"


def test_decide_guardrail_better_is_fine():
    stats = fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                     fx.arm(2000, cta=160, bounce=300, read=800))
    assert decide(stats, fx.plan())["action"] == "winner"


def test_decide_bounce_rate_primary_lower_is_better():
    stats = fx.stats(fx.arm(2000, cta=100, bounce=600, read=600),
                     fx.arm(2000, cta=100, bounce=400, read=600))
    plan = fx.plan(spec_override={"primary_metric": "bounce_rate", "guardrails": ["read_to_end_rate"]})
    assert decide(stats, plan)["winner"] == fx.CHALLENGER


def test_decide_read_to_end_primary_higher_is_better():
    stats = fx.stats(fx.arm(2000, cta=100, bounce=400, read=400),
                     fx.arm(2000, cta=100, bounce=400, read=700))
    plan = fx.plan(spec_override={"primary_metric": "read_to_end_rate", "guardrails": ["bounce_rate"]})
    assert decide(stats, plan)["winner"] == fx.CHALLENGER


def test_decide_exactly_at_the_minimum_sample_is_enough():
    stats = fx.stats(fx.arm(100, cta=5, bounce=20, read=30), fx.arm(100, cta=40, bounce=20, read=30))
    assert decide(stats, fx.plan(min_per_arm=100))["action"] == "winner"


def test_decide_does_not_change_its_input():
    stats, plan = fx.good_stats(), fx.plan()
    before = json.dumps([stats, plan], sort_keys=True)
    decide(stats, plan)
    assert json.dumps([stats, plan], sort_keys=True) == before


def test_decide_is_repeatable():
    assert decide(fx.good_stats(), fx.plan()) == decide(fx.good_stats(), fx.plan())


def test_decide_works_with_other_variant_names():
    spec = {"arms": {"current": "default", "challenger": "variant-b"},
            "split": {"default": 0.5, "variant-b": 0.5}}
    stats = {"default": fx.arm(2000, cta=100, bounce=400, read=600),
             "variant-b": fx.arm(2000, cta=160, bounce=400, read=600)}
    assert decide(stats, fx.plan(spec_override=spec))["winner"] == "variant-b"


# ---------- decide: planted errors ----------

@pytest.mark.parametrize("plant", DECIDE_PLANTS, ids=lambda p: p.stem)
def test_planted_decision_error_gets_the_safe_action(plant):
    ns = runpy.run_path(str(plant))
    stats, plan = ns["plant"](fx, z_test)
    d = decide(stats, plan)
    assert d["action"] == ns["EXPECT_ACTION"], f"{plant.name}: {d['reason']}"
    assert d["action"] != "winner"


@pytest.mark.parametrize("plant", DECIDE_PLANTS, ids=lambda p: p.stem)
def test_planted_decision_error_never_names_the_challenger_as_winner(plant):
    stats, plan = runpy.run_path(str(plant))["plant"](fx, z_test)
    assert decide(stats, plan)["winner"] != fx.CHALLENGER


@pytest.mark.parametrize("plant", DECIDE_PLANTS, ids=lambda p: p.stem)
def test_planted_decision_error_has_a_reason_in_words(plant):
    stats, plan = runpy.run_path(str(plant))["plant"](fx, z_test)
    ns = runpy.run_path(str(plant))
    reason = decide(stats, plan)["reason"]
    assert reason.strip()
    if ns["EXPECT_REASON"]:
        assert ns["EXPECT_REASON"] in reason


@pytest.mark.parametrize("plant", DECIDE_PLANTS, ids=lambda p: p.stem)
def test_planted_decision_error_still_carries_evidence(plant):
    stats, plan = runpy.run_path(str(plant))["plant"](fx, z_test)
    ev = decide(stats, plan)["evidence"]
    assert ev["alpha"] == plan["rule"]["alpha"] and ev["min_per_arm"] == plan["min_per_arm"]


def test_hold_keeps_the_current_arm():
    stats, plan = runpy.run_path(str(PLANTS / "decide_not_significant.py"))["plant"](fx, z_test)
    d = decide(stats, plan)
    assert (d["action"], d["winner"]) == ("hold", fx.CURRENT)


def test_not_run_has_no_winner():
    stats, plan = runpy.run_path(str(PLANTS / "decide_below_min_sample.py"))["plant"](fx, z_test)
    d = decide(stats, plan)
    assert (d["action"], d["winner"]) == ("not_run", None)


def test_not_run_says_why_in_words():
    stats, plan = runpy.run_path(str(PLANTS / "decide_below_min_sample.py"))["plant"](fx, z_test)
    assert decide(stats, plan)["reason"].strip()


def test_challenger_far_better_below_minimum_is_not_a_winner_even_if_p_is_tiny():
    stats = fx.stats(fx.arm(60, cta=3), fx.arm(60, cta=40))
    assert z_test(3, 60, 40, 60)[1] < 0.001
    assert decide(stats, fx.plan(min_per_arm=100))["action"] == "not_run"


def test_planted_decision_error_files_have_header_and_cover_the_handover_list():
    names = {p.stem for p in DECIDE_PLANTS}
    for needed in ["decide_below_min_sample", "decide_guardrail_bounce_breached",
                   "decide_p_equals_alpha", "decide_not_significant", "decide_arm_missing"]:
        assert needed in names
    for p in DECIDE_PLANTS:
        text = p.read_text(encoding="utf-8")
        assert text.startswith("# PLANTS:") and "Must" in text.split("\n\n")[0], p.name


def test_guardrail_breach_reason_names_only_what_broke():
    stats, plan = runpy.run_path(str(PLANTS / "decide_guardrail_bounce_breached.py"))["plant"](fx, z_test)
    reason = decide(stats, plan)["reason"]
    assert "bounce_rate" in reason and "read_to_end_rate" not in reason


def test_guardrail_breach_is_recorded_in_the_evidence():
    stats, plan = runpy.run_path(str(PLANTS / "decide_guardrail_bounce_breached.py"))["plant"](fx, z_test)
    ev = decide(stats, plan)["evidence"]
    assert "bounce_rate" in json.dumps(ev["guardrails"])


def test_p_equal_to_alpha_is_not_a_win():
    stats, plan = runpy.run_path(str(PLANTS / "decide_p_equals_alpha.py"))["plant"](fx, z_test)
    d = decide(stats, plan)
    assert d["evidence"]["p"] == plan["rule"]["alpha"]
    assert d["action"] == "hold"


def test_p_just_below_alpha_is_a_win():
    _, p = z_test(100, 2000, 130, 2000)
    stats = fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                     fx.arm(2000, cta=130, bounce=400, read=600))
    plan = fx.plan(rule_override={"alpha": p * 1.01})
    assert decide(stats, plan)["action"] == "winner"

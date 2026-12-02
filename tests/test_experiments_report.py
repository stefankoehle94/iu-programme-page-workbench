"""Phase 8: experiment report (pipeline/experiments/report.py).

Planted errors: tests/planted_errors/experiments/report_*.py (TEXT, SIMULATED).
"""
import runpy
from pathlib import Path

import pytest

from pipeline.checks.text import CheckResult
from pipeline.experiments.analyse import decide
from pipeline.experiments.report import SIMULATED_BANNER, check_report, intent_stats, render_report
from tests.planted_errors.experiments import fixtures as fx

PLANTS = Path(__file__).resolve().parent / "planted_errors" / "experiments"
REPORT_PLANTS = sorted(PLANTS.glob("report_*.py"))
INTENTS = {"none": {"views": 40, "cta_rate": 0.1}, "budget": {"views": 12, "cta_rate": 0.0}}


def render(simulated=True, stats=None, weak=None, plan=None):
    plan = plan or fx.plan()
    stats = fx.good_stats() if stats is None else stats
    return render_report(plan, stats, decide(stats, plan), INTENTS, weak, simulated)


def rates(r):
    return {f"{r:.2f}", f"{r:.1%}", f"{r * 100:.1f}", f"{r * 100:.0f}%", f"{r:.3f}"}


# ---------- render_report ----------

def test_banner_constant_starts_with_simulated():
    assert SIMULATED_BANNER.startswith("SIMULATED")


def test_simulated_report_first_line_starts_with_simulated():
    assert render(simulated=True).splitlines()[0].startswith("SIMULATED")


def test_simulated_report_with_a_weak_spot_still_starts_with_simulated():
    weak = {"intent": "budget", "section": "cost", "cta_rate": 0.0, "views": 12, "reason": "low"}
    assert render(weak=weak).splitlines()[0].startswith("SIMULATED")


def test_real_report_has_no_simulated_banner():
    assert not render(simulated=False).startswith("SIMULATED")


def test_report_names_the_decision_action():
    assert "winner" in render().lower()


def test_report_names_a_hold_decision():
    stats = fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                     fx.arm(2000, cta=105, bounce=400, read=600))
    assert "hold" in render(stats=stats).lower()


def test_report_names_the_minimum_sample():
    assert str(fx.plan()["min_per_arm"]) in render()


def test_report_shows_views_of_each_arm():
    text = render(stats=fx.stats(fx.arm(1234, cta=100), fx.arm(4321, cta=900)))
    assert "1234" in text and "4321" in text


def test_report_shows_cta_rate_of_each_arm():
    text = render()
    assert any(r in text for r in rates(0.05)) and any(r in text for r in rates(0.08))


def test_report_has_a_not_measured_heading_with_each_unmeasured_guardrail():
    text = render()
    assert "Not measured" in text
    assert "Applications after the click" in text and "Time on page" in text


def test_report_unmeasured_items_sit_after_the_not_measured_heading():
    text = render()
    assert text.index("Not measured") < text.index("Applications after the click")


def test_report_without_unmeasured_guardrails_still_renders():
    spec = fx.spec()
    del spec["unmeasured_guardrails"]
    plan = fx.plan()
    plan["spec"] = spec
    assert render(plan=plan).strip()


def test_report_shows_the_intent_numbers():
    text = render()
    assert "budget" in text and "40" in text


def test_report_empty_real_run_says_not_run():
    plan = fx.plan()
    text = render_report(plan, {}, decide({}, plan), {}, None, False)
    assert "not run" in text.lower()


def test_report_empty_simulated_run_says_not_run_and_keeps_the_banner():
    plan = fx.plan()
    text = render_report(plan, {}, decide({}, plan), {}, None, True)
    assert text.splitlines()[0].startswith("SIMULATED") and "not run" in text.lower()


def test_report_never_says_winner_for_a_run_that_did_not_run():
    plan = fx.plan()
    text = render_report(plan, {}, decide({}, plan), {}, None, False)
    assert "winner" not in text.lower()


# ---------- check_report ----------

def test_check_report_returns_a_gate_result_with_its_name():
    r = check_report(render(), True)
    assert isinstance(r, CheckResult) and r.name == "report_simulated_label"


def test_check_report_known_good_simulated_report_passes():
    assert check_report(render(simulated=True), True).passed


def test_check_report_known_good_real_report_passes():
    assert check_report(render(simulated=False), False).passed


def test_check_report_accepts_a_manual_good_text():
    assert check_report("SIMULATED DATA\n\nDecision: hold\n", True).passed


@pytest.mark.parametrize("plant", REPORT_PLANTS, ids=lambda p: p.stem)
def test_planted_report_error_fails(plant):
    ns = runpy.run_path(str(plant))
    r = check_report(ns["TEXT"], ns["SIMULATED"])
    assert not r.passed and r.name == "report_simulated_label"


@pytest.mark.parametrize("plant", REPORT_PLANTS, ids=lambda p: p.stem)
def test_planted_report_error_says_why(plant):
    ns = runpy.run_path(str(plant))
    assert check_report(ns["TEXT"], ns["SIMULATED"]).issues


def test_planted_report_files_have_header_and_cover_the_handover_list():
    names = {p.stem for p in REPORT_PLANTS}
    assert {"report_banner_missing", "report_banner_not_first_line", "report_empty"} <= names
    for p in REPORT_PLANTS:
        assert p.read_text(encoding="utf-8").startswith("# PLANTS:"), p.name


@pytest.mark.parametrize("text", ["", "   \n", "\n\n"])
@pytest.mark.parametrize("simulated", [True, False])
def test_check_report_empty_text_is_never_a_pass(text, simulated):
    assert not check_report(text, simulated).passed


def test_check_report_banner_only_in_the_middle_fails():
    assert not check_report("Decision: hold\n\nSIMULATED DATA\n", True).passed


def test_check_report_lowercase_simulated_is_not_the_banner():
    assert not check_report("simulated data\nDecision: hold\n", True).passed


# ---------- intent_stats ----------

def events():
    return (fx.visit("default", "a", intent="budget", cta=1)
            + fx.visit("default", "b", intent="budget")
            + fx.visit("default", "c", intent="")
            + fx.visit("default", "d", intent="none", cta=1)
            + fx.visit("control", "e", intent="budget", cta=1))


def test_intent_stats_counts_views_per_intent_of_one_variant():
    assert intent_stats(events(), "r1", "default")["budget"]["views"] == 2


def test_intent_stats_cta_rate_per_intent():
    assert intent_stats(events(), "r1", "default")["budget"]["cta_rate"] == 0.5


def test_intent_stats_empty_intent_is_shown_as_none():
    s = intent_stats(events(), "r1", "default")
    assert "" not in s and s["none"]["views"] == 2


def test_intent_stats_other_variant_is_not_mixed_in():
    assert intent_stats(events(), "r1", "control")["budget"]["views"] == 1


def test_intent_stats_ignores_real_events_and_other_runs():
    extra = fx.visit("default", "x", intent="budget", simulated=False, cta=1) \
        + fx.visit("default", "y", intent="budget", run_id="other", cta=1)
    assert intent_stats(events() + extra, "r1", "default")["budget"]["views"] == 2


def test_intent_stats_no_events_is_empty():
    assert intent_stats([], "r1", "default") == {}


def test_intent_stats_unknown_variant_is_empty():
    assert intent_stats(events(), "r1", "nope") == {}

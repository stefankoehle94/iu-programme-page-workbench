"""A check that did not run is not listed (the user, 2026-12-07: "if some are not running remove
them from the view"). It still never counts as a pass (the release gate is unchanged)."""
import pytest

from app import page_checks, variants_view

NOTHING = [("finder_text", "not run: the page has no finder or calculator"),
           ("finder_rules", "not run: the page has no finder"),
           ("tradeoff_numbers", "not run: no trade-off word on the page")]


def _report(name, why):
    gate = {"name": name, "kind": "gate", "status": "not_run", "passed": False, "issues": [why]}
    return {"rounds": [{"round": 1, "gates": [gate], "failed": [], "not_run": [name]}],
            "passed_round": 1}


def _row_names(report):
    return {r["name"] for r in page_checks.check_rows(report, None, {"enabled": False})}


@pytest.mark.parametrize("name,why", NOTHING)
def test_nothing_to_check_is_not_listed(name, why):
    assert name not in _row_names(_report(name, why))
    assert name not in {r["name"] for r in variants_view.results_from_report(_report(name, why))}


@pytest.mark.parametrize("name,_why", NOTHING)
def test_any_other_reason_for_not_run_is_not_listed_either(name, _why):
    report = _report(name, "not run: the page HTML is missing")
    assert name not in {r["name"] for r in variants_view.results_from_report(report)}
    assert name not in _row_names(report)


def test_plant_a_failed_check_is_still_listed():
    gate = {"name": "finder_text", "kind": "gate", "status": "fail", "passed": False,
            "issues": ["the finder says something wrong"]}
    report = {"rounds": [{"round": 1, "gates": [gate], "failed": ["finder_text"], "not_run": []}],
              "passed_round": 1}
    assert "finder_text" in _row_names(report)

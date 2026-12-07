"""A check with nothing on the page to check is not listed (the user, 2026-12-07: "remove the
checks that dont run"). Any other "not run" still shows: missing input is never hidden."""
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
def test_plant_another_reason_for_not_run_still_shows(name, _why):
    report = _report(name, "not run: the page HTML is missing")
    assert name in {r["name"] for r in variants_view.results_from_report(report)}

"""Shared check contract (Control, 2026-12-02): text checks and build gates report the same way."""
from pipeline.checks.text import CheckResult, status, to_report


def test_status_derived_from_passed_for_old_callers():
    assert CheckResult("du", "gate", True).status == "pass"
    assert CheckResult("du", "gate", False).status == "fail"


def test_not_run_is_never_a_pass():
    """PLANT: a not_run result must not count as passed, even if a caller says passed=True."""
    r = CheckResult("keywords", "score", True, status="not_run",
                    issues=["not run: no keyword map"])
    assert r.passed is False and status(r) == "not_run"
    assert r.issues[0].startswith("not run:")


def test_not_run_gets_a_not_run_issue_first():
    r = CheckResult("keywords", "score", False, status="not_run", issues=["something else"],
                    input={"keywords": 0, "keyword_map": "missing"})
    assert r.issues[0].startswith("not run:")


def test_report_shape():
    r = CheckResult("keywords", "score", False, status="not_run",
                    issues=["not run: no keyword map"],
                    input={"keywords": 0, "keyword_map": "missing"},
                    checked="0 keywords in title, h1, meta, body")
    rep = to_report(r)
    assert set(rep) == {"name", "status", "checked", "input", "issues"}
    assert rep["status"] == "not_run" and isinstance(rep["input"], str)
    assert "keyword_map" in rep["input"]

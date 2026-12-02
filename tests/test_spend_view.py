"""Workbench side of paid search volume (Stefan, 2026-12-02: the spend question is asked in the
UI, not in Claude Code). Contract (Control): the pipeline writes the request (exception
spend_approval, subject search_volume_spend); the button calls
pipeline.keywords.spend.approve(...). The Workbench never writes the line itself."""
import json

import pytest

from app.spend_view import approve_request, card_info, spend_requests

REQ = {"id": "d_req1", "step": "seo", "subject": "search_volume_spend", "action": "exception",
       "exception_kind": "spend_approval", "at": "2026-12-01T10:00:00Z",
       "evidence": {"keywords": ["a", "b", "c"], "estimate_usd": 0.06, "spent_usd": 0.10,
                    "total_cap_usd": 1.0, "per_run_cap_usd": 0.5, "endpoint": "search_volume"}}


def test_only_spend_requests_are_listed():
    other = {**REQ, "id": "d_2", "exception_kind": "stale_data"}
    assert [r["id"] for r in spend_requests([REQ, other])] == ["d_req1"]


def test_card_shows_estimate_cap_remaining_and_age():
    c = card_info(REQ, now="2026-12-03T10:00:00Z")
    assert c == {"keywords": 3, "estimate_usd": 0.06, "spent_usd": 0.10, "total_cap_usd": 1.0,
                 "remaining_usd": 0.9, "per_run_cap_usd": 0.5, "age_days": 2, "expired": False,
                 "within_cap": True, "valid": True}


def test_plant_old_request_is_marked_expired():
    assert card_info(REQ, now="2026-12-09T10:00:01Z")["expired"] is True


def test_plant_estimate_over_the_remaining_cap_is_flagged():
    req = {**REQ, "evidence": {**REQ["evidence"], "estimate_usd": 0.95}}
    assert card_info(req, now="2026-12-01T11:00:00Z")["within_cap"] is False


def test_approve_calls_the_pipeline_with_the_request():
    calls = []
    approve_request(REQ, "dec", "x", lambda d, s, **kw: calls.append((d, s, kw)), log=[REQ])
    assert calls == [("dec", "x", {"amount_usd": 0.06, "keywords": ["a", "b", "c"],
                                    "request_id": "d_req1"})]


def test_plant_approve_without_the_pipeline_function_refuses():
    with pytest.raises(RuntimeError, match="not available"):
        approve_request(REQ, "dec", "x", None, log=[REQ])


def test_plant_approve_errors_become_a_message():
    def boom(*a, **kw):
        raise ValueError("caps changed")
    with pytest.raises(RuntimeError, match="caps changed"):
        approve_request(REQ, "dec", "x", boom, log=[REQ])


# ---- publish only a version that is itself ready (Control decision 2026-12-02) ----

from app.refresh_view import version_ready  # noqa: E402


def version(tmp_path, status, reason="r"):
    d = tmp_path / "data" / "pages" / "x" / "versions" / "v1"
    d.mkdir(parents=True)
    (d / "report.json").write_text(json.dumps({"status": status, "decision": {
        "status": status, "reason": reason}}))


def test_released_version_without_other_open_exceptions_is_ready(tmp_path):
    version(tmp_path, "auto_released")
    card = {"id": "d_v", "exception_kind": "ready_to_publish", "subject": "refresh:x"}
    assert version_ready(tmp_path, "x", "v1", [card], card) == (True, [])


def test_plant_held_back_version_is_not_offered(tmp_path):
    version(tmp_path, "exception", "top facts are gaps: state_recognition")
    ok, reasons = version_ready(tmp_path, "x", "v1", [], {"id": "d_v"})
    assert not ok and "state_recognition" in reasons[0]


def test_plant_other_open_exception_blocks_publishing(tmp_path):
    version(tmp_path, "auto_released")
    card = {"id": "d_v", "exception_kind": "ready_to_publish", "subject": "refresh:x"}
    gap = {"id": "d_g", "exception_kind": "top_fact_gap", "subject": "price",
           "reason": "Top fact missing: Preis"}
    ok, reasons = version_ready(tmp_path, "x", "v1", [card, gap], card)
    assert not ok and "Preis" in reasons[0]


def test_plant_missing_version_report_is_not_ready(tmp_path):
    ok, reasons = version_ready(tmp_path, "x", "v9", [], {"id": "d_v"})
    assert not ok and "report" in reasons[0]


# ---- review 2026-12-02 ----

def test_plant_time_without_zone_does_not_crash():
    req = {**REQ, "at": "2026-12-01T10:00:00"}
    assert card_info(req, now="2026-12-02T10:00:00")["age_days"] == 1
    assert card_info({**REQ, "at": "yesterday"}, now="2026-12-02T10:00:00Z")["age_days"] is None


@pytest.mark.parametrize("ev", [{}, {"estimate_usd": None}, {"estimate_usd": "abc"},
                                {"estimate_usd": 0}])
def test_plant_missing_or_zero_estimate_is_not_approvable(ev):
    c = card_info({**REQ, "evidence": {**REQ["evidence"], **ev} if ev else {}},
                  now="2026-12-01T11:00:00Z")
    assert c["valid"] is False


def test_plant_estimate_over_the_per_run_cap_is_flagged():
    req = {**REQ, "evidence": {**REQ["evidence"], "estimate_usd": 0.6, "per_run_cap_usd": 0.5}}
    assert card_info(req, now="2026-12-01T11:00:00Z")["within_cap"] is False


def test_plant_second_approval_of_the_same_request_is_refused():
    log = [REQ, {"id": "d_ok", "action": "approve_spend", "who": "user", "overrules": "d_req1",
                 "evidence": {"request_id": "d_req1"}}]
    calls = []
    with pytest.raises(RuntimeError, match="already"):
        approve_request(REQ, "dec", "x", lambda *a, **kw: calls.append(1), log=log)
    assert calls == []


def test_version_gate_survives_odd_reports(tmp_path):
    d = tmp_path / "data" / "pages" / "x" / "versions" / "v1"
    d.mkdir(parents=True)
    (d / "report.json").write_text(json.dumps({"decision": "weird"}))
    ok, reasons = version_ready(tmp_path, "x", "v1", [{"id": "e", "exception_kind": "stale_data"}],
                                {"id": "d_v"})
    assert not ok and all(reasons)

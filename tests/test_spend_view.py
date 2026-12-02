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
                                    "request_id": "d_req1", "reason": None})]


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


# ---- requests saved as "hold" before spend_approval was an exception kind (2026-12-02) ----

from app.spend_view import pending_holds  # noqa: E402

HOLD = {"id": "d_hold1", "who": "pipeline", "step": "seo", "subject": "search_volume_spend",
        "action": "hold", "evidence": {"keywords": ["a"], "estimate_usd": 0.0125}}


def test_unanswered_spend_hold_is_a_request():
    """PLANT: the live Soziale Arbeit request is a hold -> without this no card shows."""
    assert [r["id"] for r in pending_holds([HOLD])] == ["d_hold1"]


def test_answered_or_other_holds_are_not_requests():
    approved = {"id": "d_ok", "action": "approve_spend", "overrules": "d_hold1"}
    other = {**HOLD, "id": "d_x", "subject": "search_volume"}
    by_user = {**HOLD, "id": "d_u", "who": "user"}
    assert pending_holds([HOLD, approved]) == []
    assert pending_holds([other, by_user]) == []


from app.spend_view import money  # noqa: E402


@pytest.mark.parametrize("v,shown", [(0.0125, "$0.0125"), (0.0906, "$0.0906"), (0.5, "$0.50"),
                                     (2, "$2.00"), (None, "unknown"), (True, "unknown")])
def test_money_never_rounds_a_small_amount_away(v, shown):
    """PLANT: 'Approve $0.01' for a $0.0125 request (seen 2026-12-02)."""
    assert money(v) == shown


# ---- Control 2026-12-02: keyword-spend exceptions never block publishing a version ----

@pytest.mark.parametrize("kind", ["stale_data", "budget_cap", "spend_approval"])
def test_keyword_spend_exceptions_do_not_block_publishing(tmp_path, kind):
    version(tmp_path, "auto_released")
    card = {"id": "d_v", "exception_kind": "ready_to_publish", "subject": "refresh:x"}
    other = {"id": "d_o", "exception_kind": kind, "reason": "about volumes"}
    assert version_ready(tmp_path, "x", "v1", [card, other], card) == (True, [])


# ---- Keyword research 64e826a: approve() refuses a repeated request_id ----

def test_repeat_approval_from_approve_says_already_approved(tmp_path):
    """PLANT: approve() raises 'request X is already approved' -> plain words, no crash."""
    def approve(*a, **k):
        raise ValueError(f"request {k['request_id']} is already approved")
    with pytest.raises(RuntimeError, match="already answered") as e:   # covers decline too
        approve_request(REQ, tmp_path, "x", approve, log=[])
    assert "not saved" not in str(e.value)


# ---- review: one request, one card ----

def test_only_the_newest_unanswered_hold_is_shown():
    older = {**HOLD, "id": "d_h0"}
    newer = {**HOLD, "id": "d_h2"}
    assert [r["id"] for r in pending_holds([older, newer])] == ["d_h2"]


def test_plant_hold_and_newer_exception_give_one_card():
    """PLANT: the pipeline re-asked as a spend_approval exception; the old hold must go."""
    from app.spend_view import all_requests
    exc = {**HOLD, "id": "d_e", "action": "exception", "exception_kind": "spend_approval"}
    assert [r["id"] for r in all_requests([HOLD, exc], [exc])] == ["d_e"]


def test_hold_from_another_step_is_not_a_request():
    assert pending_holds([{**HOLD, "step": "write"}]) == []


def test_plant_same_cause_listed_once_on_the_version_card(tmp_path):
    """PLANT: the gap and the release it blocks were two 'Still open' lines for one cause."""
    version(tmp_path, "auto_released")
    card = {"id": "d_v", "exception_kind": "ready_to_publish", "subject": "refresh:x"}
    gap = {"id": "d_g", "exception_kind": "top_fact_gap", "reason": "Top fact missing: X",
           "evidence": {"field": "x"}}
    rel = {"id": "d_r", "exception_kind": "release_blocked", "reason": "Not released: gaps x",
           "evidence": {"top_fact_gaps": ["x"]}}
    ok, reasons = version_ready(tmp_path, "x", "v1", [card, gap, rel], card)
    assert reasons == ["Still open: Top fact missing: X"]


# ---- Decline (the user, 2026-12-02: "I cant decline this"; decline() from Keyword research) ----

from app.spend_view import decline_request, show_reason  # noqa: E402


def test_decline_calls_the_pipeline_with_the_request_id_and_reason(tmp_path):
    seen = {}

    def decline(decisions_dir, slug, request_id, reason=None):
        seen.update(slug=slug, request_id=request_id, reason=reason)
        return {}
    decline_request(REQ, tmp_path, "x", decline, reason="too early", log=[])
    assert seen == {"slug": "x", "request_id": REQ["id"], "reason": "too early"}


def test_decline_reason_is_optional(tmp_path):
    seen = {}
    decline_request(REQ, tmp_path, "x", lambda d, s, request_id, reason=None:
                    seen.update(reason=reason), reason="  ", log=[])
    assert seen == {"reason": None}


@pytest.mark.parametrize("msg", ["request d_req1 was already answered",
                                 "request d_req1 was replaced by a newer request",
                                 "request d_req1 is already approved"])
def test_plant_answered_request_says_already_answered(tmp_path, msg):
    def decline(*a, **k):
        raise ValueError(msg)
    with pytest.raises(RuntimeError, match="already answered"):
        decline_request(REQ, tmp_path, "x", decline, log=[])


def test_answered_request_is_refused_before_calling(tmp_path):
    log = [{"id": "d_no", "action": "decline_spend", "overrules": REQ["id"]}]
    with pytest.raises(RuntimeError, match="already answered"):
        decline_request(REQ, tmp_path, "x", lambda *a, **k: 1 / 0, log=log)


def test_decline_unavailable_says_so(tmp_path):
    with pytest.raises(RuntimeError, match="not available"):
        decline_request(REQ, tmp_path, "x", None, log=[])


def test_other_decline_error_is_not_saved(tmp_path):
    def decline(*a, **k):
        raise ValueError("unknown request id")
    with pytest.raises(RuntimeError, match="not saved"):
        decline_request(REQ, tmp_path, "x", decline, log=[])


def test_approve_says_already_answered_after_a_decline(tmp_path):
    def approve(*a, **k):
        raise ValueError("request d_req1 was already answered")
    with pytest.raises(RuntimeError, match="already answered"):
        approve_request(REQ, tmp_path, "x", approve, log=[])


def test_plant_cost_is_said_once_on_the_spend_card():
    """PLANT: the inbox printed the pipeline's cost sentence and the card's cost line."""
    assert show_reason({"exception_kind": "spend_approval", "reason": "costs $0.0125"}) is False
    assert show_reason({"exception_kind": "top_fact_gap", "reason": "x"}) is True


def test_plant_unrelated_error_mentioning_already_is_not_answered(tmp_path):
    """PLANT: a slug or id echoed in an error must not read as 'already answered'."""
    def decline(*a, **k):
        raise ValueError("no spend request d_req1 for slug 'already-done'")
    with pytest.raises(RuntimeError, match="not saved"):
        decline_request(REQ, tmp_path, "x", decline, log=[])


# ---- approve(reason=None) on main a683b73 ----

def test_approve_passes_the_typed_reason(tmp_path):
    seen = {}
    approve_request(REQ, tmp_path, "x", lambda *a, **k: seen.update(k), log=[],
                    reason="  worth it  ")
    assert seen["reason"] == "worth it" and seen["request_id"] == REQ["id"]


def test_approve_without_reason_sends_none(tmp_path):
    seen = {}
    approve_request(REQ, tmp_path, "x", lambda *a, **k: seen.update(k), log=[])
    assert seen["reason"] is None

"""Phase 8: flow proposal after a test (pipeline/experiments/run.py propose_flow).

A passing proposal waits for the user as a ready_to_publish exception; a failing one is logged
and dropped; no test decision or no weak spot means no proposal. All files in tmp_path.
"""
import json

import pytest
import yaml

from pipeline.checks.text import load_rules
from pipeline.decisions import load_decisions, open_exceptions
from pipeline.experiments import propose
from pipeline.experiments.run import propose_flow
from tests.planted_errors.build import fixtures as bfx
from tests.planted_errors.experiments import fixtures as fx

FLOW = {"min_views_per_intent": 30, "intent_sections": {"quereinstieg": "career"}}
RATES = {"none": {"views": 100, "cta_rate": 0.1}, "quereinstieg": {"views": 50, "cta_rate": 0.02}}


def decision(action="hold"):
    return {"action": action, "winner": None if action == "not_run" else fx.CURRENT,
            "reason": "r", "evidence": {}}


RELEASED = {"status": "auto_released", "built_at": "2026-12-02T11:00:00+00:00"}


def call(tmp_path, action="hold", rates=None, page=None, flow=None, report=RELEASED):
    page = page or bfx.good_page()
    kw = dict(exp_dir=tmp_path / "experiments", decisions_dir=tmp_path / "decisions",
              variants_path=tmp_path / "variants" / f"{fx.SLUG}.yaml")
    out = propose_flow(fx.plan(), decision(action), RATES if rates is None else rates, page,
                       facts_by_id=bfx.facts_by_id(), allowed=bfx.ALLOWED,
                       source_urls=bfx.make_sources(tmp_path), sources_cfg=bfx.SOURCES_CFG,
                       rules=load_rules(), flow_cfg=flow or FLOW, at="2026-12-02T12:00:00Z",
                       page_report=report, **kw)
    return out, kw


def log_lines(kw):
    p = kw["exp_dir"] / "log.jsonl"
    return [json.loads(l) for l in p.read_text("utf-8").splitlines()] if p.exists() else []


# ---------- known good ----------

def test_passing_proposal_waits_for_the_user(tmp_path):
    out, kw = call(tmp_path)
    assert out["status"] == "proposed"
    exc = open_exceptions(load_decisions(kw["decisions_dir"], fx.SLUG))
    assert [e["exception_kind"] for e in exc] == ["ready_to_publish"]


def test_passing_proposal_logs_a_propose_decision_with_gate_results(tmp_path):
    _, kw = call(tmp_path)
    d = [x for x in load_decisions(kw["decisions_dir"], fx.SLUG) if x["action"] == "propose"]
    assert len(d) == 1 and d[0]["step"] == "tracking" and d[0]["who"] == "pipeline"
    assert all(g["passed"] for g in d[0]["evidence"]["gates"])
    assert d[0]["evidence"]["intent"] == "quereinstieg"


def test_passing_proposal_is_written_to_variants_as_stand_in(tmp_path):
    out, kw = call(tmp_path)
    doc = yaml.safe_load(kw["variants_path"].read_text("utf-8"))
    assert doc["stand_in"] is True
    v = doc["variants"][0]
    assert v["id"] == out["variant"]["id"] == "flow-quereinstieg"
    assert v["status"] == "waiting_for_user" and v["section_order"][:2] == ["hero", "career"]
    assert v["intent"] == "quereinstieg" and v["based_on"] == "default"


def test_passing_proposal_html_is_rendered_next_to_the_report(tmp_path):
    out, kw = call(tmp_path)
    html = kw["exp_dir"] / fx.SPEC["id"] / "proposal-flow-quereinstieg.html"
    assert html.is_file() and "data-section" in html.read_text("utf-8")


def test_passing_proposal_logs_a_proposal_line_in_the_experiment_log(tmp_path):
    _, kw = call(tmp_path)
    line = log_lines(kw)[-1]
    assert (line["kind"], line["status"], line["experiment"]) == ("proposal", "proposed",
                                                                   fx.SPEC["id"])
    assert line["gates"] and all(g["passed"] for g in line["gates"])


def test_proposal_never_changes_the_default_page(tmp_path):
    page = bfx.good_page()
    before = json.dumps(page, sort_keys=True)
    call(tmp_path, page=page)
    assert json.dumps(page, sort_keys=True) == before


# ---------- no proposal ----------

def test_no_test_decision_means_no_proposal(tmp_path):
    out, kw = call(tmp_path, action="not_run")
    assert out["status"] == "none" and "not run" in out["reason"].lower()
    assert not kw["variants_path"].exists()
    assert open_exceptions(load_decisions(kw["decisions_dir"], fx.SLUG)) == []


def test_no_weak_spot_means_no_proposal_and_nothing_for_the_user(tmp_path):
    out, kw = call(tmp_path, rates={"quereinstieg": {"views": 5, "cta_rate": 0.0}})
    assert out["status"] == "none"
    assert not kw["variants_path"].exists()
    assert open_exceptions(load_decisions(kw["decisions_dir"], fx.SLUG)) == []
    assert log_lines(kw)[-1]["status"] == "none"


def test_empty_intent_rates_is_no_proposal_not_a_pass(tmp_path):
    out, _ = call(tmp_path, rates={})
    assert out["status"] == "none"


# ---------- planted: a proposal that breaks a gate ----------

@pytest.fixture
def tampered(monkeypatch):
    """Planted error: the reorder step also rewrites a sentence (a new claim)."""
    real = propose.reorder

    def bad(page, section):
        out = real(page, section)
        out["sections"][1]["sentences"][0]["text"] = "Nur heute: Du sparst 4711 €."
        return out
    monkeypatch.setattr(propose, "reorder", bad)


def test_planted_proposal_with_changed_text_is_rejected(tmp_path, tampered):
    out, kw = call(tmp_path)
    assert out["status"] == "rejected"
    assert "same_core_facts" in [g["name"] for g in out["gates"] if not g["passed"]]


def test_planted_rejected_proposal_never_reaches_the_user(tmp_path, tampered):
    _, kw = call(tmp_path)
    assert open_exceptions(load_decisions(kw["decisions_dir"], fx.SLUG)) == []
    assert not kw["variants_path"].exists()


def test_planted_rejected_proposal_is_logged_with_the_failed_gates(tmp_path, tampered):
    _, kw = call(tmp_path)
    d = [x for x in load_decisions(kw["decisions_dir"], fx.SLUG) if x["action"] == "reject"]
    assert len(d) == 1 and "same_core_facts" in d[0]["reason"]
    assert log_lines(kw)[-1]["status"] == "rejected"


# ---------- planted: the default page itself fails the gates ----------

def stale_page():
    """Planted error: the default page cites a fact id that is not in the fact file
    (page built from an older fact file)."""
    page = bfx.good_page()
    page["sections"][1]["sentences"][0]["fact_ids"] = ["f_gone_since_rebuild"]
    return page


def test_planted_stale_default_page_blocks_the_proposal(tmp_path):
    out, kw = call(tmp_path, page=stale_page())
    assert out["status"] == "blocked"
    assert "default page" in out["reason"] and "facts_allowed" in out["reason"]


def test_planted_stale_default_page_writes_no_variant_and_asks_nobody(tmp_path):
    _, kw = call(tmp_path, page=stale_page())
    assert not kw["variants_path"].exists()
    decisions = load_decisions(kw["decisions_dir"], fx.SLUG)
    assert open_exceptions(decisions) == []
    assert [d["action"] for d in decisions] == ["hold"]
    assert log_lines(kw)[-1]["status"] == "blocked"


# ---------- code review 2026-12-02 ----------

def test_running_propose_twice_asks_the_user_once(tmp_path):
    call(tmp_path)
    _, kw = call(tmp_path)
    exc = open_exceptions(load_decisions(kw["decisions_dir"], fx.SLUG))
    assert len(exc) == 1


def test_blocked_twice_logs_one_hold(tmp_path):
    call(tmp_path, page=stale_page())
    _, kw = call(tmp_path, page=stale_page())
    assert [d["action"] for d in load_decisions(kw["decisions_dir"], fx.SLUG)] == ["hold"]


def test_missing_min_views_in_flow_config_fails_loudly(tmp_path):
    with pytest.raises(ValueError, match="min_views_per_intent"):
        call(tmp_path, flow={"intent_sections": {"quereinstieg": "career"}})


# ---------- planted: the default page has an open exception (Control 2026-12-02) ----------

def open_top_fact_gap(kw_dir):
    from pipeline.decisions import append_decision
    append_decision(kw_dir, fx.SLUG, step="facts", subject="state_recognition",
                    action="exception", exception_kind="top_fact_gap",
                    reason="No verified fact for state recognition.", evidence={})


def test_planted_open_page_exception_blocks_the_proposal(tmp_path):
    open_top_fact_gap(tmp_path / "decisions")
    out, kw = call(tmp_path)
    assert out["status"] == "blocked"
    assert "top_fact_gap" in out["reason"] and "state_recognition" in out["reason"]
    assert not kw["variants_path"].exists()


def test_planted_open_page_exception_adds_no_new_exception(tmp_path):
    open_top_fact_gap(tmp_path / "decisions")
    _, kw = call(tmp_path)
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(kw["decisions_dir"],
                                                                         fx.SLUG))]
    assert kinds == ["top_fact_gap"]


def test_resolved_page_exception_no_longer_blocks(tmp_path):
    from pipeline.decisions import append_decision
    d = tmp_path / "decisions"
    open_top_fact_gap(d)
    exc = open_exceptions(load_decisions(d, fx.SLUG))[0]
    append_decision(d, fx.SLUG, step="facts", subject="state_recognition", action="resolve",
                    reason="Fact found on an official page.", evidence={}, who="user",
                    overrules=exc["id"])
    out, _ = call(tmp_path)
    assert out["status"] == "proposed"


# ---------- the starting page must be released (Stefan 2026-12-02: wait for score 80) ----------

def run_exception(d, kind="release_blocked", at="2026-12-02T10:00:00Z"):
    from pipeline.decisions import append_decision
    append_decision(d, fx.SLUG, step="write", subject="run:write", action="exception",
                    exception_kind=kind, reason="Not released: score 77.9, target 80", evidence={},
                    at=at)


def test_planted_page_not_released_blocks_the_proposal(tmp_path):
    out, kw = call(tmp_path, report={"status": "exception", "built_at": RELEASED["built_at"]})
    assert out["status"] == "blocked" and "not released" in out["reason"]
    assert not kw["variants_path"].exists()


def test_missing_page_report_is_not_run_never_a_pass(tmp_path):
    out, kw = call(tmp_path, report=None)
    assert out["status"] == "blocked" and "not run" in out["reason"]
    assert not kw["variants_path"].exists()


def test_run_exception_from_an_older_build_does_not_block_a_released_page(tmp_path):
    run_exception(tmp_path / "decisions", at="2026-12-02T10:00:00Z")   # before built_at 11:00
    out, kw = call(tmp_path)
    assert out["status"] == "proposed"
    d = [x for x in load_decisions(kw["decisions_dir"], fx.SLUG) if x["action"] == "propose"][0]
    assert d["evidence"]["ignored_page_exceptions"]   # says what it did not count, and why


def test_run_exception_from_after_the_build_still_blocks(tmp_path):
    run_exception(tmp_path / "decisions", at="2026-12-02T11:30:00Z")   # after built_at 11:00
    out, _ = call(tmp_path)
    assert out["status"] == "blocked" and "release_blocked" in out["reason"]


def test_older_top_fact_gap_still_blocks_a_released_page(tmp_path):
    run_exception(tmp_path / "decisions", kind="top_fact_gap", at="2026-12-02T10:00:00Z")
    out, _ = call(tmp_path)
    assert out["status"] == "blocked" and "top_fact_gap" in out["reason"]

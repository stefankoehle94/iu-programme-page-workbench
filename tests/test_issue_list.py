"""One issue list per page; resolve or accept; then green without a rebuild (the user
2026-12-07: "it should always go through the check loops ... so we know all the issues and can
resolve or accept them and then it should move to a green state"; "fact errors must be fixed").

Planted cases: (a) a missing top fact does not stop Write and is an issue; (b) a failing images
step does not stop Write and is an issue; (c) every issue accepted -> green with no runner call;
(d) an accept on claims_cited is refused and the page stays not green; (e) an accept holds only
while the inputs / page text are the same; (f) a Write that crashes ends in one Try-again card.
"""
import json

import pytest

from pipeline.build import issues
from pipeline.create import create_page
from pipeline.decisions import append_decision, load_decisions, open_exceptions
from tests.planted_errors.build import fixtures as fx
from tests.test_create import ALL_BUILT, FakeRunner, go, report

CFG = fx.real_build_cfg()
PID = "x__overview"
FP, TXT = "sha256:inputs-A", "sha256:text-A"


def item(name, button="rebuild", status="fail"):
    return {"name": name, "status": status, "owner": "writer", "why_not_fixed": f"{name} still fails",
            "user_action": {"label": "Rebuild the page", "button": button}, "also": []}


def rep(open_checks=(), blocked_by="gates", status="exception", **extra):
    return {"status": status, "accept_inputs": FP, "page_text_fp": TXT,
            "built_at": "2026-12-07T10:00:00+00:00",
            "decision": {"status": status, "reason": "held", "blocked_by": blocked_by,
                         "top_fact_gaps": extra.pop("gaps", [])},
            "open_checks": list(open_checks), **extra}


def eff(report, decisions, fp=FP):
    return issues.effective(report, decisions, slug="x", page_id=PID, inputs_fp=fp, build_cfg=CFG)


@pytest.fixture
def dec(tmp_path):
    return tmp_path / "dec"


def log(dec):
    return load_decisions(dec, "x")


# ---------- (a) (b) (f): the run reaches Write ----------

def test_a_missing_top_fact_does_not_stop_write_and_is_an_issue(tmp_path):
    """PLANT (a): the facts gate misses a top fact -> Write runs, the gap is an open issue."""
    report(tmp_path, "exception", "top facts are gaps", decision={
        "status": "exception", "reason": "top facts are gaps", "blocked_by": "top_fact_gap",
        "top_fact_gaps": ["price"]})
    gates = {s: {"check": (lambda slug, r=None: {"ok": True, "missing": [], "reason": "",
                                                 "retry": False}), "tries": 0}
             for s in ("research", "images", "seo")}
    gates["facts"] = {"check": lambda slug, r=None: {"ok": False, "missing": ["price"],
                      "reason": "top fact(s) missing: price", "retry": True}, "tries": 0}
    r = FakeRunner()

    def run(step, args):
        nxt = tmp_path / "next_report.json"
        if step == "write":
            d = tmp_path / "pages" / "x"
            d.mkdir(parents=True, exist_ok=True)
            (d / "report.json").write_text(nxt.read_text("utf-8"), "utf-8")
        return r(step, args)
    out = create_page("x", runner=run, built={**ALL_BUILT, "images": True}, gates=gates,
                      decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages")
    assert r.calls[-1] == "write" and out["stopped_at"] == "write"
    d = load_decisions(tmp_path / "dec", "x")
    kinds = [e["exception_kind"] for e in open_exceptions(d)]
    assert "missing_facts" in kinds and "release_blocked" in kinds      # both stay open
    report_json = json.loads((tmp_path / "pages/x/report.json").read_text("utf-8"))
    ids = [i["id"] for i in issues.issue_list(report_json, d, slug="x", page_id=PID, build_cfg=CFG)]
    assert ids[0] == "fact:price"


def test_a_failing_images_step_does_not_stop_write_and_is_an_issue(tmp_path):
    """PLANT (b)."""
    report(tmp_path, "exception", "not run: images_logged", decision={
        "status": "exception", "reason": "not run: images_logged", "blocked_by": "not_run"})
    r = FakeRunner({"images": 1})
    out = go(tmp_path, r, built={**ALL_BUILT, "images": True})
    assert "write" in r.calls and out["stopped_at"] == "write"
    d = load_decisions(tmp_path / "dec", "x")
    got = issues.issue_list({}, d, slug="x", page_id=PID, build_cfg=CFG)
    assert [(i["id"], i["state"]) for i in got] == [("step:images", "open")]
    assert got[0]["action"]["button"] == "rebuild" and got[0]["acceptable"] is True


def test_write_crash_is_one_try_again_card_that_can_not_be_accepted(tmp_path):
    """PLANT (f): no page, no report: nothing to check; one card with Try again."""
    r = FakeRunner({"write": 2})
    out = go(tmp_path, r)
    assert out["status"] == "exception" and out["stopped_at"] == "write"
    d = load_decisions(tmp_path / "dec", "x")
    (e,) = [e for e in open_exceptions(d) if e["exception_kind"] == "step_failed"]
    (i,) = issues.issue_list({}, d, slug="x", page_id=PID, build_cfg=CFG)
    assert i["id"] == "step:write" and i["action"]["label"] == "Try again"
    assert i["acceptable"] is False
    with pytest.raises(ValueError, match="Try again"):
        issues.accept_step(tmp_path / "dec", "x", "write", "fine by me")
    assert e["id"] in {x["id"] for x in open_exceptions(load_decisions(tmp_path / "dec", "x"))}


# ---------- (c) all accepted -> green without a rebuild ----------

def test_every_issue_accepted_turns_the_page_green_without_a_runner(dec):
    """PLANT (c): no runner exists here at all: the status is recomputed from the report and
    the decision log."""
    r = rep([item("readability", "accept_readability"), item("tone_voice", "edit_rule")])
    assert eff(r, [])["green"] is False and eff(r, [])["open"] == 2
    issues.accept_check(dec, "x", r, "readability", "reads fine for this audience", page_id=PID,
                        build_cfg=CFG, inputs_fp=FP)
    mid = eff(r, log(dec))
    assert mid["green"] is False and mid["open"] == 1
    issues.accept_check(dec, "x", r, "tone_voice", "the wording is on purpose", page_id=PID,
                        build_cfg=CFG, inputs_fp=FP)
    got = eff(r, log(dec))
    assert got["green"] and got["status"] == "auto_released" and got["how"] == "settled"
    assert [i["state"] for i in got["issues"]] == ["accepted", "accepted"]
    assert got["issues"][1]["accepted"]["reason"] == "the wording is on purpose"


def test_green_logs_one_ready_to_publish_card_and_closes_the_verdict(dec):
    r = rep([item("readability", "accept_readability")])
    v = append_decision(dec, "x", step="write", subject="run:write", action="exception",
                        exception_kind="release_blocked", reason="Not released: held", evidence={})
    issues.accept_check(dec, "x", r, "readability", "ok", page_id=PID, build_cfg=CFG, inputs_fp=FP)
    e = eff(r, log(dec))
    assert issues.settle(dec, "x", e) is True and issues.settle(dec, "x", e) is False  # idempotent
    kinds = [x["exception_kind"] for x in open_exceptions(log(dec))]
    assert kinds == ["ready_to_publish"] and v["id"] not in [x["id"] for x in open_exceptions(log(dec))]


def test_a_reason_is_required(dec):
    r = rep([item("readability", "accept_readability")])
    with pytest.raises(ValueError, match="reason"):
        issues.accept_check(dec, "x", r, "readability", "  ", page_id=PID, build_cfg=CFG)
    assert log(dec) == []                                   # nothing is written when refused


def test_a_missing_fact_accepted_as_a_gap_counts_like_the_build_counts_it(dec):
    r = rep(gaps=["price"], blocked_by="top_fact_gap")
    assert [i["id"] for i in eff(r, [])["issues"]] == ["fact:price"] and not eff(r, [])["green"]
    issues.accept_fact(dec, "x", "price", "we state no price on purpose")
    got = eff(r, log(dec))
    assert got["green"] and got["issues"][0]["accepted"]["reason"] == "we state no price on purpose"
    from pipeline.build.loop import accepted_gaps               # the build reads the same record
    assert [a["field"] for a in accepted_gaps(log(dec), "x", ["price"])] == ["price"]


def test_a_failed_step_accepted_with_a_reason_closes_its_card(dec):
    append_decision(dec, "x", step="write", subject="run:write", action="exception",
                    exception_kind="step_failed", reason="Images failed (exit 1): x",
                    evidence={"step": "images"})
    r = rep([item("readability", "accept_readability")])
    issues.accept_check(dec, "x", r, "readability", "ok", page_id=PID, build_cfg=CFG, inputs_fp=FP)
    assert eff(r, log(dec))["green"] is False                  # the step is still open
    issues.accept_step(dec, "x", "images", "no pictures needed for this page")
    got = eff(r, log(dec))
    assert got["green"] and {i["id"]: i["state"] for i in got["issues"]}["step:images"] == "accepted"


def test_an_open_step_issue_keeps_a_built_page_from_being_green(dec):
    append_decision(dec, "x", step="write", subject="run:write", action="exception",
                    exception_kind="step_failed", reason="Keywords failed", evidence={"step": "seo"})
    got = eff(rep(status="auto_released", blocked_by=None), log(dec))
    assert got["green"] is False and got["status"] == "exception"
    assert eff(rep(status="auto_released"), [])["green"] is True       # nothing open: as built


def test_nothing_is_green_when_the_block_is_not_an_issue(dec):
    """The build was blocked by something the issue list doesn't show (the fresh read
    disagrees): accepting the listed checks must not turn it green."""
    r = rep([item("readability", "accept_readability")], fresh_check={"agree": False})
    issues.accept_check(dec, "x", r, "readability", "ok", page_id=PID, build_cfg=CFG, inputs_fp=FP)
    assert eff(r, log(dec))["green"] is False
    assert eff(rep(), [])["green"] is False                    # no issue explains the block


# ---------- (d) a fact error can never be accepted ----------

@pytest.mark.parametrize("name", ["claims_cited", "facts_allowed", "numbers_in_facts",
                                  "no_unsupported"])
def test_a_fact_error_can_not_be_accepted_resolve_only(dec, name):
    """PLANT (d)."""
    r = rep([item(name)])
    with pytest.raises(ValueError, match="can't be accepted"):
        issues.accept_check(dec, "x", r, name, "I don't care", page_id=PID, build_cfg=CFG,
                            inputs_fp=FP)
    assert log(dec) == []
    assert eff(r, [])["issues"][0]["acceptable"] is False
    forged = {"id": "d_f", "at": "2026-12-07T11:00:00Z", "who": "user", "action": "accept",
              "subject": f"check:{name}", "reason": "forged",
              "evidence": {"check": name, "page": PID, "inputs": FP, "page_text": TXT}}
    got = eff(r, [forged])
    assert got["green"] is False and got["issues"][0]["state"] == "open"


def test_every_other_check_can_be_accepted():
    for n in CFG["check_fixes"]:
        assert (n in CFG["never_accept"]) == (not issues.never_accept(CFG).isdisjoint({n}))
    assert {"tone_voice", "readability", "keyword_fit", "headings"}.isdisjoint(CFG["never_accept"])


# ---------- (e) an accept holds only while the page is the same ----------

def _accepted(dec):
    r = rep([item("tone_voice", "edit_rule")])
    issues.accept_check(dec, "x", r, "tone_voice", "on purpose", page_id=PID, build_cfg=CFG,
                        inputs_fp=FP)
    assert eff(r, log(dec))["green"] is True
    return r


def test_plant_changed_page_text_reopens_the_issue(dec):
    """PLANT (e): a new build made other text: the accept is no longer for this page."""
    r = _accepted(dec)
    new = {**r, "page_text_fp": "sha256:text-B"}
    got = eff(new, log(dec))
    assert got["green"] is False and got["issues"][0]["state"] == "open"


def test_plant_changed_inputs_reopen_the_issue(dec):
    """PLANT (e): the facts or keywords changed after the accept."""
    r = _accepted(dec)
    got = eff(r, log(dec), fp="sha256:inputs-B")
    assert got["green"] is False and got["issues"][0]["state"] == "open"


def test_plant_a_later_user_decision_on_the_check_replaces_the_accept(dec):
    r = _accepted(dec)
    append_decision(dec, "x", step="write", subject="check:tone_voice", action="reopen",
                    who="user", reason="changed my mind", evidence={})
    assert eff(r, log(dec))["green"] is False


def test_an_accept_made_at_build_time_is_listed_and_reopens_when_inputs_change(dec):
    r = rep(accepted_checks=[{"name": "keyword_minimum", "decision_id": "d1", "reason": "ok"}])
    d = [{"id": "d1", "at": "2026-12-07T09:00:00Z", "who": "user", "action": "accept",
          "subject": "check:keyword_minimum", "reason": "ok",
          "evidence": {"check": "keyword_minimum", "page": PID, "inputs": FP}}]
    assert [i["state"] for i in issues.issue_list(r, d, slug="x", page_id=PID, inputs_fp=FP,
                                                  build_cfg=CFG)] == ["accepted"]
    stale = issues.issue_list(r, d, slug="x", page_id=PID, inputs_fp="sha256:inputs-B",
                              build_cfg=CFG)
    assert [i["state"] for i in stale] == ["open"] and stale[0]["action"]["button"] == "rebuild"


# ---------- the build honours the same accepts ----------

def test_the_build_honours_an_accept_of_any_check_but_a_fact_error():
    from pipeline.build.accepted import accepted_checks
    def acc(n):
        return {"id": f"d_{n}", "at": "2026-12-07T10:00:00Z", "who": "user", "action": "accept",
                "subject": f"check:{n}", "evidence": {"check": n, "page": PID, "inputs": FP}}
    got = accepted_checks([acc("tone_voice"), acc("claims_cited"), acc("headings")], PID, FP,
                          build_cfg=CFG)
    assert {a["name"] for a in got} == {"tone_voice", "headings"}


def test_an_accept_tied_to_the_page_text_is_kept_by_the_build_with_it():
    from pipeline.build.accepted import accepted_checks
    d = {"id": "d1", "at": "2026-12-07T10:00:00Z", "who": "user", "action": "accept",
         "subject": "check:tone_voice",
         "evidence": {"check": "tone_voice", "inputs": FP, "page_text": TXT, "page": PID}}
    (a,) = accepted_checks([d], PID, FP, build_cfg=CFG)
    assert a["page_text"] == TXT

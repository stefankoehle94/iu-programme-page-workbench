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
    never = issues.never_accept()
    assert never == {"claims_cited", "facts_allowed", "models_offered", "numbers_in_facts", "no_unsupported",
                     "external_framing", "same_facts_every_view", "no_risk_stats", "price_label"}
    assert never <= set(CFG["check_fixes"])
    assert {"tone_voice", "readability", "keyword_fit", "headings"}.isdisjoint(never)


def test_a_missing_or_broken_never_accept_list_falls_back_to_the_same_list(tmp_path):
    from pipeline.build.accepted import FACT_ERRORS, never_accept
    for body in (None, "never_accept: []", "x: [", "never_accept: oops", "never_accept: [1, 2]"):
        f = tmp_path / "s.yaml"
        if body is not None:
            f.write_text(body)
        assert never_accept(f if body is not None else tmp_path / "nope.yaml") == set(FACT_ERRORS)
    f.write_text("never_accept: [only_this]")
    assert never_accept(f) == {"only_this"}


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


# ---------- the Workbench reads the same answer (no rebuild, no runner) ----------

def _page_root(tmp_path, blocked_by="gates", open_checks=(), **extra):
    d = tmp_path / "data/pages/p"
    d.mkdir(parents=True)
    (d / "default.html").write_text("<html><body>p</body></html>")
    (d / "report.json").write_text(json.dumps({
        "status": "exception", "built_at": "2026-12-07T10:00:00+00:00", "kept_round": 1,
        "page_text_fp": TXT, "accept_inputs": None, "rounds": [{"score": {"total": 90}, "gates": []}],
        "decision": {"status": "exception", "reason": "held", "blocked_by": blocked_by,
                     "top_fact_gaps": []},
        "open_checks": list(open_checks), **extra}))
    return tmp_path


def _accept_in(root, name, reason="fine", **ev):
    from pipeline.build.accepted import inputs_fingerprint
    fp = inputs_fingerprint(root / "data/facts/p.json", root / "data/keywords/p.json")
    append_decision(root / "data/decisions", "p", step="write", subject=f"check:{name}",
                    action="accept", who="user", reason=reason,
                    evidence={"check": name, "page": "p__overview", "inputs": fp,
                              "page_text": TXT, **ev})


def test_the_programme_row_turns_released_when_every_issue_is_accepted(tmp_path):
    from app.pages_index import programme_rows
    root = _page_root(tmp_path, open_checks=[item("tone_voice", "edit_rule")])
    # the report's accept_inputs is the fingerprint of the (here missing) facts + keywords files
    from pipeline.build.accepted import inputs_fingerprint
    fp = inputs_fingerprint(root / "data/facts/p.json", root / "data/keywords/p.json")
    rp = root / "data/pages/p/report.json"
    rp.write_text(json.dumps({**json.loads(rp.read_text()), "accept_inputs": fp}))
    prog = [{"slug": "p", "name": "P"}]
    assert programme_rows(prog, root)[0]["status"] == "held back"
    _accept_in(root, "tone_voice")
    assert programme_rows(prog, root)[0]["status"] == "released"
    from app import page_picker
    assert page_picker.our_pages("p", root, None, [], None)[0]["status"] == "auto_released"


def test_plant_the_row_stays_held_back_for_an_accepted_fact_error(tmp_path):
    from app.pages_index import programme_rows
    root = _page_root(tmp_path, open_checks=[item("claims_cited")])
    _accept_in(root, "claims_cited", reason="forged")
    assert programme_rows([{"slug": "p", "name": "P"}], root)[0]["status"] == "held back"


# ---------- the page workspace shows the list and the Accept ----------

from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: E402,F401


def _workspace_report(root, checks):
    p = root / "data/pages" / SLUG / "report.json"
    r = json.loads(p.read_text())
    r["open_checks"] = checks
    r["decision"] = {**r["decision"], "blocked_by": "gates"}
    p.write_text(json.dumps(r))


def test_page_workspace_lists_issues_with_accept_and_no_accept_for_a_fact_error(root):  # noqa: F811
    _workspace_report(root, [item("tone_voice", "edit_rule"), item("claims_cited")])
    append_decision(root / "data/decisions", SLUG, step="write", subject="run:write",
                    action="exception", exception_kind="step_failed",
                    reason="Images failed (exit 1): bad", evidence={"step": "images"})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    t = _text(at)
    assert "3 open issues" in t and "Step · Images" in t
    assert "Tone &amp; voice" in t or "Tone & voice" in t
    assert "Every claim is backed" in t     # plain labels, no raw ids
    assert "Check · tone_voice" not in t                            # each issue once, no id list
    pops = [p.proto.popover.label for p in at.get("popover")]
    assert pops.count("Accept with a reason") == 2             # the step and tone_voice only
    assert "can't be accepted" in t                           # claims_cited: Resolve only
    assert "Try again" in [b.label for b in at.button]        # the step's Resolve


# ================= fix round 1 (2026-12-07 review) =================

def test_c1_an_accept_for_other_page_text_does_not_release_a_page_that_still_fails(tmp_path):
    """PLANT C1: accepted on text A; the rebuild made text B and the check still fails: the page
    is NOT released and the check is an open check again."""
    from tests.test_accepted_checks import _missing_keywords_map
    from tests.test_build_loop import FakeRunner as BuildRunner, run as build_run
    stale = [{"name": "keyword_minimum", "decision_id": "d1", "reason": "ok",
              "page_text": "sha256:text-A"}]
    r = build_run(BuildRunner(), tmp_path=tmp_path, keyword_map=_missing_keywords_map(),
                  accepted=stale)
    assert r["status"] == "exception"
    assert r["report"]["decision"]["blocked_by"] == "gates"
    assert "keyword_minimum" in {c["name"] for c in r["report"]["open_checks"]}
    assert r["report"]["accepted_checks"] == []


def test_c1_an_accept_for_this_page_text_still_releases(tmp_path):
    from tests.test_accepted_checks import _missing_keywords_map
    from tests.test_build_loop import FakeRunner as BuildRunner, run as build_run
    first = build_run(BuildRunner(), tmp_path=tmp_path, keyword_map=_missing_keywords_map(),
                      accepted=[{"name": "keyword_minimum", "decision_id": "d1", "reason": "ok"}])
    fp = first["report"]["page_text_fp"]
    again = build_run(BuildRunner(), tmp_path=tmp_path, keyword_map=_missing_keywords_map(),
                      accepted=[{"name": "keyword_minimum", "decision_id": "d1", "reason": "ok",
                                 "page_text": fp}])
    assert again["status"] == "auto_released"


def test_c1_a_released_report_with_a_stale_accept_is_not_green(dec):
    r = rep(status="auto_released", blocked_by=None,
            accepted_checks=[{"name": "tone_voice", "decision_id": "d1", "reason": "ok"}])
    d = [{"id": "d1", "at": "2026-12-07T09:00:00Z", "who": "user", "action": "accept",
          "subject": "check:tone_voice", "reason": "ok",
          "evidence": {"check": "tone_voice", "page": PID, "inputs": FP, "page_text": "sha256:old"}}]
    got = eff(r, d)
    assert got["green"] is False and got["status"] == "exception"
    ok = [{**d[0], "evidence": {**d[0]["evidence"], "page_text": TXT}}]
    assert eff(r, ok)["green"] is True


def test_i1_settle_is_idempotent_even_after_the_card_is_closed(dec):
    r = rep([item("readability", "accept_readability")])
    issues.accept_check(dec, "x", r, "readability", "ok", page_id=PID, build_cfg=CFG, inputs_fp=FP)
    e = eff(r, log(dec))
    assert issues.settle(dec, "x", e) is True
    assert [x["exception_kind"] for x in log(dec) if x["action"] == "exception"] == ["ready_to_publish"]
    card = open_exceptions(log(dec))[0]
    assert card["evidence"]["built_at"] == r["built_at"]
    append_decision(dec, "x", step="write", subject="run:write", action="resolve", who="user",
                    overrules=card["id"], reason="published", evidence={})
    assert issues.settle(dec, "x", eff(r, log(dec))) is False          # viewed again: no new card
    assert len([x for x in log(dec) if x.get("exception_kind") == "ready_to_publish"]) == 1


def test_i3_a_released_build_with_an_open_step_issue_makes_no_publish_card(tmp_path):
    report(tmp_path, "auto_released")
    out = go(tmp_path, FakeRunner({"seo": 2}))
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert kinds == ["step_failed"] and out["status"] == "exception"


def test_i4_every_open_fact_issue_has_a_working_action_in_the_page(root):  # noqa: F811
    p = root / "data/pages" / SLUG / "report.json"
    r = json.loads(p.read_text())
    r["decision"] = {**r["decision"], "blocked_by": "top_fact_gap", "top_fact_gaps": ["price", "state_recognition"]}
    p.write_text(json.dumps(r))
    append_decision(root / "data/decisions", SLUG, step="facts", subject="run:facts", action="exception",
                    exception_kind="missing_facts", reason="Missing facts before writing: Price",
                    evidence={"step": "facts", "fields": [
                        {"key": "price", "label": "Price", "authority": "iu", "question": "Price?"},
                        {"key": "state_recognition", "label": "Recognition", "authority": "external",
                         "question": "Recognised?"}]})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert at.get("form_submit_button")                               # price: the answer form
    keys = [b.key or "" for b in at.button]
    assert any(k.startswith("is-") and k.endswith("state_recognition") for k in keys)  # external: research again
    assert sum(k.endswith("price") for k in keys) == 0               # the answered-by-form fact: no second button


def test_m1_a_broken_decision_log_is_never_green(tmp_path):
    from app import issues_view
    root = _page_root(tmp_path, open_checks=[item("tone_voice", "edit_rule")])
    (root / "data/decisions").mkdir(parents=True)
    (root / "data/decisions/p.jsonl").write_text("{broken\n")
    assert issues_view.effective_for("p", root, json.loads((root / "data/pages/p/report.json").read_text())) is None


def test_m2_the_score_below_target_is_its_own_acceptable_issue(dec):
    r = rep([item("readability", "accept_readability")], rounds=[{"score": {"total": 70}, "gates": []}],
            kept_round=1)
    issues.accept_check(dec, "x", r, "readability", "ok", page_id=PID, build_cfg=CFG, inputs_fp=FP)
    e = issues.effective(r, log(dec), slug="x", page_id=PID, inputs_fp=FP, build_cfg=CFG,
                         target_score=80)
    assert e["green"] is False
    assert [(i["id"], i["state"], i["acceptable"]) for i in e["issues"]][-1] == \
        ("check:score_target", "open", True)
    issues.accept_check(dec, "x", r, "score_target", "70 is fine here", page_id=PID, build_cfg=CFG,
                        inputs_fp=FP)
    e = issues.effective(r, log(dec), slug="x", page_id=PID, inputs_fp=FP, build_cfg=CFG,
                         target_score=80)
    assert e["green"] is True


def test_m4_effective_for_works_for_any_page_id(tmp_path):
    from app import issues_view
    root = _page_root(tmp_path, open_checks=[item("tone_voice", "edit_rule")])
    r = json.loads((root / "data/pages/p/report.json").read_text())
    from pipeline.build.accepted import inputs_fingerprint
    fp = inputs_fingerprint(root / "data/facts/p.json", root / "data/keywords/p.json")
    r["accept_inputs"] = fp
    append_decision(root / "data/decisions", "p", step="write", subject="check:tone_voice",
                    action="accept", who="user", reason="ok",
                    evidence={"check": "tone_voice", "page": "p__study_model__vollzeit",
                              "inputs": fp, "page_text": TXT})
    assert issues_view.effective_for("p", root, r, page_id="p__study_model__vollzeit")["green"] is True
    assert issues_view.effective_for("p", root, r)["green"] is False        # another page's accept


def test_b2_a_check_that_does_not_apply_is_not_an_issue_unless_required():
    r = rep([item("external_framing", status="not_run"), item("faq_answer_first", status="not_run"),
             item("headings", status="not_run"), item("keyword_fit", status="not_run")])
    got = {i["name"]: i for i in eff(r, [])["issues"]}
    assert set(got) == {"headings", "keyword_fit"}               # only the required ones
    assert got["headings"]["acceptable"] is True
    r2 = rep([item("price_label", status="not_run")])
    assert eff(r2, [])["issues"][0]["acceptable"] is False       # required fact check: Resolve only


def test_b1_b3_the_badge_and_the_list_agree_and_each_issue_shows_once(root):  # noqa: F811
    p = root / "data/pages" / SLUG / "report.json"
    r = json.loads(p.read_text())
    r["status"] = r["decision"]["status"] = "auto_released"
    r["open_checks"] = [item("external_framing", status="not_run"),
                        item("faq_answer_first", status="not_run")]
    p.write_text(json.dumps(r))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    t = _text(at)
    assert "open issue" not in t and "Check · " not in t         # none of them is an issue


# ================= fix round 2 =================

def test_r2_1_a_fact_asked_in_the_feedback_also_holds_back_the_publish_card(tmp_path, monkeypatch):
    """PLANT: the build released the page, but a fact the user asked for stays unanswered (the
    feedback's missing-facts card): no publish card, the run is held, not stopped."""
    import pipeline.create as c
    report(tmp_path, "auto_released")

    def card(slug, d, asked, keep=()):
        e = c._exception(d, slug, "facts", "missing_facts", "Facts you asked for: Price",
                         {"step": "feedback", "fields": []}, keep=keep)
        return ((e["subject"], e["exception_kind"], e["reason"]),)
    monkeypatch.setattr(c, "_requested_card", card)
    out = go(tmp_path, FakeRunner())
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert kinds == ["missing_facts"] and out["held"] is True and out["stopped_at"] is None


def test_r2_2_a_held_back_release_never_reads_as_a_write_stop(tmp_path):
    report(tmp_path, "auto_released")
    out = go(tmp_path, FakeRunner({"seo": 2}))
    assert out["held"] is True and out["stopped_at"] is None
    from app import loop_view
    assert loop_view.stale_run({}, {"done": True, "stopped_at": out["stopped_at"]}) is None


def test_r2_3_without_a_built_at_an_older_card_does_not_cover_the_report(dec):
    r = {**rep([item("readability", "accept_readability")]), "built_at": None}
    old = append_decision(dec, "x", step="write", subject="run:write", action="exception",
                          exception_kind="ready_to_publish", reason="old build",
                          evidence={}, at="2026-12-07T08:00:00Z")
    append_decision(dec, "x", step="write", subject="run:write", action="resolve", who="user",
                    overrules=old["id"], reason="published", evidence={}, at="2026-12-07T08:05:00Z")
    issues.accept_check(dec, "x", r, "readability", "ok", page_id=PID, build_cfg=CFG, inputs_fp=FP)
    e = eff(r, log(dec))
    # the report file was written at 09:00, after the old card: the old card doesn't count
    assert issues.settle(dec, "x", e, report_mtime="2026-12-07T09:00:00Z") is True
    assert issues.settle(dec, "x", e, report_mtime="2026-12-07T09:00:00Z") is False
    assert len([d for d in log(dec) if d.get("exception_kind") == "ready_to_publish"]) == 2


def test_r2_4_a_ready_to_publish_card_shows_no_failure_sections():
    from app.exception_view import card_context, card_html
    e = {"id": "d1", "step": "write", "subject": "run:write", "action": "exception",
         "exception_kind": "ready_to_publish", "reason": "Every issue is resolved. Publish it?",
         "evidence": {}}
    h = card_html(card_context(e, "P", [], [], None, {}, [], ["Approve: ok", "Reject: no"]),
                  title=e["reason"])
    assert "Ways out" in h and "Approve" in h
    for gone in ("Why it didn't work", "What the agents tried", "all the pipeline recorded", "not recorded"):
        assert gone not in h
    stuck = {**e, "exception_kind": "release_blocked", "reason": "Not released"}
    assert "Why it didn't work" in card_html(card_context(stuck, "P", [], [], None, {}, []))

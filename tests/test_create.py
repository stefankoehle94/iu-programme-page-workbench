"""One "Create page" run (Stefan, 2026-12-02): research -> facts -> keywords -> write/checks ->
release decision. Stops only for exceptions; every outcome lands in the decision log."""
import json

import pytest

from pipeline.create import STEP_ORDER, create_page
from pipeline.decisions import load_decisions, open_exceptions

ALL_BUILT = {k: True for k in ("research", "facts", "seo", "write")}


class FakeRunner:
    """Returns (exit code, output) per step; records the order of calls."""

    def __init__(self, codes=None):
        self.codes, self.calls = codes or {}, []

    def __call__(self, step, args):
        self.calls.append(step)
        return self.codes.get(step, 0), f"{step} ok"


def report(tmp_path, status, reason="all checks passed (score 86)", **extra):
    """The report the (fake) build writes when its write step runs."""
    (tmp_path / "next_report.json").write_text(json.dumps({"status": status, "decision": {
        "status": status, "reason": reason}, **extra}), encoding="utf-8")


def go(tmp_path, runner, built=ALL_BUILT):
    def run(step, args):
        nxt = tmp_path / "next_report.json"
        if step == "write" and nxt.exists():
            d = tmp_path / "pages" / "x"
            d.mkdir(parents=True, exist_ok=True)
            (d / "report.json").write_text(nxt.read_text(encoding="utf-8"), encoding="utf-8")
        return runner(step, args)
    return create_page("x", runner=run, built=built, decisions_dir=tmp_path / "dec",
                       pages_dir=tmp_path / "pages")


def test_runs_all_steps_in_order(tmp_path):
    report(tmp_path, "auto_released")
    r = FakeRunner()
    go(tmp_path, r)
    assert r.calls == list(STEP_ORDER) == ["research", "facts", "images", "seo", "write"]


def test_released_page_waits_only_for_publish(tmp_path):
    report(tmp_path, "auto_released")
    out = go(tmp_path, FakeRunner())
    exc = open_exceptions(load_decisions(tmp_path / "dec", "x"))
    assert out["status"] == "ready_to_publish"
    assert [e["exception_kind"] for e in exc] == ["ready_to_publish"]


def test_build_exception_becomes_release_blocked(tmp_path):
    """PLANT: the build could not release (a required check not run) -> exception, no release."""
    report(tmp_path, "exception", "not run: keyword_fit (no keyword map for this page)")
    out = go(tmp_path, FakeRunner({"write": 1}))
    exc = open_exceptions(load_decisions(tmp_path / "dec", "x"))
    assert out["status"] == "exception"
    assert [e["exception_kind"] for e in exc] == ["release_blocked"]
    assert "keyword" in exc[0]["reason"]


@pytest.mark.parametrize("failing", ["research", "seo"])
def test_failed_step_is_an_issue_and_write_still_runs(tmp_path, failing):
    """PLANT (2026-12-07, was: stop): a step crashes -> an open step_failed issue, the run goes
    on to Write and the checks; the page is never released while the issue is open."""
    report(tmp_path, "auto_released")
    r = FakeRunner({failing: 2})
    out = go(tmp_path, r)
    assert r.calls[-1] == "write" and r.calls.index(failing) < r.calls.index("write")
    kinds = {e["exception_kind"]: e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))}
    assert kinds["step_failed"]["evidence"]["step"] == failing
    assert "ready_to_publish" not in kinds        # no publish card while an issue is open (I3)
    assert out["status"] == "exception" and out["stopped_at"] is None and out["held"] is True


def test_not_built_step_is_an_issue_not_a_pass(tmp_path):
    """PLANT: keywords not built -> an open 'not built' issue, never a silent pass (the run
    goes on to Write, 2026-12-07)."""
    report(tmp_path, "exception", "not run: keyword_fit")
    r = FakeRunner()
    out = go(tmp_path, r, built={**ALL_BUILT, "seo": False})
    assert "seo" not in r.calls and "write" in r.calls
    assert out["status"] == "exception"
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert "not_built" in kinds and "release_blocked" in kinds


def test_write_not_built_stops_with_one_card(tmp_path):
    """Nothing to write and check: the one stop that is left (plan item 6)."""
    r = FakeRunner()
    out = go(tmp_path, r, built={**ALL_BUILT, "write": False, "images": True})
    assert "write" not in r.calls and out["stopped_at"] == "write"
    assert [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))] \
        == ["not_built"]


def test_facts_partial_failure_continues(tmp_path):
    """facts exit 1 = some sources failed but facts exist: logged, the run goes on."""
    report(tmp_path, "auto_released")
    r = FakeRunner({"facts": 1})
    go(tmp_path, r)
    assert r.calls == list(STEP_ORDER)


def test_missing_report_after_build_is_an_exception(tmp_path):
    out = go(tmp_path, FakeRunner())
    assert out["status"] == "exception"


def test_rerun_does_not_duplicate_open_exception(tmp_path):
    report(tmp_path, "exception", "not run: keyword_fit")
    go(tmp_path, FakeRunner({"write": 1}))
    go(tmp_path, FakeRunner({"write": 1}))
    assert len(open_exceptions(load_decisions(tmp_path / "dec", "x"))) == 1


def test_new_release_closes_old_blocked_exception(tmp_path):
    report(tmp_path, "exception", "not run: keyword_fit")
    go(tmp_path, FakeRunner({"write": 1}))
    report(tmp_path, "auto_released")
    go(tmp_path, FakeRunner())
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert kinds == ["ready_to_publish"]


def test_gates_still_failing_after_max_rounds_is_hard_fail(tmp_path):
    """Page builder mapping: the loop gave up (here: 2 rounds without progress, 2026-12-03)
    and the kept round still has failed gates."""
    report(tmp_path, "exception", "no pass after 3 rounds", kept_round=3,
           rounds=[{"round": i, "failed": ["du"]} for i in (1, 2, 3)],
           stopped="no progress in 2 rounds after round 1")
    go(tmp_path, FakeRunner({"write": 1}))
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert kinds == ["hard_fail_3x"]


def test_stale_report_from_last_run_is_never_released(tmp_path):
    """PLANT (review 2026-12-02): build exits 1 before writing a report; the old auto_released
    report.json from the last run must not become a false ready_to_publish."""
    report(tmp_path, "auto_released")
    go(tmp_path, FakeRunner())                       # last run: released, report on disk
    (tmp_path / "next_report.json").unlink()        # this run's build writes nothing

    class NoReport(FakeRunner):
        def __call__(self, step, args):
            super().__call__(step, args)
            return (1, "FAILED: ValueError: bad input") if step == "write" else (0, "ok")

    out = go(tmp_path, NoReport())
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert out["status"] == "exception" and "ready_to_publish" not in kinds


def test_plant_stopped_for_another_reason_with_rounds_left_is_release_blocked(tmp_path):
    report(tmp_path, "exception", "not run: keyword_fit", kept_round=1,
           rounds=[{"round": 1, "failed": ["du"]}], stopped="rounds ran out (1)")
    go(tmp_path, FakeRunner({"write": 1}))
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert kinds == ["release_blocked"]


def test_release_closes_old_hard_fail(tmp_path):
    """hard_fail_3x is a run outcome: a later release closes it."""
    test_gates_still_failing_after_max_rounds_is_hard_fail(tmp_path)
    report(tmp_path, "auto_released")
    go(tmp_path, FakeRunner())
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert kinds == ["ready_to_publish"]


def test_same_exception_again_still_closes_other_stale_ones(tmp_path):
    """An old not_built stays open only if it is this run's outcome."""
    go(tmp_path, FakeRunner(), built={**ALL_BUILT, "seo": False})          # not_built
    report(tmp_path, "exception", "not run: keyword_fit")
    go(tmp_path, FakeRunner({"write": 1}))                                 # release_blocked
    # an older run outcome still open next to it (e.g. written before the closing existed)
    from pipeline.decisions import append_decision
    append_decision(tmp_path / "dec", "x", step="seo", subject="run:seo", action="exception",
                    exception_kind="not_built", reason="old", evidence={})
    go(tmp_path, FakeRunner({"write": 1}))                                 # same blocked again
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert kinds == ["release_blocked"]


def test_facts_and_keyword_exceptions_survive_a_run(tmp_path):
    """Create closes only its own run outcomes, never a top_fact_gap or budget_cap."""
    from pipeline.decisions import append_decision
    append_decision(tmp_path / "dec", "x", step="facts", subject="price", action="exception",
                    exception_kind="top_fact_gap", reason="no price", evidence={})
    report(tmp_path, "auto_released")
    go(tmp_path, FakeRunner())
    kinds = sorted(e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x")))
    assert kinds == ["ready_to_publish", "top_fact_gap"]


def test_main_exit_code_zero_for_clean_stop(monkeypatch, tmp_path):
    """A stop for an exception is the run working as designed: exit 0. Only a crash is non-zero."""
    import pipeline.create as c
    monkeypatch.setattr(c, "create_page", lambda slug, log, **kw: {"status": "exception",
                                                             "stopped_at": "write", "outputs": {}})
    assert c.main("x") == 0


# ---- Phase 10: one command for every programme (approved 2026-12-02) ----

def test_images_step_runs_between_facts_and_keywords(tmp_path):
    report(tmp_path, "auto_released")
    r = FakeRunner()
    create_page("x", runner=r, built={**ALL_BUILT, "images": True},
                decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages")
    assert r.calls == ["research", "facts", "images", "seo", "write"]


def test_image_problems_are_an_issue_and_write_runs(tmp_path):
    """PLANT: the selector reports image problems (exit 1) -> an open step_failed issue for
    images; Write and the checks still run (2026-12-07)."""
    report(tmp_path, "exception", "not run: images_logged")
    r = FakeRunner({"images": 1})
    out = go(tmp_path, r, built={**ALL_BUILT, "images": True})
    assert "write" in r.calls and out["stopped_at"] == "write"
    steps = [(e["exception_kind"], e["evidence"].get("step"))
             for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert ("step_failed", "images") in steps


def test_keyword_volume_flags_reach_the_keyword_step():
    from pipeline.create import step_args
    assert step_args("seo", "x") == ["-m", "pipeline.keywords", "x"]
    assert step_args("seo", "x", volume="live", approve_usd=2.5) == [
        "-m", "pipeline.keywords", "x", "--volume", "live", "--approve-usd", "2.5"]


def test_create_all_runs_every_programme_and_goes_on_after_an_exception(tmp_path):
    from pipeline.create import create_all
    calls = []

    def fake_create(slug, **kw):
        calls.append(slug)
        return ({"status": "exception", "stopped_at": "write", "outputs": {}} if slug == "b"
                else {"status": "ready_to_publish", "stopped_at": None, "outputs": {}})

    summary = create_all(["a", "b", "c"], create=fake_create, runs_dir=tmp_path,
                         decisions_dir=tmp_path / "dec")
    assert calls == ["a", "b", "c"]
    assert [p["status"] for p in summary["programmes"]] == ["ready_to_publish", "exception",
                                                           "ready_to_publish"]
    files = list(tmp_path.glob("create-all_*.json"))
    assert len(files) == 1 and json.loads(files[0].read_text())["programmes"][1]["slug"] == "b"


def test_create_all_survives_a_crash_in_one_programme(tmp_path):
    """PLANT: one programme raises (e.g. no Claude login) -> recorded, others still run."""
    from pipeline.create import create_all

    def fake_create(slug, **kw):
        if slug == "a":
            raise RuntimeError("claude login missing")
        return {"status": "ready_to_publish", "stopped_at": None, "outputs": {}}

    s = create_all(["a", "b"], create=fake_create, runs_dir=tmp_path, decisions_dir=tmp_path / "d")
    assert s["programmes"][0]["status"] == "crashed" and "login" in s["programmes"][0]["error"]
    assert s["programmes"][1]["status"] == "ready_to_publish"


def test_all_slugs_come_from_programmes_yaml():
    import yaml
    from pathlib import Path
    from pipeline.create import programme_slugs
    cfg = yaml.safe_load((Path(__file__).parent.parent / "config" / "programmes.yaml")
                         .read_text(encoding="utf-8"))
    assert programme_slugs() == [p["slug"] for p in cfg["programmes"]]


def test_research_reuses_snapshots_unless_refresh():
    from pipeline.create import step_args
    assert step_args("research", "x")[-1] == "--reuse"
    assert "--reuse" not in step_args("research", "x", refresh=True)


def test_crashed_programme_lands_in_the_exception_inbox(tmp_path):
    from pipeline.create import create_all

    def fake_create(slug, **kw):
        raise RuntimeError("claude login missing")

    s = create_all(["a"], create=fake_create, runs_dir=tmp_path, decisions_dir=tmp_path / "d")
    exc = open_exceptions(load_decisions(tmp_path / "d", "a"))
    assert [e["exception_kind"] for e in exc] == ["step_failed"]
    assert s["programmes"][0]["open_exceptions"] == ["step_failed"]


def test_two_summaries_in_the_same_second_do_not_overwrite(tmp_path):
    from pipeline.create import create_all
    ok = lambda slug, **kw: {"status": "ready_to_publish", "stopped_at": None, "outputs": {}}
    create_all(["a"], create=ok, runs_dir=tmp_path, decisions_dir=tmp_path / "d")
    create_all(["a"], create=ok, runs_dir=tmp_path, decisions_dir=tmp_path / "d")
    assert len(list(tmp_path.glob("create-all_*.json"))) == 2


def test_images_step_uses_the_selectors_per_programme_form():
    from pipeline.create import step_args
    assert step_args("images", "x") == ["-m", "pipeline.images.select", "x"]

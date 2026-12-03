"""The user's plan (2026-12-03), item 3: a missing fact goes to Facts research, not to the user.
Create page asks pipeline.research.research(slug, fields) for the fact fields the stop card
routes to facts_research; if a fact is found, the write step runs once more. not_found stays
a gap (no new card); needs_hand_save / needs_approval are the user's (a source approval)."""
import json

from pipeline.decisions import load_decisions, open_exceptions
from tests.test_create import ALL_BUILT, FakeRunner, report
from pipeline.create import create_page

CARD = {"title": "Not released", "stopped": "x", "rounds": [], "action": {"label": "x", "button": "upload_source"},
        "routes": {"top_facts": "facts_research", "tone_voice": "reviser"}}


def go(tmp_path, runner, research, reports):
    """reports: the report each write run produces, in order."""
    queue = list(reports)

    def run(step, args):
        if step == "write" and queue:
            d = tmp_path / "pages" / "x"
            d.mkdir(parents=True, exist_ok=True)
            (d / "report.json").write_text(json.dumps(queue.pop(0)), encoding="utf-8")
        return runner(step, args)
    return create_page("x", runner=run, built=ALL_BUILT, decisions_dir=tmp_path / "dec",
                       pages_dir=tmp_path / "pages", research_fn=research)


def blocked(gaps=("price",)):
    return {"status": "exception", "decision": {"status": "exception", "reason": "top facts are gaps",
                                                 "top_fact_gaps": list(gaps)},
            "rounds": [{"round": 1, "failed": []}], "stop_card": CARD}


RELEASED = {"status": "auto_released", "decision": {"status": "auto_released", "reason": "ok"}}


def test_found_fact_reruns_write_once_and_releases(tmp_path):
    asked = []

    def research(slug, fields):
        asked.append((slug, fields))
        return {"price": {"status": "found", "fact_ids": ["f1"]}}
    runner = FakeRunner()
    out = go(tmp_path, runner, research, [blocked(), RELEASED])
    assert asked == [("x", ["price"])]
    assert runner.calls.count("write") == 2 and out["status"] == "ready_to_publish"


def test_not_found_stays_a_gap_and_writes_no_second_time(tmp_path):
    runner = FakeRunner({"write": 1})
    out = go(tmp_path, runner, lambda s, f: {"price": {"status": "not_found", "reason": "none"}},
             [blocked()])
    assert runner.calls.count("write") == 1 and out["status"] == "exception"
    ex = open_exceptions(load_decisions(tmp_path / "dec", "x"))[0]
    assert ex["evidence"]["research"]["price"]["status"] == "not_found"


def test_plant_needs_approval_goes_to_the_user_card(tmp_path):
    out = go(tmp_path, FakeRunner({"write": 1}),
             lambda s, f: {"price": {"status": "needs_approval", "reason": "no allowed host"}},
             [blocked()])
    ex = open_exceptions(load_decisions(tmp_path / "dec", "x"))[0]
    assert ex["evidence"]["research_needs_user"] == [{"field": "price", "status": "needs_approval",
                                                      "reason": "no allowed host"}]


def test_plant_research_error_is_reported_never_a_gap(tmp_path):
    def boom(slug, fields):
        raise RuntimeError("facts step failed (exit 2)")
    out = go(tmp_path, FakeRunner({"write": 1}), boom, [blocked()])
    ex = open_exceptions(load_decisions(tmp_path / "dec", "x"))[0]
    assert "facts step failed" in ex["evidence"]["research_error"]


def test_no_fact_route_means_no_research(tmp_path):
    asked = []
    rep = blocked()
    rep["stop_card"] = {**CARD, "routes": {"tone_voice": "reviser"}}
    go(tmp_path, FakeRunner({"write": 1}), lambda s, f: asked.append(f) or {}, [rep])
    assert asked == []


def test_without_a_hook_nothing_is_researched(tmp_path):
    report(tmp_path, "exception", "top facts are gaps", stop_card=CARD)
    from tests.test_create import go as plain_go
    out = plain_go(tmp_path, FakeRunner({"write": 1}))
    assert out["status"] == "exception"

"""Readability below target gets reviser rounds by itself (the user, 2026-12-02: "The readability
failed why are you not fixing it on your own"). Cause found: a round that passed every gate and
the total score was released, or stopped as "no progress", without looking at readability.
Readability stays a score (not a gate), but a page below the target keeps getting reviser rounds
until the target is met or the rounds run out; then the report says what was tried."""
import pytest

from pipeline.build import loop
from pipeline.checks.text import load_rules
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run

# below the target (50, the user 2026-12-07) even with the best sentence splitting: out of reach
HARD = ("Die Studienorganisationsflexibilität ermöglicht individualisierte "
        "Lernzeitgestaltungsmöglichkeiten, sodass berufstätige Studierende Berufsverpflichtungen "
        "und Studienanforderungen miteinander vereinbarungsfähig halten.")
TARGET = load_rules()["readability"]["target_min"]


# long sentences of short words: below target but reachable by splitting sentences
LONG = "Du lernst " + " ".join(["Themen, Fragen, Methoden und Ideen"] * 40) + " in Ruhe."


def long_output():
    out = fx.good_writer_output()
    s = next(s for sec in out["sections"] for s in sec["sentences"] if s["type"] == "framing")
    s["text"] = LONG
    return out


def hard_output():
    out = fx.good_writer_output()
    s = next(s for sec in out["sections"] for s in sec["sentences"] if s["type"] == "framing")
    s["text"] = HARD
    return out


@pytest.fixture(autouse=True)
def no_weak_sections(monkeypatch):
    """Isolate readability: no section counts as weak, so only readability can ask for a round."""
    monkeypatch.setattr(loop, "weak_sections", lambda *a, **k: [])


def _prose(rnd):
    return rnd["readability"]["prose_score"]


def test_plant_low_readability_alone_gets_a_reviser_round(tmp_path):
    runner = FakeRunner(writer_outputs=[hard_output()])      # reviser: the good, easy output
    result = run(runner, tmp_path=tmp_path)
    rounds = result["report"]["rounds"]
    assert rounds[0]["failed"] == [] and _prose(rounds[0]) < TARGET   # passes gates, reads hard
    assert runner.count("reviser") == 1
    assert result["status"] == "auto_released" and result["report"]["passed_round"] == 2
    assert _prose(rounds[1]) >= TARGET


def test_the_reviser_is_told_to_fix_readability(tmp_path):
    runner = FakeRunner(writer_outputs=[hard_output()])
    run(runner, tmp_path=tmp_path)
    import json
    sent = json.loads(next(c for c in runner.calls if c["role"] == "reviser")["user"])
    read = sent["failures"]["readability"]
    assert read["below_target"] is True and read["hardest"]
    assert any(i["name"] == "readability" for i in sent["failures"]["diagnosis"])


def test_rounds_continue_while_readability_improves_too_slowly(tmp_path):
    """No early "no progress" stop while readability is below target and reachable: rounds
    run out first."""
    runner = FakeRunner(writer_outputs=[long_output()], reviser_outputs=[long_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    assert len(result["report"]["rounds"]) == 3
    assert "readability_out_of_reach" not in result["report"]


def test_plant_out_of_reach_readability_stops_after_one_try_and_reports_numbers(tmp_path):
    """Control 2026-12-03: long subject words that shorter sentences can't fix → one reviser
    try, then the numbers are reported instead of looping."""
    runner = FakeRunner(writer_outputs=[hard_output()], reviser_outputs=[hard_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    assert len(result["report"]["rounds"]) == 2
    reach = result["report"]["readability_out_of_reach"]
    assert reach["asl_needed"] < reach["min_asl"] and reach["asw"] > 1.9


def test_when_rounds_run_out_the_report_says_what_was_tried(tmp_path):
    runner = FakeRunner(writer_outputs=[hard_output()], reviser_outputs=[hard_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=2)
    unmet = result["report"]["readability_unmet"]
    assert unmet["target"] == TARGET and unmet["score"] < TARGET
    assert [r["score"] for r in unmet["tried"]] == [_prose(r) for r in result["report"]["rounds"]]


def test_a_readable_page_is_released_in_round_one(tmp_path):
    runner = FakeRunner()
    result = run(runner, tmp_path=tmp_path)
    assert runner.count("reviser") == 0 and result["report"]["passed_round"] == 1
    assert "readability_unmet" not in result["report"]

"""The user (via Control, 2026-12-03): "build in evals to recheck everything and run loops
until its release worthy without inventing anything", round cap "6 rounds".
Part 1: release-worthy written down once; the loop runs until then, stops after 2 rounds
without progress, caps at 6, keeps the best round, and never builds on an invented claim."""
import json

import yaml

from pipeline.build.inputs import load_build_config
from pipeline.build.loop import round_rank
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import BAD_NUMBER, FakeRunner, run, with_sentence, failed

CFG = load_build_config()
SETTINGS = yaml.safe_load(open("config/settings.yaml", encoding="utf-8"))
ADMISSION = "Du kannst mit Abitur oder Fachabitur starten."


def test_release_worthy_is_written_down_once():
    rw = CFG["release_worthy"]
    assert rw["gates"] == "all" and rw["score"] == "target"
    assert rw["top_facts"] == "present_or_accepted_gap"
    assert set(rw["nothing_invented"]) >= {"claims_cited", "facts_allowed", "numbers_in_facts",
                                           "no_unsupported"}


def test_round_cap_and_no_progress_stop_in_config():
    assert SETTINGS["max_rounds"] == 6
    assert CFG["loop"]["stop_after_no_progress"] == 2


def test_plant_no_progress_stops_after_two_more_rounds(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = run(runner, tmp_path=tmp_path, max_rounds=6)
    assert len(result["report"]["rounds"]) == 3          # round 1, then 2 without progress
    assert result["status"] == "exception"
    assert "no progress" in result["report"]["stopped"]


def test_progress_keeps_the_loop_going(tmp_path):
    two = with_sentence(BAD_NUMBER, ADMISSION, fact_ids=[])          # two failed gates
    runner = FakeRunner(writer_outputs=[two], reviser_outputs=[BAD_NUMBER, fx.good_writer_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=6)
    assert result["status"] == "auto_released" and len(result["report"]["rounds"]) == 3


def test_invented_claims_rank_worst():
    invented = round_rank(failed=["numbers_in_facts"], not_run=[], kw_missing=0, total=95,
                          invented_gates=CFG["release_worthy"]["nothing_invented"])
    clumsy = round_rank(failed=["tone_voice", "headings"], not_run=[], kw_missing=0, total=70,
                        invented_gates=CFG["release_worthy"]["nothing_invented"])
    assert clumsy < invented


def test_plant_a_rewrite_that_invents_is_rejected_and_the_next_round_starts_from_the_best(tmp_path):
    r1 = {**fx.good_writer_output(), "title": "Runde A Testprogramm studieren"}
    r2 = {**BAD_NUMBER, "title": "Runde B Testprogramm studieren"}               # invents a number
    runner = FakeRunner(writer_outputs=[r1], reviser_outputs=[r2, r1],
                        verdicts=[{3: "partly"}, {}, {}])                         # r1 needs a fix
    result = run(runner, tmp_path=tmp_path, max_rounds=6)
    rounds = result["report"]["rounds"]
    assert "numbers_in_facts" in failed(rounds[1]) and rounds[1]["rejected"]
    second_reviser = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][1]
    assert second_reviser["page"]["title"].startswith("Runde A")

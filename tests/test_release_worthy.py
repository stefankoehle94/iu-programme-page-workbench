"""The user (via Control, 2026-12-03): "build in evals to recheck everything and run loops
until its release worthy without inventing anything", round cap "6 rounds".
Part 1: release-worthy written down once; the loop runs until then, stops when the same
failures come back after another approach, caps at max_rounds (10 since 2026-12-06), keeps the
best round, and never builds on an invented claim (a hard gate: the patch is reverted)."""
import json

import yaml

from pipeline.build.inputs import load_build_config
from pipeline.build import fix_loop
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import BAD_NUMBER, FakeRunner, run, with_sentence, failed

CFG = load_build_config()
SETTINGS = yaml.safe_load(open("config/settings.yaml", encoding="utf-8"))
ADMISSION = "Du kannst mit Abitur oder Fachabitur starten."


def test_release_worthy_is_written_down_once():
    rw = CFG["release_worthy"]
    assert rw["gates"] == "all" and rw["score"] == "target"
    assert rw["top_facts"] == "present_or_accepted_gap"
    for gate in ("claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported"):
        assert fix_loop.tier(gate, CFG) == "hard_gate"      # an invented claim is never kept


def test_round_cap_and_priority_order_in_config():
    assert SETTINGS["max_rounds"] == 10
    assert CFG["loop"]["tiers"] == ["hard_gate", "facts", "style_guide", "seo"]


def test_plant_no_progress_stops_after_another_approach_was_tried(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = run(runner, tmp_path=tmp_path, max_rounds=10)
    assert len(result["report"]["rounds"]) == 3          # round 1, the same failures twice
    assert runner.count("reviser") == 2
    assert result["status"] == "exception"
    assert "no progress" in result["report"]["stopped"]


def test_progress_keeps_the_loop_going(tmp_path):
    two = with_sentence(BAD_NUMBER, ADMISSION, fact_ids=[])          # two failed gates
    runner = FakeRunner(writer_outputs=[two], reviser_outputs=[BAD_NUMBER, fx.good_writer_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=6)
    assert result["status"] == "auto_released" and len(result["report"]["rounds"]) == 3


def test_invented_claims_outrank_clumsy_wording():
    assert fix_loop.rank("numbers_in_facts", CFG) < fix_loop.rank("tone_voice", CFG) \
        < fix_loop.rank("keyword_fit", CFG)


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

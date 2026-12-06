"""Control, first real Rebuild (2026-12-03): rounds 2 and 3 were identical because a rejected
round revised the best page again with the same prompt, and the LLM cache returned the same
answer. A retry must differ: the attempt number and why the last attempt was rejected are in
the reviser's payload (and so in the cache key)."""
import json

from pipeline.build.inputs import load_build_config
from pipeline.llm import cached_runner
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import BAD_NUMBER, FakeRunner, run


def reviser_payloads(runner):
    return [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"]


def test_every_reviser_payload_names_its_attempt(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    run(runner, tmp_path=tmp_path, max_rounds=4)
    assert [p["attempt"] for p in reviser_payloads(runner)] == [2, 3]


def test_plant_rejected_round_then_retry_makes_a_new_model_call(tmp_path):
    good = {**fx.good_writer_output(), "title": "Runde A Testprogramm studieren"}
    bad = {**BAD_NUMBER, "title": "Runde B Testprogramm studieren"}          # invents a number
    inner = FakeRunner(writer_outputs=[good], reviser_outputs=[bad, bad, bad],
                       verdicts=[{3: "partly"}])                             # good needs a fix
    calls = []

    def counting(**kw):
        calls.append(kw["model"])
        return inner(**kw)
    result = run(cached_runner(counting, tmp_path / "cache"), tmp_path=tmp_path, max_rounds=3)
    rounds = result["report"]["rounds"]
    assert rounds[1]["rejected"]
    payloads = reviser_payloads(inner)
    assert payloads[1]["page"] == payloads[0]["page"]                         # revises the best
    assert payloads[1] != payloads[0]                                         # but differs
    assert payloads[1]["rejected_attempt"]["round"] == 2
    assert "numbers_in_facts" in json.dumps(payloads[1]["rejected_attempt"])
    assert inner.count("reviser") == 2                                        # no cache hit


def test_laut_publisher_frames_an_outside_fact():
    """'Laut Bundesagentur für Arbeit …' names the outside source: framed (Q1, style guide 6a)."""
    ext = load_build_config()["external_framing"]["require_any"]
    for field in ("career_fields", "next_degree", "public_funding"):
        assert "laut" in [w.lower() for w in ext[field]], field


def test_framing_is_not_invention():
    """external_framing / price_label are wording rules: a round failing them is revised,
    never rejected as inventing a claim."""
    # framing and labels are hard gates too (a wrong label is reverted), but are wording rules
    cfg = load_build_config()
    from pipeline.build import fix_loop
    assert fix_loop.tier("external_framing", cfg) == "hard_gate"
    assert "nothing_invented" not in cfg["release_worthy"]

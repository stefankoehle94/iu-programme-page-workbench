"""The user's plan (2026-12-03), item 6: before release, a separate judge call (Opus, a new
context) reads the finished page from scratch and must agree. It sees no earlier verdict,
no failure list and no round history."""
import json

from tests.test_build_loop import FakeRunner, run


def judge_calls(runner):
    return [c for c in runner.calls if c["role"] == "judge"]


def test_release_needs_a_fresh_check_that_agrees(tmp_path):
    runner = FakeRunner()
    result = run(runner, tmp_path=tmp_path)
    assert result["status"] == "auto_released"
    calls = judge_calls(runner)
    assert len(calls) == 2                                    # round 1 judge + fresh check
    fresh = calls[-1]
    assert "fresh" in fresh["system"].lower()
    payload = json.loads(fresh["user"])
    assert payload.get("fresh_check") is True
    assert "failures" not in payload and "verdicts" not in payload and "rounds" not in payload
    assert result["report"]["fresh_check"]["agree"] is True


def test_plant_fresh_check_disagrees_then_the_reviser_fixes_it(tmp_path):
    # judge calls: round 1 (ok), fresh (s3 unsupported), round 2 (ok), fresh (ok)
    runner = FakeRunner(verdicts=[{}, {3: "unsupported"}, {}, {}])
    result = run(runner, tmp_path=tmp_path, max_rounds=6)
    assert result["status"] == "auto_released"
    assert len(result["report"]["rounds"]) == 2
    first_fresh = result["report"]["fresh_checks"][0]
    assert first_fresh["agree"] is False and any("s3" in f for f in first_fresh["findings"])
    reviser = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]
    assert any("s3" in f for f in reviser["failures"]["fresh_check"])


def test_plant_fresh_check_never_agrees_means_no_release(tmp_path):
    runner = FakeRunner(verdicts=[{}, {3: "unsupported"}])   # every fresh check after round 1 says no
    result = run(runner, tmp_path=tmp_path, max_rounds=2)
    assert result["status"] == "exception"
    assert "fresh check" in result["report"]["decision"]["reason"]

"""Workbench live progress line (the user approved, relayed by iu13 2026-12-03): the loop writes
data/pages/<slug>/progress.json at the start of each round (atomic), and {"done": true} at
the end. Shape: {round, max_rounds, agent, fixing, open, at}; after each check and each patch the
same line again with check_event and checks (check -> running / passed / failed / reverted)."""
import json

from pipeline.build import command
from tests.test_build_command import root  # noqa: F401  (fixture)
from tests.test_build_loop import BAD_NUMBER, FakeRunner, run


def test_loop_reports_each_round_start(tmp_path):
    seen = []
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    run(runner, tmp_path=tmp_path, max_rounds=6, on_round=seen.append)
    starts = [s for s in seen if "check_event" not in s]     # per-check events: tests/test_loop_conflicts.py
    assert [s["round"] for s in starts] == [1, 2, 3]
    first, second = starts[0], starts[1]
    assert first == {"round": 1, "max_rounds": 6, "agent": "writer", "fixing": [], "open": None}
    assert second["agent"] == "reviser" and "numbers_in_facts" in second["fixing"]
    assert second["open"] >= 1


def test_write_progress_is_atomic_and_leaves_no_tmp(tmp_path):
    path = tmp_path / "progress.json"
    command.write_progress(path, {"round": 1})
    data = json.loads(path.read_text())
    assert data["round"] == 1 and data["at"]
    assert [p.name for p in tmp_path.iterdir()] == ["progress.json"]


def test_build_command_writes_progress_and_marks_done(root):  # noqa: F811
    seen = []
    orig = command.write_progress

    def spy(path, data):
        seen.append(dict(data))
        orig(path, data)
    command.write_progress = spy
    try:
        command.build("testprogramm", FakeRunner(), root=root)
    finally:
        command.write_progress = orig
    assert seen[0]["round"] == 1 and seen[0]["agent"] == "writer"
    final = json.loads((root / "data/pages/testprogramm/progress.json").read_text())
    assert final["done"] is True and final["status"] in ("auto_released", "exception")


def test_progress_file_names_the_step_running_now(root):  # noqa: F811
    seen = []
    orig = command.write_progress

    def spy(path, data):
        seen.append(dict(data))
        orig(path, data)
    command.write_progress = spy
    try:
        command.build("testprogramm", FakeRunner(), root=root)
    finally:
        command.write_progress = orig
    steps = [s.get("step") for s in seen if not s.get("done")]
    steps = [x for i, x in enumerate(steps) if i == 0 or x != steps[i - 1]]    # one line per check event
    assert steps[:4] == ["write", "checks", "decide", "fresh_check"]
    assert all(s.get("round") == 1 for s in seen if s.get("step") in ("write", "checks", "decide"))
    # never an old round's line with the next step: a revise step comes with its own round
    assert all(s["round"] >= 2 for s in seen if s.get("step") == "revise")

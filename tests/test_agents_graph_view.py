"""How it works, pictures 1 and 2 (the user 2026-12-04: "Yes, build it"): drawn from code and
config, never by hand. Picture 1: the create steps in order, each with its "good enough?" gate.
Picture 2: the build loop's own steps and moves. The running step is marked."""
import re
from pathlib import Path

import yaml

from app import loop_view
from pipeline import create

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = yaml.safe_load((ROOT / "config/settings.yaml").read_text(encoding="utf-8"))


def test_running_step_comes_from_progress_json():
    assert loop_view.running_step({"round": 2, "agent": "reviser", "step": "checks"}) == "checks"
    assert loop_view.running_step({"done": True, "status": "exception", "step": "decide"}) is None
    assert loop_view.running_step({"round": 1, "agent": "writer"}) == "write"     # older file
    assert loop_view.running_step({"round": 3, "agent": "reviser"}) == "revise"
    assert loop_view.running_step(None) is None
    assert loop_view.running_step({"round": 1, "step": "nonsense"}) is None
    assert loop_view.running_step({"round": 1, "agent": "reviser", "step": "write"}) == "revise"


def _edges(dot):
    """(from, to) as the arrow points: an edge drawn with dir=back points the other way."""
    out = set()
    for a, b, attrs in re.findall(r'"([^"]+)" -> "([^"]+)"(?: \[([^\]]*)\])?', dot):
        out.add((b, a) if "dir=back" in attrs else (a, b))
    return out


def _line(dot, node):
    return next(x for x in dot.splitlines() if x.strip().startswith(f'"{node}" ['))


# ---------- picture 1: the whole pipeline ----------

def test_overview_runs_the_create_steps_in_their_order():
    dot = loop_view.overview_dot(None)
    order = ["define", *[f"step:{s}" for s in create.STEP_ORDER], "publish"]
    for a, b in zip(order, order[1:]):
        assert (a, b) in _edges(dot), (a, b)
    for s in create.STEP_ORDER:
        assert create.STEP_LABEL[s] in _line(dot, f"step:{s}") or s == "write"
    assert "Build loop" in _line(dot, "step:write")


def test_each_step_before_write_shows_its_gate_and_tries():
    dot = loop_view.overview_dot(None)
    for step, n in SETTINGS["step_gates"]["tries"].items():
        line = _line(dot, f"step:{step}")
        assert SETTINGS["step_gates"]["labels"][step] in line, step
        assert (f"{n} re-run" in line) if n else ("no re-run" in line), (step, line)


def test_plant_changing_the_tries_changes_the_picture():
    dot = loop_view.overview_dot(None, tries={"research": 3, "facts": 1, "images": 1, "seo": 0})
    assert "3 re-runs" in _line(dot, "step:research")


def test_overview_has_no_arrow_back_that_the_code_doesnt_run():
    """Keywords and Lighthouse never re-run on their own after the loop (the user 2026-12-04:
    "is it true that there is no loop with research, facts etc"): picture 1 is one straight
    line, exactly the create order, nothing else."""
    chain = ["define", *[f"step:{s}" for s in create.STEP_ORDER], "publish"]
    assert _edges(loop_view.overview_dot(None)) == set(zip(chain, chain[1:]))


def test_overview_is_a_two_row_snake():
    chain = ["define", *[f"step:{s}" for s in create.STEP_ORDER], "publish"]
    half = (len(chain) + 1) // 2
    rows = [line for line in loop_view.overview_dot(None).splitlines() if "rank=same" in line]
    assert [re.findall(r'"([^"]+)"', r) for r in rows] == [chain[:half], chain[half:]]


# ---------- picture 2: the build loop ----------

def test_every_move_of_the_loop_is_drawn():
    dot = loop_view.loop_dot(None)
    for a, b, _ in loop_view.loop_parts()[1]:
        if a != "start":
            assert (a, b) in _edges(dot), (a, b)
    assert f"up to {SETTINGS['max_rounds']} rounds" in dot


def test_loop_marks_the_running_step_once():
    assert loop_view.loop_dot("decide").count("(running now)") == 1
    assert "(running now)" not in loop_view.loop_dot(None)
    assert "(running now)" in _line(loop_view.overview_dot("revise"), "step:write")

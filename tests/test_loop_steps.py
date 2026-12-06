"""The build loop's steps and the diagram (Control 2026-12-03, the user: "Yes, take both", no
LangGraph; the loop of 2026-12-06: one reviser call per round, regression guard). The diagram is
generated from pipeline/build/fix_loop.py LOOP_STEPS / LOOP_EDGES; this test runs the loop and
fails when it marks a step or makes a move the diagram doesn't list, or the diagram lists one
the loop never makes."""

import pytest

from pipeline.build import fix_loop as loop
from pipeline.build.loop_diagram import loop_mermaid
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import BAD_NUMBER, FakeRunner, run, with_sentence

# a keyword missing in the admission section (seo), nothing else wrong
PRICE_ONLY_BAD_KEYWORD = with_sentence(
    fx.good_writer_output(), "Du kannst mit Abitur oder Fachabitur starten.",
    text="Du kannst mit dem richtigen Abschluss starten.")
# the keyword is back, but the sentence now breaks no_pressure (a hard gate)
PRESSURED_ADMISSION = with_sentence(
    fx.good_writer_output(), "Du kannst mit Abitur oder Fachabitur starten.",
    text="Nur heute: Du kannst mit Abitur oder Fachabitur starten.")


SCENARIOS = {
    "pass_round_1": ({}, {}),
    "fail_then_fixed": ({"writer_outputs": [BAD_NUMBER]}, {}),
    "always_failing": ({"writer_outputs": [BAD_NUMBER], "reviser_outputs": [BAD_NUMBER]},
                       {"max_rounds": 6}),
    "rounds_run_out": ({"writer_outputs": [BAD_NUMBER], "reviser_outputs": [BAD_NUMBER]},
                       {"max_rounds": 1}),
    "unsupported_claim": ({"verdicts": [{1: "unsupported"}]}, {"max_rounds": 3}),
    "score_below_target": ({}, {"target_score": 101, "max_rounds": 3}),
    "no_keyword_map": ({}, {"keyword_map": None}),
    # the fresh check disagrees once, then the reviser's patch is judged and it agrees
    "fresh_check_disagrees": ({"verdicts": [{}, {3: "unsupported"}, {}, {}]}, {}),
    # the fresh check never agrees and the rounds run out
    "fresh_check_never_agrees": ({"verdicts": [{}, {3: "unsupported"}]}, {"max_rounds": 2}),
    # the same fresh-check finding keeps coming back: another approach, then escalate
    "fresh_check_repeats": ({"verdicts": [{}, {3: "unsupported"}]}, {"max_rounds": 6}),
    # guard: patch_reverted covers "undone", fail_then_fixed covers "kept"
    # a patch that breaks a hard gate is reverted (the guard goes back to decide)
    "patch_reverted": ({"writer_outputs": [PRICE_ONLY_BAD_KEYWORD],
                        "reviser_outputs": [PRESSURED_ADMISSION]}, {"max_rounds": 3}),
}


def moves(steps: list[str]) -> set[tuple[str, str]]:
    path = ["start", *steps, "done"]
    return set(zip(path, path[1:]))


def undeclared(steps: list[str], edges) -> set[tuple[str, str]]:
    return moves(steps) - {(a, b) for a, b, _ in edges}


@pytest.fixture(scope="module")
def paths(tmp_path_factory):
    out = {}
    for name, (runner_args, settings) in SCENARIOS.items():
        seen = []
        run(FakeRunner(**runner_args), tmp_path=tmp_path_factory.mktemp(name),
            on_step=seen.append, **settings)
        out[name] = seen
    return out


def test_every_step_the_loop_marks_is_in_the_diagram(paths):
    marked = {s for steps in paths.values() for s in steps}
    assert marked == set(loop.LOOP_STEPS)


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_move_the_loop_makes_is_an_edge_of_the_diagram(paths, name):
    assert undeclared(paths[name], loop.LOOP_EDGES) == set()


def test_every_edge_of_the_diagram_happens_in_some_scenario(paths):
    made = set().union(*(moves(s) for s in paths.values()))
    assert {(a, b) for a, b, _ in loop.LOOP_EDGES} == made


def test_planted_missing_edge_is_caught(paths):
    without = [e for e in loop.LOOP_EDGES if e[:2] != ("revise", "checks")]
    assert undeclared(paths["fail_then_fixed"], without) == {("revise", "checks")}


def test_a_pass_with_a_check_not_run_ends_at_the_fresh_check_as_an_exception(paths):
    """fresh_check -> done is "agrees", not "released": the release decision can still be an
    exception (a required check not run, a top-fact gap)."""
    assert paths["no_keyword_map"][-1] == "fresh_check"


def test_diagram_shows_every_step_label():
    for label in loop.LOOP_STEPS.values():
        assert label in loop_mermaid()

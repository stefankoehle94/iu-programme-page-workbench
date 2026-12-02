# PLANTS: a question section (cost) whose two sentences are both framing: the first sentence does not answer with a fact, and no fact sentence at all (score 50 < 75). Must show answer_first and concrete_fact in refinement.failed for cost and give one rubric diagnosis item for cost, with the "Direct answer first" row in its rules.
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "answer_first"


def result(tmp_path):
    """(page, round entry) of one round on the weak cost page."""
    page, rnd, _ = fd.one_round(fd.weak_cost_output(), tmp_path)
    return page, rnd

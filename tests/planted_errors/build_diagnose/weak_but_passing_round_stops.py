# PLANTS: a writer whose first page passes every gate and the target score but has a weak section (cost: two framing sentences), with a reviser that returns the good page. Must not release in round 1: the loop tries one more round, and the good page releases in round 2.
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "weak_section_candidate"


def result(tmp_path):
    from tests.test_build_loop import FakeRunner
    runner = FakeRunner(writer_outputs=[fd.weak_cost_output()], reviser_outputs=[fx.good_writer_output()])
    return runner, fd.run_loop(runner, tmp_path)

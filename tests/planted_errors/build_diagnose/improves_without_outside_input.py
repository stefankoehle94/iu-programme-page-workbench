# PLANTS: a writer with long sentences and a reviser that writes short sentences only when its input holds a readability diagnosis item with the style-guide row word for word. Must improve and release by itself: readability higher in round 2, released in round 2, reviser input holding the instruction and the row.
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "diagnosis_reaches_reviser"


def result(tmp_path):
    runner = fd.smart_runner_class()()
    return runner, fd.run_loop(runner, tmp_path)

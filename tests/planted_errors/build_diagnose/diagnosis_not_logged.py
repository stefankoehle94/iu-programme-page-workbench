# PLANTS: a build whose first round has diagnosis items (long sentences) and releases in round 2. Must append one decision (step "write", action "diagnose", subject "round 1", who "pipeline") to data/decisions/<slug>.jsonl, and none for round 2, which has no items.
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "diagnose_logged"


def runner():
    return fd.smart_runner_class()()

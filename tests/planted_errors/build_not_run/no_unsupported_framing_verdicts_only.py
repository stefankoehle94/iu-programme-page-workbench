# PLANTS: the judge returned verdicts for framing text only, none for any fact.
# Must fail (status "not_run", never "pass") no_unsupported.
from pipeline.build.gates import check_no_unsupported
from tests.planted_errors.build import fixtures as fx

CHECK = "no_unsupported"


def result(tmp_path):
    return check_no_unsupported(fx.judge_framing_only(fx.good_page()))

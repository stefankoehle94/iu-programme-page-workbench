# PLANTS: the judge gave no answer at all (None).
# Must fail (status "not_run", never "pass") no_unsupported.
from pipeline.build.gates import check_no_unsupported

CHECK = "no_unsupported"


def result(tmp_path):
    return check_no_unsupported(None)

# PLANTS: the judge answered, but with an empty list of sentence verdicts.
# Must fail (status "not_run", never "pass") no_unsupported.
from pipeline.build.gates import check_no_unsupported

CHECK = "no_unsupported"


def result(tmp_path):
    return check_no_unsupported({"sentences": [], "coverage": []})

# PLANTS: report.json says the judge found one claim unsupported. Must show a higher unsupported count on traceability than the known-good report (0).
from tests.planted_errors.build import fixtures_compare as fc

PROXY, FIELD, DIRECTION = "traceability", "detail.unsupported", "higher"


def make(base):
    base["report"] = fc.report_with_unsupported(1)
    return base

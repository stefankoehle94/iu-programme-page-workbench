# PLANTS: a page without claim markup (an old page) scored for traceability. Must be not_measurable (value None, with a reason), never a number and never 0.
from tests.planted_errors.build import fixtures_compare as fc

PROXY, FIELD, DIRECTION = "traceability", "value", "not_measurable"


def make(base):
    base["html"] = fc.strip_claim_markup(base["html"])
    base["report"] = None
    base["fact_doc"] = None
    return base

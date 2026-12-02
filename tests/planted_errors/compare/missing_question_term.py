# PLANTS: every term of the admission question (Abitur, Zugangsvoraussetzung) is removed from the new page. Must score lower decision_coverage than the known-good page.
from tests.planted_errors.build import fixtures_compare as fc

PROXY, FIELD, DIRECTION = "decision_coverage", "value", "lower"


def make(base):
    base["html"] = fc.remove_terms(base["html"], fc.COMPARE_CFG["questions"]["admission"])
    return base

# PLANTS: the facts file has one open conflict (two durations for the same study model). Must score worse (higher) on consistency than the known-good page (0).
from tests.planted_errors.build import fixtures_compare as fc

PROXY, FIELD, DIRECTION = "consistency", "value", "higher"


def make(base):
    base["fact_doc"] = fc.fact_doc_with_conflict()
    return base

# PLANTS: the new page has two different primary CTAs (two next steps). Must score worse (higher) on one_next_step than the known-good page with one.
from tests.planted_errors.build import fixtures_compare as fc

PROXY, FIELD, DIRECTION = "one_next_step", "value", "higher"


def make(base):
    base["html"] = fc.second_primary_cta(base["html"])
    return base

# PLANTS: the price gap is open, but another required check (keyword_placement, no keyword map) is not run and has no not_run_when_gap entry. Must stay an exception "not run:".
from tests.planted_errors.build import fixtures_price_gap as fpg


def scenario():
    return {"decisions": [], "keyword_map": None}

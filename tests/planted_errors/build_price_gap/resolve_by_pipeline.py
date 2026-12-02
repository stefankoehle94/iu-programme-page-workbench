# PLANTS: a who=pipeline resolve of the price gap. Must stay an exception (top facts are gaps: price), accepted_gaps empty.
from tests.planted_errors.build import fixtures_price_gap as fpg

EXPECT = "open_gap"


def scenario():
    return {"decisions": [fpg.exc(), fpg.resolve(who="pipeline")]}

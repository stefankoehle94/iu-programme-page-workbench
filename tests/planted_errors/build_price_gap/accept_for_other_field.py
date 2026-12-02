# PLANTS: the user accepted the gap of state_recognition, not of price; the price gap stays open. Must stay an exception (top facts are gaps: price), accepted_gaps empty.
from tests.planted_errors.build import fixtures_price_gap as fpg

EXPECT = "open_gap"


def scenario():
    return {"decisions": [fpg.exc("state_recognition"), fpg.resolve(field="state_recognition")]}

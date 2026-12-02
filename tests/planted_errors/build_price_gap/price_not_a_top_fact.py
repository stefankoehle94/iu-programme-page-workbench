# PLANTS: not_run_when_gap lists price for price_label, but price is not in settings top_facts, so it is no gap. Must stay an exception "not run: price_label".
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_price_gap as fpg


def scenario():
    top = [f for f in fx.settings()["top_facts"] if f != "price"]
    return {"settings": fx.settings(top_facts=top), "decisions": []}

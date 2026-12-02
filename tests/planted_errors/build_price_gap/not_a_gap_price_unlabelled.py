# PLANTS: price_label is not run, but price is NOT a gap (usable price facts, none shown on the page). Must stay an exception "not run: price_label".
from tests.planted_errors.build import fixtures_price_gap as fpg


def scenario():
    return {"doc": fpg.doc_with_unlabelled_price(), "decisions": []}

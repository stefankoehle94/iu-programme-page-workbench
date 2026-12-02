# PLANTS: not_run_when_gap has no entry for price_label (only for keyword_minimum), price gap accepted. Must stay an exception "not run: price_label".
from tests.planted_errors.build import fixtures_price_gap as fpg


def scenario():
    return {"cfg": fpg.cfg_with({"keyword_minimum": ["price"]}),
            "decisions": [fpg.exc(), fpg.resolve()]}

# PLANTS: the judge marks the price sentence (s4) "unsupported". All coded checks are fine.
# Must fail no_unsupported.
from tests.planted_errors.build import fixtures as fx

GATE = "no_unsupported"
PAGE = fx.good_page()
JUDGE = fx.judge_ok(PAGE, {"s4": "unsupported"})

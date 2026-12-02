# PLANTS: a sentence typed "framing" (cites nothing) that the judge flags framing_has_claim.
# Must fail claims_cited.
from tests.planted_errors.build import fixtures as fx

GATE = "claims_cited"
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Hier lernst Du in Ruhe und ohne Stress.")
JUDGE = fx.judge_ok(PAGE, {"s8": "framing_has_claim"})

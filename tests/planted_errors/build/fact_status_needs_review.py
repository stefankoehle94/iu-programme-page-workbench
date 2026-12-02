# PLANTS: a sentence cites f_nc, a fact with status "needs_review" (not yet approved by a human).
# Must fail facts_allowed.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Das Studium hat keinen NC.", type="fact",
                        fact_ids=["f_nc"])

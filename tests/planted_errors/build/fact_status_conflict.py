# PLANTS: a sentence cites f_conflict, a fact with status "conflict".
# Must fail facts_allowed.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Du testest ein Monat lang.", type="fact",
                        fact_ids=["f_conflict"])

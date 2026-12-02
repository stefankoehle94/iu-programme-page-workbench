# PLANTS: a sentence cites f_rejected, a fact with status "rejected".
# Must fail facts_allowed.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Das Studium umfasst 180 ECTS.", type="fact",
                        fact_ids=["f_rejected"])

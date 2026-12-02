# PLANTS: a sentence cites f_blocked: status approved, but its source is on blog.example (blocked host).
# Must fail facts_allowed.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Der Studiengang ist akkreditiert.", type="fact",
                        fact_ids=["f_blocked"])

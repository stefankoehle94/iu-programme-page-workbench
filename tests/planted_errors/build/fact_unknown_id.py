# PLANTS: a sentence cites "f_does_not_exist", an id that is not in the fact file.
# Must fail facts_allowed. The html is rendered from the good page, because a page with a
# dangling id may not be renderable.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
ONLY = False
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Das Studium ist beliebt.", type="fact",
                        fact_ids=["f_does_not_exist"])
RENDER_PAGE = fx.good_page()

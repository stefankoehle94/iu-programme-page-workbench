# PLANTS: a framing sentence (no fact id) that carries a number ("2027").
# Must fail numbers_in_facts: a number needs a cited fact that contains it.
from tests.planted_errors.build import fixtures as fx

GATE = "numbers_in_facts"
ONLY = False   # the judge would also flag this; with judge=None only the number rule can catch it
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Dein Studium startet 2027.")

# PLANTS: a sentence says "299 €" but the price fact it cites has the value "359 €".
# Must fail numbers_in_facts (and nothing else: the fact id is allowed and present).
from tests.planted_errors.build import fixtures as fx

GATE = "numbers_in_facts"
PAGE = fx.edit_sentence(fx.good_page(), "s4", text="Regulär kostet das Studium 299 € im Monat.")

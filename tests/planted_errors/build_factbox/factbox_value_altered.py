# PLANTS: the fact box value of f_price_fern says 299 € while the fact (quote) says 359 €.
# Must fail numbers_in_facts.
from tests.planted_errors.build import fixtures as fx

GATE = "numbers_in_facts"
FACTS = fx.facts_with_ects()
PAGE = fx.good_page_with_fact_box()
next(e for e in PAGE["fact_box"] if e["fact_id"] == "f_price_fern")["value"] = "299 €"


def tamper(html):
    return html

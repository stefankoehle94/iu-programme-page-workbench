# PLANTS: a fact box entry cites f_nc (status needs_review); the rest of the page is fine.
# Must fail facts_allowed.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
FACTS = fx.facts_with_ects()
PAGE = fx.good_page_with_fact_box()
PAGE["fact_box"].append({"field": "nc", "label": "NC", "model": None, "value": "ohne NC", "fact_id": "f_nc"})


def tamper(html):
    return html

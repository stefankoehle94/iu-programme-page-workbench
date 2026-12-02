# PLANTS: a fact box entry cites f_nope, an id that is in no fact file.
# Must fail facts_allowed.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
FACTS = fx.facts_with_ects()
PAGE = fx.good_page_with_fact_box()
PAGE["fact_box"].append({"field": "nc", "label": "NC", "model": None, "value": "ohne NC", "fact_id": "f_nope"})


def tamper(html):
    return html

# PLANTS: a fact box entry cites f_blocked: approved, but its source is on blog.example (blocked host).
# Must fail facts_allowed.
from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
FACTS = fx.facts_with_ects()
PAGE = fx.good_page_with_fact_box()
PAGE["fact_box"].append({"field": "accreditation", "label": "Akkreditierung", "model": None,
                         "value": "akkreditiert", "fact_id": "f_blocked"})


def tamper(html):
    return html

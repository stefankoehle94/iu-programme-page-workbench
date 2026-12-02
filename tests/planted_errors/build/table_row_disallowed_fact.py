# PLANTS: a table row whose fact_id is f_nc (status needs_review). All sentences are fine.
# Must fail facts_allowed (table rows are checked like sentences).
import copy

from tests.planted_errors.build import fixtures as fx

GATE = "facts_allowed"
PAGE = copy.deepcopy(fx.good_page())
PAGE["sections"][2]["table"].append(
    {"model": "Fernstudium", "field": "nc", "label": "NC", "value": "ohne NC", "fact_id": "f_nc"})

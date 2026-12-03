# PLANTS: a fact sentence (type "fact") with an empty fact_ids list.
# Must fail claims_cited.
from tests.planted_errors.build import fixtures as fx

GATE = "claims_cited"
PAGE = fx.edit_sentence(fx.good_page(), "s4", fact_ids=[])

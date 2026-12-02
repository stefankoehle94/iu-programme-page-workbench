# PLANTS: a writer payload whose facts all lack the "own" mark (the writer cannot tell the page's own facts from inherited ones).
# Must be rejected by the own-flag check: own is true exactly for the page's own-scope facts.
OWN_IDS = {"f_p_v1"}
BRIEF_FACTS = [{"id": "f_p_v1", "field": "price", "model": "Fernstudium", "quote": "q"},
               {"id": "f_deg", "field": "degree", "model": None, "quote": "q"}]

# PLANTS: a variant's own price carries a time-model name ("Fernstudium Vollzeit") at its own scope, the page model is "Fernstudium" (the real Psychologie run lost all 8 of these).
# Must be kept by facts_for_scope: the scope decides, the model filter applies to programme-wide facts only.
FACTS = [{"id": "ok_general", "scope": "", "model": None},
         {"id": "own_price", "field": "price", "scope": "fernstudium/180-ects-de", "model": "Fernstudium Vollzeit"},
         {"id": "own_duration", "field": "duration", "scope": "fernstudium/180-ects-de", "model": "Fernstudium Teilzeit I"}]
SCOPE, MODEL = "fernstudium/180-ects-de", "Fernstudium"
KEPT = {"ok_general", "own_price", "own_duration"}
FORBIDDEN = set()

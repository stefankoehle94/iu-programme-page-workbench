# PLANTS: a fact doc with a sibling study model's fact (Duales Studium) and a deeper variant's fact next to the Fernstudium ones. adapt() for the Fernstudium study_model request must drop the sibling model's fact always, and the narrower variant fact when variant pages are switched on; keep the programme-wide fact.
FERN, DUAL, VARIANT = "f_fern", "f_dual", "f_variant"
FACTS = [
    {"id": "f_general", "field": "state_recognition", "model": None, "scope": ""},
    {"id": FERN, "field": "price", "model": "Fernstudium", "scope": "fernstudium"},
    {"id": DUAL, "field": "price", "model": "Duales Studium", "scope": "duales-studium"},
    {"id": VARIANT, "field": "price", "model": "Fernstudium", "scope": "fernstudium/180-ects-de"},
]

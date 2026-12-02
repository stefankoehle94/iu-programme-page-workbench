# PLANTS: a sibling model's variant fact ("duales-studium/dms", model Duales Studium) next to Fernstudium facts. facts_for_scope(children=True) and adapt() for the Fernstudium page must never keep it (children of ANOTHER model are not children of this page).
FACTS = [
    {"id": "f_general", "field": "state_recognition", "model": None, "scope": "", "layer": "programme"},
    {"id": "f_fern", "field": "price", "model": "Fernstudium", "scope": "fernstudium", "layer": "study_model"},
    {"id": "f_fern_v", "field": "price", "model": "Fernstudium", "scope": "fernstudium/180-ects-de",
     "layer": "variant", "variant": "180-ects-de"},
    {"id": "f_dual", "field": "price", "model": "Duales Studium", "scope": "duales-studium", "layer": "study_model"},
    {"id": "f_dual_v", "field": "price", "model": "Duales Studium", "scope": "duales-studium/dms",
     "layer": "variant", "variant": "dms"},
]
LEAK = "f_dual_v"

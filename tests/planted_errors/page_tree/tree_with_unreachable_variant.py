# PLANTS: a tree where one study model has no variants and another has one. links_for Must give every page the links its type requires (no page left unreachable), never a self link, and no link to a variant from an unrelated study model.
LAYERS = [
    {"layer": "study_model", "scope": "fernstudium", "url": "u", "model": "Fernstudium"},
    {"layer": "study_model", "scope": "duales-studium", "url": "u", "model": "Duales Studium"},
    {"layer": "variant", "scope": "fernstudium/180-ects-de", "url": "u", "model": None},
]

# PLANTS: a layers list with a variant entry. With the real config (layer_pages == [study_model]) requests_for() must NOT return a variant request.
LAYERS = [
    {"layer": "study_model", "scope": "fernstudium", "model": "Fernstudium"},
    {"layer": "variant", "scope": "fernstudium/180-ects-de", "model": "Fernstudium"},
    {"layer": "study_model", "scope": "duales-studium", "model": "Duales Studium"},
    {"layer": "variant", "scope": "duales-studium/dms", "model": "Duales Studium"},
]

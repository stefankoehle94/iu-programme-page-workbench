# PLANTS: two study models; a model-less variant under the second one. requests_for must give it the SECOND model's name (same first scope segment), not the first study model's. Must not take the first model found.
LAYERS = [
    {"layer": "study_model", "scope": "fernstudium", "url": "https://x.test/f/", "model": "Fernstudium"},
    {"layer": "study_model", "scope": "duales-studium", "url": "https://x.test/d/", "model": "Duales Studium"},
    {"layer": "variant", "scope": "duales-studium/dms", "url": "https://x.test/d/dms/", "model": None},
]

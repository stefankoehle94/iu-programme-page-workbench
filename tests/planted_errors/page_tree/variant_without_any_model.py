# PLANTS: a variant layer with model None and no study_model entry above it (no first scope segment match), so it cannot inherit a model. requests_for Must make a request that validate() rejects with an error naming "model"; it must not guess a model.
LAYERS = [
    {"layer": "programme", "scope": "", "url": "https://x.test/", "model": None},
    {"layer": "study_model", "scope": "fernstudium", "url": "https://x.test/f/", "model": "Fernstudium"},
    {"layer": "variant", "scope": "duales-studium/dms", "url": "https://x.test/d/dms/", "model": None},
]

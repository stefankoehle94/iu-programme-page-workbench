# PLANTS: a fact doc whose model_gaps name a sibling model (Duales Studium) next to the page's own model and one gap without a model. adapt() for the Fernstudium page must drop the sibling's gap and keep the other two; the overview keeps all three.
MODEL_GAPS = [
    {"model": "Fernstudium", "field": "price"},
    {"model": "Duales Studium", "field": "duration"},
    {"field": "ects"},
]
SIBLING = {"model": "Duales Studium", "field": "duration"}

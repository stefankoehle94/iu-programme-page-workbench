# PLANTS: a fact for all models (model None, "vier Wochen" = 4) and a model-specific fact
# ("1 Monat") for the same field. The number word must count and None must be compared with
# every model, so this must be ONE conflict containing both ids.
FACTS = [
    {"id": "a", "field": "trial_month", "model": None, "value": "vier Wochen kostenlos"},
    {"id": "b", "field": "trial_month", "model": "Fernstudium", "value": "1 Monat kostenlos testen"},
]

# PLANTS: two facts for the same field and model from two pages of the SAME programme
# (equal rank), contradicting numbers (36 vs 48 Monate). Nobody outranks anybody:
# both must stay status "conflict", doc["conflicts"] lists them, and the decision log gets an
# exception "unresolved_conflict".
RAWS = [
    {"field": "duration", "value": "36 Monate", "quote": "Regelstudienzeit von 36 Monaten",
     "source_id": "src_iu-de_bachelor_x_dauer-a", "model": "vollzeit"},
    {"field": "duration", "value": "48 Monate", "quote": "Regelstudienzeit von 48 Monaten",
     "source_id": "src_iu-de_bachelor_x_dauer-b", "model": "vollzeit"},
]

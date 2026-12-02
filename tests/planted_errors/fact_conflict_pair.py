# PLANTS: two valid facts for the same field and model with different values (359 vs 399).
# Must be reported as a conflict and both facts must get status "conflict".
RAWS = [
    {"field": "price", "value": "359 €", "quote": "monatlich 359 €",
     "source_id": "src_iu-de_bachelor_x", "model": "vollzeit"},
    {"field": "price", "value": "399 €", "quote": "monatlich 399 €",
     "source_id": "src_iu-de_bachelor_v", "model": "vollzeit"},   # a price needs its model
]

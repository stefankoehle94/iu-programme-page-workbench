# PLANTS: same field and model, contradicting numbers: the programme's own page says
# 1 Monat, an IU-wide page says 3 Monate (trial_month may come from both page kinds).
# Rank: programme page > IU-wide page. The programme fact must win and stay auto_accepted;
# the IU-wide fact must leave facts and appear in doc["rejected"] with a problem
# starting "overruled:".
RAWS = [
    {"field": "trial_month", "value": "1 Monat kostenlos", "quote": "1 Monat kostenlos testen",
     "source_id": "src_iu-de_bachelor_x_probemonat", "model": None},   # page model: Vollzeit
    {"field": "trial_month", "value": "3 Monate kostenlos", "quote": "3 Monate kostenlos testen",
     "source_id": "src_iu-de_probemonat", "model": None},   # all models, joins every group
]

# PLANTS: a study_models fact whose value names "Teilzeit I" and "Teilzeit II" but whose quote
# ("Vollzeit oder Berufsbegleitend, 100% flexibel" is the real case, here without the marketing
# phrase so only the claim check can catch it) names neither. Must be rejected with a problem
# starting "claim:".
RAW = {"field": "study_models", "value": "Vollzeit, Teilzeit I, Teilzeit II",
       "quote": "Du studierst in Vollzeit oder Berufsbegleitend",
       "source_id": "src_iu-de_bachelor_x_modelle", "model": None}

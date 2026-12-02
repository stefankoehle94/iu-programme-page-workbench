# PLANTS: a price fact that takes the PROMO price (351 €) instead of the regular price.
# On the real page the regular price 399 € is struck through (class "line-through"); text.txt
# loses the strike-through, so the quote shows both amounts. Must be rejected with a problem
# starting "price:".
RAW = {"field": "price", "value": "351 € mtl.",
       "quote": "Vollzeit 36 Monate Höheres Lerntempo – Vollgas 351 € 399 € mtl.",
       "source_id": "src_iu-de_bachelor_x_preise", "model": "Fernstudium Vollzeit"}

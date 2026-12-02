# PLANTS: a price page with NO strike-through whose quote holds a promo word ("Rabatt").
# Without a strike we cannot tell regular from promo, so price_evidence must return None
# (no "evidence" on the fact, the page builder never shows the price).
HTML = "<p class='price'>Vollzeit 36 Monate 351 € mtl. inklusive 10 % Rabatt im ersten Jahr</p>"
VALUE = "351 € mtl."
QUOTE = "Vollzeit 36 Monate 351 € mtl. inklusive 10 % Rabatt im ersten Jahr"

# PLANT: 249 EUR is the struck (regular) amount on variant A but the promo amount on variant B.
# On the model page it is not struck, so the price must be rejected (promo direction wins).
MODEL_HTML = "<main><p>Fernstudium Psychologie. Ab 249 Euro im Monat, abhängig vom gewählten Zeitmodell</p></main>"
VARIANT_A_HTML = ('<main><p class="price"><s>249 €</s> <span>199 €</span> <span>mtl.</span></p></main>')
VARIANT_B_HTML = ('<main><p class="price"><span>249 €</span> <s>259 €</s> <span>mtl.</span></p></main>')
VALUE = "Ab 249 Euro im Monat, abhängig vom gewählten Zeitmodell"
QUOTE = "Fernstudium Psychologie. Ab 249 Euro im Monat, abhängig vom gewählten Zeitmodell"

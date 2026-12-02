# PLANTS: a Bachelor (B.A.) with no admission facts at all. It must get gaps for the Abitur
# fields, but NEVER a gap or exception for admission_first_degree (Master-only field).
# Without the check, every Bachelor page would ask for a first university degree.
DEGREE = "B.A."
SLUG = "b"
PAGE_URL = "https://www.iu.de/bachelor/b/"
PAGE_META = {"programme": "b", "role": "model", "model": "vollzeit"}
PAGE_HTML = ("<p>Der Preis liegt bei monatlich 359 € im Vollzeitmodell.</p>"
             "<p>Die Regelstudienzeit beträgt 36 Monate.</p>"
             "<p>Abschluss ist der Bachelor of Arts (B.A.).</p>")
RAWS = [
    {"field": "price", "model": "Fernstudium Vollzeit", "value": "359 €",
     "quote": "monatlich 359 €"},
    {"field": "duration", "model": "Fernstudium Vollzeit", "value": "36 Monate",
     "quote": "Regelstudienzeit beträgt 36 Monate"},
    {"field": "degree", "model": None, "value": "B.A.",
     "quote": "Bachelor of Arts (B.A.)"},
]
EXPECT_NO_GAP = "admission_first_degree"
EXPECT_GAP = ["admission_abitur", "admission_ohne_abitur"]

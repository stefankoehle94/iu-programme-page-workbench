# PLANTS: a Master (M.Sc.) programme with facts for price, duration and degree but NONE for
# admission. With fields per degree, the build must show a gap (and a top_fact_gap exception)
# for admission_first_degree, and must NOT ask for the Bachelor-only Abitur fields.
# Without the check, the Master is judged on admission_abitur (wrong question for a Master).
DEGREE = "M.Sc."
SLUG = "m"
PAGE_URL = "https://www.iu.de/master/m/"
PAGE_META = {"programme": "m", "role": "model", "model": "vollzeit"}
PAGE_HTML = ("<p>Der Preis liegt bei monatlich 399 € im Vollzeitmodell.</p>"
             "<p>Die Regelstudienzeit beträgt 24 Monate.</p>"
             "<p>Abschluss ist der Master of Science (M.Sc.).</p>")
RAWS = [
    {"field": "price", "model": "Fernstudium Vollzeit", "value": "399 €",
     "quote": "monatlich 399 €"},
    {"field": "duration", "model": "Fernstudium Vollzeit", "value": "24 Monate",
     "quote": "Regelstudienzeit beträgt 24 Monate"},
    {"field": "degree", "model": None, "value": "M.Sc.",
     "quote": "Master of Science (M.Sc.)"},
]
EXPECT_GAP = "admission_first_degree"
EXPECT_NO_GAP = ["admission_abitur", "admission_ohne_abitur"]

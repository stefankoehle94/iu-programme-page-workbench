# PLANTS: two variant layers of one study model, one with a label from Fact checking and one without (fallback from the scope), both with the page model "Fernstudium" (the old H1 only used the model, so both read the same).
# Must give two different H1s containing each variant's own label.
LAYERS = [
    {"layer": "study_model", "scope": "fernstudium", "url": "https://x.test/f/", "model": "Fernstudium", "label": "Fernstudium"},
    {"layer": "variant", "scope": "fernstudium/180-ects-de", "url": "https://x.test/f/180/", "model": None,
     "label": "Fernstudium Vollzeit (180 ECTS)"},
    {"layer": "variant", "scope": "fernstudium/120-ects-de", "url": "https://x.test/f/120/", "model": None},
]
LABELS = {"fernstudium/180-ects-de": "Fernstudium Vollzeit (180 ECTS)",
          "fernstudium/120-ects-de": "120 ects de"}

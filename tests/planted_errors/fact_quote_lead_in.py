# PLANTS: a quote that is only a lead-in ("Inhalte des Studiums sind unter anderem"): it holds
# none of the value's content words; the real content sits after the quote. Must be rejected
# with a problem containing "lead-in", even for a low-risk field.
BODY = "<p>Inhalte des Studiums sind unter anderem Gesundheitsökonomie, Qualitätsmanagement, Personalführung.</p>"
RAW = {"field": "contents", "value": "Gesundheitsökonomie, Qualitätsmanagement, Personalführung",
       "quote": "Inhalte des Studiums sind unter anderem", "model": None}

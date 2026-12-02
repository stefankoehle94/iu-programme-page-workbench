# PLANTS: a fact proposed from an SEA landing page (host iu-fernstudium.de, role baseline).
# A baseline page is a snapshot for comparison only and never proves anything: validate_fact
# must reject it with an "authority" problem and fields_for_source must give no fields.
URL = "https://iu-fernstudium.de/lp/bachelor/x/"
HTML = "<html><body><p>Fernstudium Vollzeit kostet nur 199 € im Monat.</p></body></html>"
META = {"programme": "x", "role": "baseline"}
RAW = {"field": "price", "model": "Fernstudium Vollzeit", "value": "199 € im Monat",
       "quote": "Fernstudium Vollzeit kostet nur 199 € im Monat."}

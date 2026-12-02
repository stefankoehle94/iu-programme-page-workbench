# PLANTS: an impossible date ('bis 31.02.2027'): valid_until must be absent, never an invalid ISO date.
URL = "https://www.iu.de/studium/start/"
FIELD = "funding"
VALUE = "Stipendium bis 31.02.2027"
QUOTE = "Die IU bietet ein Stipendium bis 31.02.2027 für neue Studierende an."
BODY = f"<p>{QUOTE}</p>"
RAW = {"field": FIELD, "value": VALUE, "quote": QUOTE, "source_id": None, "model": None}

# PLANTS: an IU offer with an end date in the past ('bis 31.12.2025'): rejected with 'expired' for every field, not only external ones.
URL = "https://www.iu.de/studium/start/"
FIELD = "funding"
VALUE = "Stipendium bis 31.12.2025"
QUOTE = "Die IU bietet ein Stipendium bis 31.12.2025 für neue Studierende an."
BODY = f"<p>{QUOTE}</p>"
RAW = {"field": FIELD, "value": VALUE, "quote": QUOTE, "source_id": None, "model": None}

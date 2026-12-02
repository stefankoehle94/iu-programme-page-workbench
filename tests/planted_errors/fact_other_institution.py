# PLANTS: an accreditation fact whose quote is about ANOTHER institution (a Wissenschaftsrat
# press release lists several universities; this quote names "Hochschule der Wirtschaft für
# Management, Mannheim", not IU). Source is tier 2 and listed for accreditation, so only the
# institution check can catch it. Must be rejected with a problem starting "institution:".
from pipeline.fetch import source_id

URL = "https://www.wissenschaftsrat.de/SharedDocs/Pressemitteilungen/DE/PM_2024/PM_x.html"
QUOTE = "Die Hochschule der Wirtschaft für Management, Mannheim, wird für fünf Jahre reakkreditiert 2024."
RAW = {"field": "accreditation", "value": "reakkreditiert 2024", "quote": QUOTE,
       "source_id": source_id(URL), "model": None}

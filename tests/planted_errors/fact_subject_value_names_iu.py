# PLANTS: a next_degree fact from a BERUFENET page whose VALUE names IU ("Nach dem IU-Bachelor ...").
# BERUFENET describes the study SUBJECT in general; the quote does not name IU, so only the new
# `about: subject` gate can catch it. Must be rejected with a problem containing "subject".
from pipeline.fetch import source_id

URL = "https://web.arbeitsagentur.de/berufenet/beruf/93948#perspektiven"
QUOTE = "Nach dem Bachelor ist ein Master in Psychologie möglich."
RAW = {"field": "next_degree", "value": "Nach dem IU-Bachelor ein Master in Psychologie",
       "quote": QUOTE, "source_id": source_id(URL), "model": None}

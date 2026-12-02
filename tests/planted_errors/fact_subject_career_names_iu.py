# PLANTS: a career_fields fact from a BERUFENET page whose VALUE names IU ("IU-Absolventen ...").
# Career fields are general information about the study subject, never a promise about IU's
# graduates. Only the new `about: subject` gate can catch it. Must be rejected, problem has "subject".
from pipeline.fetch import source_id

URL = "https://web.arbeitsagentur.de/berufenet/beruf/93948#perspektiven"
QUOTE = "Tätigkeitsfelder: Jugendhilfe, Beratungsstellen und Schulen."
RAW = {"field": "career_fields", "value": "IU-Absolventen arbeiten in der Jugendhilfe",
       "quote": QUOTE, "source_id": source_id(URL), "model": None}

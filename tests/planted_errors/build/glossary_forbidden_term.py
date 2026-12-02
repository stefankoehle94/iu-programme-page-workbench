# PLANTS: a forbidden glossary term ("Credit Points") in a sentence.
# Must fail tone_voice (rule glossary) (the glossary is passed in explicitly).
from tests.planted_errors.build import fixtures as fx

GATE = "tone_voice"
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Hier siehst Du, wie viele Credit Points zählen.")
GLOSSARY = {"preferred": [], "forbidden": [{"term": "Credit Points", "use_instead": "ECTS-Punkte"}]}

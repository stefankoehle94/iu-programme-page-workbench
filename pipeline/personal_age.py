"""A person's age in German text ("mit 47", "Mitte 40", "52-Jährige", "bin 47", "Ü40").

One helper for two jobs (the user 2026-12-07: "Fernstudium mit 47 ... things
like that should not be allowed"): `pipeline.questions.check_general` rejects a rewritten forum
question that still names the poster's age, and the page check `no_visitor_age` fails a page
that says a visitor's age anywhere. Programme facts are not ages: "ab 18", "36 Monate",
"180 ECTS", "in 6 Semestern", "mit 20 Stunden pro Woche", "seit 2008", "mit 3 Schwerpunkten".
A number after "mit"/"bin"/"über" is an age when it is a two-digit number (16-79) that is not
followed by a capitalised noun (a unit or thing: Stunden, Monaten, Modulen) or a known unit word.
"""
from __future__ import annotations

import re

MIN_AGE, MAX_AGE = 16, 79
# lowercase words after a number that make it a count or a unit, not an age
NOT_AGE_NEXT = {"h", "std", "prozent", "ects", "cp", "pro", "je", "bis", "bzw", "statt",
                "weitere", "weiteren", "weiterer", "verschiedenen", "verschiedene",
                "unterschiedlichen", "unterschiedliche", "einzelnen", "möglichen", "wählbaren",
                "insgesamt", "x", "mal"}
_TENS = r"(?:[2-7]0|zwanzig|dreißig|dreissig|vierzig|fünfzig|sechzig|siebzig)"
_NUM = re.compile(r"(?<![\w.,])(?:mit|bin|über|ueber)\s+(?:(?:schon|erst|jetzt|bereits|noch|gerade)\s+)?"
                  r"(\d{2})(?![\d]|[.,]\d)", re.I)
_DECADE = re.compile(rf"\b(?:mit|bin|ist|in den|ab)\s+(?:Mitte|Ende|Anfang)\s+{_TENS}\b", re.I)
_JAEHRIGE = re.compile(r"\b\d{2}\s?-\s?Jährige[rnms]?\b")          # "52-Jährige" (a person)
_ALS_JAEHRIG = re.compile(r"\b(?:als|ein|eine|einer)\s+\d{2}\s?-\s?jährige[rnms]?\b", re.I)
_JAHRE_ALT = re.compile(r"\b\d{2}\s+Jahre[n]?\s+alt\b", re.I)
_UE = re.compile(r"(?<![\wÄÖÜäöü])Ü\s?[3-7]0\b")                    # "Ü40"
_NEXT = re.compile(r"\s*([^\W\d_]+|[%€]|.)?", re.U)


def _is_age_number(m: re.Match, text: str) -> bool:
    n = int(m.group(1))
    lead = m.group(0).split()[0].lower()
    if not MIN_AGE <= n <= MAX_AGE or (lead in ("über", "ueber") and n % 10):
        return False
    nxt = _NEXT.match(text, m.end()).group(1) or ""
    if nxt in ("%", "€"):
        return False
    if nxt and nxt[0].isalpha():
        if nxt.lower().startswith("jahre"):                   # "mit 47 Jahren", not "... Erfahrung"
            return not re.match(r"\s*Jahre[n]?\s+(?:Berufs)?erfahrung", text[m.end():], re.I)
        if nxt[0].isupper():                                 # a counted thing: Stunden, Monaten
            return False
        return nxt.lower() not in NOT_AGE_NEXT
    return True


def find_personal_ages(text: str) -> list[str]:
    """Every age of a person in `text`, as written ("mit 47", "Mitte 40"); [] when there is none."""
    text = text or ""
    hits = [m.group(0) for m in _NUM.finditer(text) if _is_age_number(m, text)]
    for rx in (_DECADE, _JAEHRIGE, _ALS_JAEHRIG, _JAHRE_ALT, _UE):
        hits += [m.group(0) for m in rx.finditer(text)]
    return list(dict.fromkeys(" ".join(h.split()) for h in hits))

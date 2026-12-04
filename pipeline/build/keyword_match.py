"""Keyword matching that survives real wording (check-quality audit, 2026-12-02).

The user: a keyword that is "literally in the title" failed because of line breaks or a degree
in brackets between its words.

normalize(text)  lowercase, NFKC, umlauts folded (ä → ae, ß → ss), bracketed text gone, tokens
stem(token)      light German stemmer: one suffix off, never below 4 letters
matches(kw, text, max_gap)
                 every keyword stem inside ONE window of len(keyword tokens) + max_gap text
                 tokens, any order. max_gap defaults to config/build.yaml keywords.max_gap.
count(kw, text, max_gap)
                 non-overlapping matches (for the stuffing gate).
Compounds (Control 2026-12-03): a text word that holds two or more keyword stems
("Studienstart", "Teilzeitstudium", hyphenated compounds) counts for
each of them, so natural German never loses a keyword. A wanted word itself stays whole.
split_matches(kw, heading, body)
                 a section keyword whose leading words its heading already holds ("Kann ich
                 X studieren?") and whose remaining words sit in one window of the
                 body ("Auch ohne Abitur …"): natural German, no repeated phrase.
Used by the keyword gates in pipeline/build/gates.py; no programme names here.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

BUILD_YAML = Path(__file__).resolve().parents[2] / "config" / "build.yaml"
BRACKETS = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
TOKEN = re.compile(r"[^\W_]+")
FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
# longest first; one suffix comes off per token
SUFFIXES = ("ieren", "iums", "ium", "en", "es", "er", "em", "e", "s", "n")
MIN_STEM = 4


def normalize(text: str | None) -> list[str]:
    t = unicodedata.normalize("NFKC", text or "").lower()
    while True:                                    # nested brackets: inner ones first
        stripped = BRACKETS.sub(" ", t)
        if stripped == t:
            break
        t = stripped
    return TOKEN.findall(t.translate(FOLD))


def stem(token: str) -> str:
    t = token.lower().translate(FOLD)
    for suf in SUFFIXES:
        if t.endswith(suf) and len(t) - len(suf) >= MIN_STEM:
            if suf == "s" and t.endswith("ss"):    # "abschluss" keeps its double s
                continue
            return t[: -len(suf)]
    return t


@lru_cache(maxsize=1)
def default_max_gap() -> int:
    cfg = yaml.safe_load(BUILD_YAML.read_text(encoding="utf-8")) or {}
    return int((cfg.get("keywords") or {}).get("max_gap", 3))


def stems(text: str | None) -> list[str]:
    return [stem(t) for t in normalize(text)]


@lru_cache(maxsize=1)
def compound_heads() -> frozenset:
    """Stems a compound may END in and still count for (config keywords.compound_heads):
    "Fernstudium" is a Studium (Control 2026-12-04); "Fachabitur" stays not "Abitur"."""
    cfg = yaml.safe_load(BUILD_YAML.read_text(encoding="utf-8")) or {}
    return frozenset(stem(w) for w in (cfg.get("keywords") or {}).get("compound_heads") or [])


def _split_compounds(toks: list[str], want: set[str]) -> list[str]:
    """A token holding two or more wanted stems (each at least MIN_STEM long) stands for each
    of them, in their order inside the word; any other token stays as it is."""
    out = []
    for tok in toks:
        inside = sorted(((tok.find(w), w) for w in want
                         if len(w) >= MIN_STEM and w in tok and w != tok), key=lambda x: x[0])
        hits, end = [], -1
        for pos, w in inside:               # non-overlapping, left to right
            if pos >= end:
                hits.append(w)
                end = pos + len(w)
        # a wanted word stays whole ("fachabitur" is not "abitur"); only an unwanted compound
        # that holds two or more wanted stems is split
        if tok not in want and len(hits) < 2:
            head = next((h for h in compound_heads() & want
                         if tok.endswith(h) and len(tok) > len(h)), None)
            if head is not None:            # "fernstud" (Fernstudium) counts as "stud"
                out.append(head)
                continue
        out += [tok] if tok in want or len(hits) < 2 else hits
    return out


def _spans(keyword: str, text: str, max_gap: int | None):
    """Yield (start, end) of non-overlapping windows that hold every keyword stem."""
    want = set(stems(keyword))
    toks = _split_compounds(stems(text), want)
    if not want or not toks:
        return
    size = len(normalize(keyword)) + (default_max_gap() if max_gap is None else max_gap)
    i = 0
    while i < len(toks):
        if toks[i] in want:
            window = toks[i:i + size]
            if want <= set(window):
                need, end = set(want), i
                for j, tok in enumerate(window):    # end where the last needed stem is
                    need.discard(tok)
                    if not need:
                        end = i + j
                        break
                yield i, end
                i = end + 1
                continue
        i += 1


def matches(keyword: str, text: str, max_gap: int | None = None) -> bool:
    return next(_spans(keyword, text, max_gap), None) is not None


def count(keyword: str, text: str, max_gap: int | None = None) -> int:
    return sum(1 for _ in _spans(keyword, text, max_gap))


def split_matches(keyword: str, heading: str, body: str, max_gap: int | None = None) -> bool:
    """True when the keyword's leading words (at least two) are all in the heading and its
    remaining words match one window of the body. The heading is what the reader and search
    engines read first; repeating it in the text is the stiff phrasing the tone judge rejects."""
    words = normalize(keyword)
    head = set(_split_compounds(stems(heading), set(stems(keyword))))
    for cut in range(len(words) - 1, 1, -1):
        lead, rest = words[:cut], words[cut:]
        if {stem(w) for w in lead} <= head and matches(" ".join(rest), body, max_gap):
            return True
    return False

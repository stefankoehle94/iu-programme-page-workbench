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


def _spans(keyword: str, text: str, max_gap: int | None):
    """Yield (start, end) of non-overlapping windows that hold every keyword stem."""
    want = set(stems(keyword))
    toks = stems(text)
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

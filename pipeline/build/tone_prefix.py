"""Coded pre-fixes before the judge (Control 2026-12-04): mechanical slips that came back round
after round in the Angewandte Ethik build of 2026-12-03 are fixed in code, never left to a model.

- space_before_punctuation  "myStudium ." -> "myStudium."
- per_month                 "399 € mtl." -> "399 € im Monat."
- label_colon               a label at the start of the meta description or a sentence:
    "Angewandte Ethik studieren: Hier findest Du …" -> "Du willst Angewandte Ethik studieren? Hier …"
    (a label that ends in a verb keeps its words as a question, so a keyword stays on the page);
    "Kosten: Die Kosten liegen …" -> "Die Kosten liegen …" (dropped only when the sentence
    repeats every word of the label). Any other colon is left alone: the judge's finding and the
    reviser handle it, because dropping the label would lose meaning ("Duales Studium: …").

The title is never touched: a title may use a colon. Every fix is logged by the loop.
"""
from __future__ import annotations

import copy
import re

# not after a digit: "9 : 00" is a time, "1 ." may be a list number (code review 2026-12-04)
SPACE_BEFORE = re.compile(r"(?<=[^\s\d])[ \t]+([.,;:!?])(?=\s|$)")
PER_MONTH = re.compile(r"\b(?:mtl|monatl)\.(?=\s|$)(?P<next>\s+\S)?")
# a label that ends in a verb is wrapped as a question only when it doesn't open with an
# imperative or adverb: "Jetzt bewerben:" would become pressure (code review 2026-12-04)
LABEL_OPENERS = {"jetzt", "hier", "heute", "gleich", "einfach", "direkt", "sofort", "schnell",
                 "bitte", "noch"}
LABEL = re.compile(r"^(?P<label>[^:.!?]{2,60}?)\s*:\s+(?P<rest>[A-ZÄÖÜ].*)$", re.S)
LABEL_MAX_WORDS = 4
MIN_REST_WORDS = 4


def _words(text: str) -> list[str]:
    return re.findall(r"[\wÄÖÜäöüß-]+", text)


def _is_label(label: str) -> bool:
    """1–4 words; every word but the last starts with a capital (nouns, adjectives of a name);
    the last is capitalised or a lower-case infinitive (-en, -ern, -eln). No digits."""
    words = label.split()
    if not 1 <= len(words) <= LABEL_MAX_WORDS or re.search(r"\d", label):
        return False
    if not all(w[:1].isupper() for w in words[:-1]):
        return False
    last = words[-1]
    return last[:1].isupper() or bool(re.fullmatch(r"[a-zäöüß]+(en|ern|eln)", last))


def _label_fix(text: str) -> str | None:
    m = LABEL.match(text)
    if not m:
        return None
    label, rest = m.group("label").strip(), m.group("rest")
    if not _is_label(label) or len(_words(rest)) < MIN_REST_WORDS:
        return None
    rest_words = {w.lower() for w in _words(rest)}
    if all(w.lower() in rest_words for w in _words(label)):
        return rest                                  # nothing lost: the sentence repeats it
    last = label.split()[-1]
    if (last[:1].islower() and len(label.split()) >= 2      # "Angewandte Ethik studieren"
            and label.split()[0].lower() not in LABEL_OPENERS):
        return f"Du willst {label}? {rest}"
    return None


def prefix_text(text: str) -> tuple[str, list[str]]:
    """(fixed text, rules applied in order). Unchanged text gives (text, [])."""
    rules: list[str] = []
    out = SPACE_BEFORE.sub(r"\1", text)
    if out != text:
        rules.append("space_before_punctuation")
    def month(m):
        nxt = m.group("next") or ""
        # the abbreviation's dot also ended the sentence: at the end, or before a capital
        ends = not nxt or nxt.strip()[:1].isupper()
        return "im Monat" + ("." if ends else "") + nxt
    new = PER_MONTH.sub(month, out)
    if new != out:
        rules.append("per_month")
        out = new
    new = _label_fix(out)
    if new is not None and new != out:
        rules.append("label_colon")
        out = new
    return out, rules


def prefix_page(page: dict) -> tuple[dict, list[dict]]:
    """A copy of the page with the meta description and every sentence pre-fixed, and the
    fixes as [{id, rule, before, after}] (one row per rule)."""
    page = copy.deepcopy(page)
    fixes: list[dict] = []

    def fix(where: str, text: str) -> str:
        new, rules = prefix_text(text or "")
        fixes.extend({"id": where, "rule": r, "before": text, "after": new} for r in rules)
        return new

    if page.get("meta_description"):
        page["meta_description"] = fix("meta_description", page["meta_description"])
    for sec in page.get("sections") or []:
        for s in sec.get("sentences") or []:
            s["text"] = fix(s["id"], s["text"])
    return page, fixes

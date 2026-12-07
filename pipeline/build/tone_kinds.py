"""What a tone & voice finding of the judge is worth (the user 2026-12-07: "tone & voice and
readability fail every build").

Every judge tone finding carries a `kind` (prompts/judge.md). The kind decides whether it blocks:

  blocking   formal_address (Sie to the reader), pressure, unsupported_claim (a false or
             unsupported claim): config build.yaml tone_voice.blocking_kinds. They fail tone_voice
             and go to the reviser as failures.
  advisory   style (everything else: word choice, jargon, rhythm, filler): never fails
             tone_voice. It stays in the report and goes to the reviser as a note it may use.
  ignored    a style point on a programme name (a name is a name: never changed, never a
             failure) or on a word that is IU's own term inside a fact the sentence cites.

A finding without a kind (an older answer) takes the kind of its rule: du = formal_address,
no_pressure = pressure, any other rule = style. The code rules (Du, pressure phrases, glossary,
keyword chains) are not judged here: they stay hard.
"""
from __future__ import annotations

import html
import re

KINDS = ("formal_address", "pressure", "unsupported_claim", "style")
DEFAULT_BLOCKING = ("formal_address", "pressure", "unsupported_claim")
KIND_OF_RULE = {"du": "formal_address", "no_pressure": "pressure"}
_QUOTES = str.maketrans({"„": '"', "“": '"', "”": '"', "‚": "'", "‘": "'", "’": "'",
                         "«": '"', "»": '"', "…": "..."})
_WORD = re.compile(r"[\wäöüÄÖÜß-]{4,}")


def squash(text) -> str:
    return " ".join(html.unescape(str(text or "")).translate(_QUOTES).split()).lower()


def kind_of(f: dict) -> str:
    kind = (f or {}).get("kind")
    return kind if kind in KINDS else KIND_OF_RULE.get((f or {}).get("rule"), "style")


def blocking_kinds(cfg: dict | None) -> tuple[str, ...]:
    got = ((cfg or {}).get("tone_voice") or {}).get("blocking_kinds")
    return tuple(got) if got else DEFAULT_BLOCKING


def is_blocking(f: dict, blocking=DEFAULT_BLOCKING) -> bool:
    return kind_of(f) in set(blocking)


def is_hard(f: dict, hard_rules=()) -> bool:
    """A finding of the gate's list that goes to the hard tier (tone_hard): a code finding of a
    hard rule (du, no_pressure), or any judge finding there (only blocking ones get that far)."""
    return f.get("source") == "judge" or f.get("rule") in set(hard_rules)


def names_programme(evidence: str, programme_name: str | None) -> bool:
    name = squash(programme_name)
    return bool(name) and name in squash(evidence)


# ---------- IU's own wording ----------

def _sentence_of(finding: dict, page: dict) -> dict | None:
    """The page sentence a finding is about: its own id when that sentence holds the evidence,
    else the first sentence that does."""
    ev = squash(finding.get("evidence"))
    sents = [s for sec in page.get("sections") or [] for s in sec.get("sentences") or []]
    for s in sents:
        if s.get("id") == finding.get("id") and (not ev or ev in squash(s.get("text"))):
            return s
    return next((s for s in sents if ev and ev in squash(s.get("text"))), None)


def _fact_text(fact_ids, facts_by_id: dict) -> str:
    out = []
    for fid in fact_ids or []:
        f = facts_by_id.get(fid) or {}
        out += [str(f.get(k) or "") for k in ("quote", "value", "statement", "definition")]
    return squash(" ".join(out))


def in_cited_fact(evidence: str, fact_text: str) -> bool:
    """The flagged words are in the fact: the whole span, or every word of 4+ letters in it."""
    ev = squash(evidence)
    if not ev or not fact_text:
        return False
    if ev in fact_text:
        return True
    words = _WORD.findall(ev)
    return bool(words) and all(w in fact_text for w in words)


def mark_iu_wording(tone: list[dict], page: dict, facts_by_id: dict,
                    blocking=DEFAULT_BLOCKING) -> list[dict]:
    """Each style point whose words are in a fact its sentence cites gets `ignore`: IU's own
    term (Kompetenzen, in the contents fact) is never a tone failure; changing it would break
    the facts tier, so the guard would only revert the reviser. Blocking kinds are never
    ignored: a Sie or a pressure phrase inside a quote is still not written on the page."""
    out = []
    for f in tone or []:
        s = None if is_blocking(f, blocking) else _sentence_of(f, page)
        if s and in_cited_fact(f.get("evidence"), _fact_text(s.get("fact_ids"), facts_by_id)):
            f = {**f, "ignore": "IU's own wording: the words are in a fact this sentence cites"}
        out.append(f)
    return out


# ---------- the programme name ----------

def _stem(word: str) -> str:
    return word[:max(4, len(word) - 3)]


def name_variants(text: str, name: str) -> int:
    """How many places in `text` read like the name with other word endings ("Beispielfaches"
    for "Beispielfach"): stems of its words in order, but not the exact name."""
    words = re.findall(r"[\wäöüÄÖÜß-]+", name or "")
    if not words or not text:
        return 0
    pat = r"\s+".join(rf"{re.escape(_stem(w))}[\wäöüß-]*" for w in words)
    rx = re.compile(rf"(?<![\wäöüÄÖÜß-]){pat}(?![\wäöüÄÖÜß-])", re.I)
    want = " ".join(name.split())
    return sum(1 for m in rx.finditer(text) if " ".join(m.group(0).split()) != want)


def _count_exact(text: str, name: str) -> int:
    pat = r"\s+".join(re.escape(w) for w in name.split())
    return len(re.findall(rf"(?<![\wäöüÄÖÜß-]){pat}(?![\wäöüÄÖÜß-])", text or ""))


def _units(page: dict) -> dict[str, str]:
    """The texts the reviser can change: title, meta description, each hook, each section."""
    from pipeline.build.basics_checks import hook_entries
    out = {"title": page.get("title") or "", "meta_description": page.get("meta_description") or ""}
    for k, h in hook_entries(page).items():
        out[f"hook:{k}"] = str(h.get("text") or "")
    for sec in page.get("sections") or []:
        out[f"section:{sec['key']}"] = " ".join(s.get("text") or ""
                                                for s in sec.get("sentences") or [])
    return out


def altered_name(before: dict, after: dict, name: str | None) -> list[str]:
    """Where a patch changed the programme name: a unit (title, meta description, a hook, a
    section) where the exact name stood before, no longer stands as often, and a form with
    other endings stands there now. Deleting a sentence is not changing the name."""
    name = " ".join(str(name or "").split())
    if not name:
        return []
    old, new = _units(before), _units(after)
    return [unit for unit, text in new.items()
            if _count_exact(text, name) < _count_exact(old.get(unit, ""), name)
            and name_variants(text, name) > name_variants(old.get(unit, ""), name)]

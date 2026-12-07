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

_ENDINGS = ("s", "es", "n", "en", "e", "er", "em")
_B = r"(?<![\wäöüÄÖÜß-])"
_A = r"(?![\wäöüÄÖÜß-])"


def _word_forms(word: str, single: bool) -> list[str]:
    """The word with a short case ending, case-sensitive. A one-word name takes only s, es, n,
    en ("Fachname" never "fachnamische"); a name of several words also takes the adjective
    endings ("Gute" -> "Guter", "Guten")."""
    ends = ("s", "es", "n", "en") if single else _ENDINGS
    stems = [word] + ([word[:-1]] if word.endswith("e") and not single else [])
    return sorted({st + e for st in stems for e in ends} - {word}, key=len, reverse=True)


def name_variants(text: str, name: str) -> list[str]:
    """Places in `text` where the FULL name stands with other word endings ("Guter Praxis"
    for "Gute Praxis"). Case-sensitive; the exact name and longer words that only start with
    it ("Fachnamekräfte", "Fach-Studium", "fachnamische") are no variants."""
    words = re.findall(r"[\wäöüÄÖÜß-]+", name or "")
    if not words or not text:
        return []
    single = len(words) == 1
    parts = [rf"(?:{'|'.join(re.escape(f) for f in [w] + _word_forms(w, single))})" for w in words]
    rx = re.compile(_B + r"\s+".join(parts) + _A)
    want = " ".join(name.split())
    return [m.group(0) for m in rx.finditer(text) if " ".join(m.group(0).split()) != want]


def _count_exact(text: str, name: str) -> int:
    pat = r"\s+".join(re.escape(w) for w in name.split())
    return len(re.findall(_B + pat + _A, text or ""))


def _units(page: dict, facts_by_id: dict | None = None) -> dict[str, tuple[str, str]]:
    """The texts the reviser can change, each with the text of the facts it cites: title, meta
    description, each hook, and every sentence by its id."""
    from pipeline.build.basics_checks import hook_entries    # lazy: basics_checks imports gates
    out = {"title": (page.get("title") or "", ""),
           "meta_description": (page.get("meta_description") or "", "")}
    for k, h in hook_entries(page).items():
        out[f"hook:{k}"] = (str(h.get("text") or ""), "")
    for sec in page.get("sections") or []:
        for s in sec.get("sentences") or []:
            out[s["id"]] = (s.get("text") or "", _fact_text(s.get("fact_ids"), facts_by_id or {}))
    return out


def altered_name(before: dict, after: dict, name: str | None,
                 facts_by_id: dict | None = None) -> list[str]:
    """Where a patch changed the programme name: a sentence (by id), title, meta description or
    hook where the exact name stood before, no longer stands as often, and an inflected form of
    the full name stands there now. Deleting a sentence is not changing the name, and a form
    that the sentence's cited fact quotes itself is IU's wording, not the name changed."""
    name = " ".join(str(name or "").split())
    if not name:
        return []
    old, new = _units(before, facts_by_id), _units(after, facts_by_id)
    hit = []
    for unit, (text, cited) in new.items():
        if unit not in old or _count_exact(text, name) >= _count_exact(old[unit][0], name):
            continue
        seen = {v.lower() for v in name_variants(old[unit][0], name)}
        if any(v.lower() not in seen and squash(v) not in cited for v in name_variants(text, name)):
            hit.append(unit)
    return hit

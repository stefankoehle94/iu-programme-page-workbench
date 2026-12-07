"""Outside-world facts framed by code (Control 2026-12-07: external_framing looped on the writer
for BERUFENET sentences without „laut"/„typisch", and pages stopped on "no progress").

A fact sentence citing an outside-world fact (config build.yaml external_framing.fields) that
has none of its required words gets its publisher named at the end, before the full stop:
„… Palliativpatienten (laut Bundesagentur für Arbeit).“ Only when „laut" is one of the words
the field accepts and the cited fact names its publisher: nothing is added that the fact's own
source record doesn't say. A sentence with a forbidden word (an IU outcome) is left alone: that
needs a rewrite, not a frame.
"""
from __future__ import annotations

import copy
import re


def _has_word(phrase: str, text: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(phrase), text, re.I) is not None


def _publisher(fact: dict) -> str:
    src = fact.get("source") if isinstance(fact.get("source"), dict) else {}
    return " ".join(str(src.get("publisher") or "").split())


def frame_page(page: dict, facts_by_id: dict, cfg: dict | None) -> tuple[dict, list[dict]]:
    """A copy of the page with each unframed outside-world fact sentence framed, and the fixes
    as [{id, before, after, publisher}]."""
    if not cfg:
        return page, []
    fields = set(cfg.get("fields") or [])
    need_by_field = cfg.get("require_any") or {}
    forbid = cfg.get("forbid") or []
    page = copy.deepcopy(page)
    fixes = []
    for sec in page.get("sections") or []:
        for s in sec.get("sentences") or []:
            if s.get("type") != "fact":
                continue
            cited = [facts_by_id.get(i) or {} for i in s.get("fact_ids") or []]
            ext = [f for f in cited if f.get("authority") == "external" and f.get("field") in fields]
            text = s.get("text") or ""
            # only a sentence that cites outside-world facts alone: „laut BA" on a sentence that
            # also carries an IU fact would credit IU's claim to the outside source
            if not ext or len(ext) != len(cited) or any(_has_word(w, text) for w in forbid):
                continue
            need = (sorted({w for f in ext for w in need_by_field.get(f["field"]) or []})
                    if isinstance(need_by_field, dict) else list(need_by_field))
            if not need or any(_has_word(w, text) for w in need) or "laut" not in need:
                continue
            pubs = list(dict.fromkeys(p for p in (_publisher(f) for f in ext) if p))
            if len(pubs) != 1:
                continue                     # no publisher, or two: say nothing rather than guess
            m = re.match(r"^(.*?)([.!?]?)([\"“”«»)]*)\s*$", text, re.S)
            if m.group(3):
                continue                     # ends in a quote or bracket: leave it to the writer
            body, end = m.group(1).rstrip(), m.group(2) or "."
            new = f"{body} (laut {pubs[0]}){end}"
            fixes.append({"id": s["id"], "before": text, "after": new, "publisher": pubs[0]})
            s["text"] = new
    return page, fixes

"""Two things the reviser can't fix, settled by code (the user 2026-12-07: "get all pages
released"; never invent, only take away).

- dedupe_citations: a fact cited in sentences of more than one section (fact_once) is kept
  where it is needed and dropped from a sentence that still cites at least one other fact.
  Nothing on the page changes but a citation the sentence doesn't need.
- trim_role_cards: a career role card is code-built from IU's own career fact, quoted word for
  word. A blocking tone finding (e.g. advertising read as pressure) inside such a card can't be
  revised by the writer: the sentence(s) holding it are taken out of the card's text. What is
  left is still IU's wording; the card keeps its role title.
"""
from __future__ import annotations

import copy
import re

from pipeline.build.tone_kinds import is_blocking, squash

SKIP = {"faq"}            # FAQ answers may repeat a fact (basics_checks.SKIP_ONCE)


def dedupe_citations(page: dict) -> tuple[dict, list[dict]]:
    page = copy.deepcopy(page)
    where: dict[str, list[tuple[str, dict]]] = {}
    for sec in page.get("sections") or []:
        if sec.get("key") in SKIP:
            continue
        for s in sec.get("sentences") or []:
            for fid in s.get("fact_ids") or []:
                where.setdefault(fid, []).append((sec["key"], s))
    fixes = []
    for fid, hits in where.items():
        if len({k for k, _ in hits}) < 2:
            continue
        # keep it in the sentences that need it (no other fact); else in the last one
        need = [s for _, s in hits if len(s.get("fact_ids") or []) == 1]
        keep = need or [hits[-1][1]]
        for key, s in hits:
            if any(s is k for k in keep) or len(s.get("fact_ids") or []) < 2:
                continue
            s["fact_ids"] = [f for f in s["fact_ids"] if f != fid]
            fixes.append({"id": s["id"], "section": key, "fact_id": fid})
    return page, fixes


_SENT = re.compile(r"(?<=[.!?])\s+")


def trim_role_cards(page: dict, tone: list[dict] | None, blocking) -> tuple[dict, list[dict], list[dict]]:
    """(page, the findings left, the trims as [{role, removed, evidence}])."""
    cards = page.get("role_cards") or []
    body = squash(" ".join(s.get("text") or "" for sec in page.get("sections") or []
                           for s in sec.get("sentences") or []))
    page = copy.deepcopy(page)
    left, trims = [], []
    for f in tone or []:
        ev = squash((f or {}).get("evidence"))
        hit = None
        if ev and is_blocking(f or {}, blocking) and ev not in body:
            hit = next((c for c in page.get("role_cards") or [] if ev in squash(c.get("text"))), None)
        if hit is None:
            left.append(f)
            continue
        parts = _SENT.split(str(hit.get("text") or ""))
        gone = [p for p in parts if ev in squash(p)] or parts
        hit["text"] = " ".join(p for p in parts if p not in gone).strip()
        trims.append({"role": hit.get("role"), "removed": gone, "evidence": f.get("evidence")})
    return page, left, trims

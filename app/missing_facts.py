"""ONE missing-facts card before Write (the user 2026-12-04). pipeline/create.py stops before
Write with an exception of kind missing_facts whose evidence lists each missing top fact
{key, label, authority, question}. The card asks each question with its own answer field.

apply(root, slug, card, answers)
  - an answer to an IU field becomes a brief fact (data/briefs/<slug>.yaml) under the default
    role (System), in the user's own words: never changed, never invented
  - an empty answer to an IU field stays a gap the user accepts by saving: the build goes on
    without it. An outside-world fact (authority external) is only shown: it can't be typed in
    and is never accepted here; the agents keep researching it (pipeline/create.py stops for
    this card only while an IU field is missing)
  - the card is closed; the caller starts the create run again
Nothing is written when an answer is refused (too long, markup).
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

from app import briefs
from pipeline.decisions import append_decision, load_decisions, open_exceptions

MAX_LEN = 300
_MARKUP = re.compile(r"[<>`]|\[[^\]]*\]\(")


def fields_of(card: dict) -> list[dict]:
    ev = card.get("evidence") if isinstance(card.get("evidence"), dict) else {}
    return [f for f in ev.get("fields") or [] if isinstance(f, dict) and f.get("key")]


def _check(answers: dict, fields: list[dict]) -> dict:
    out = {}
    for f in fields:
        text = " ".join(str(answers.get(f["key"]) or "").split())
        if not text or f.get("authority") == "external":
            continue
        if len(text) > MAX_LEN or _MARKUP.search(text):
            raise ValueError(f"{f.get('label') or f['key']}: one plain answer, at most "
                             f"{MAX_LEN} characters, no markup")
        out[f["key"]] = text
    return out


def role_for(root: Path, slug: str) -> str:
    """The role an answer is saved under: the existing brief's role (one role per brief), else
    the default role set under System."""
    old = briefs.load_brief(Path(root), slug)
    return (old or {}).get("provided_by") or briefs.default_role(root)


def _save_brief(root: Path, slug: str, answers: dict, who: str) -> None:
    fact_fields = yaml.safe_load((root / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    old = briefs.load_brief(root, slug)
    if old is None and (root / "data" / "briefs" / f"{slug}.yaml").exists():
        raise ValueError(f"data/briefs/{slug}.yaml can't be read; fix it before adding answers")
    rows = {k: [{"model": None, "text": v}] for k, v in answers.items()}
    if old:
        fields = {k: list(v or []) for k, v in (old.get("fields") or {}).items()}
        for k, r in rows.items():
            fields[k] = r                 # the user's answer replaces what the brief said
        briefs.edit_brief(root, {**old, "fields": fields}, photos={}, fact_fields=fact_fields,
                          who=who)
        return
    prog = next((p for p in (yaml.safe_load((root / "config" / "programmes.yaml")
                                            .read_text(encoding="utf-8")) or {}).get("programmes") or []
                 if p.get("slug") == slug), {})
    brief = {"programme": slug, "name": prog.get("name") or slug, "degree": prog.get("degree") or "",
             "provided_by": briefs.default_role(root), "provided_at": date.today().isoformat(),
             "fields": rows, "images": {"mode": "none"}}
    briefs.save_brief(root / "data" / "briefs", brief, fact_fields,
                      briefs.load_roles(root / "config" / "briefs.yaml"))
    append_decision(root / "data" / "decisions", slug, step="define", subject="brief",
                    action="edit_brief", who=who,
                    reason="The user answered the missing-facts card: a new programme brief.",
                    evidence={"added": sorted(rows), "brief": f"data/briefs/{slug}.yaml"})


def apply(root: Path, slug: str, card: dict, answers: dict, *, who: str) -> dict:
    """Save the answers, accept the empty IU fields as gaps, close the card. Returns {saved,
    gaps}. who is required: only the card's Save click passes "user"."""
    root = Path(root)
    if card.get("id") not in {e["id"] for e in open_exceptions(
            load_decisions(root / "data" / "decisions", slug))}:
        raise ValueError("this card is already answered; reload the page")
    fields = fields_of(card)
    given = _check(answers or {}, fields)               # refuses before anything is written
    if given:
        _save_brief(root, slug, given, who)
    gaps = [f["key"] for f in fields if f["key"] not in given and f.get("authority") != "external"]
    dec_dir = root / "data" / "decisions"
    open_gaps = {(e.get("evidence") or {}).get("field") or
                 str(e.get("subject", "")).removeprefix("field:"): e
                 for e in open_exceptions(load_decisions(dec_dir, slug))
                 if e.get("exception_kind") == "top_fact_gap"}
    for key in gaps:
        e = open_gaps.get(key) or append_decision(
            dec_dir, slug, step="facts", subject=f"field:{key}", action="exception",
            exception_kind="top_fact_gap", reason=f"Top fact missing: {key}.",
            evidence={"field": key, "from": "missing_facts card"})
        append_decision(dec_dir, slug, step="facts", subject=f"field:{key}", action="resolve",
                        who=who, overrules=e["id"], evidence={"from": card.get("id")},
                        reason="Left empty in the missing-facts card: the page is built without "
                               "it and says nothing about it.")
    # an answered field's gap card is NOT closed here: a user resolve would count as "build
    # without it" (pipeline/build/loop.accepted_gaps); the next facts step settles it
    append_decision(dec_dir, slug, step=card.get("step") or "facts",
                    subject=card.get("subject") or "run:facts", action="resolve", who=who,
                    overrules=card["id"], evidence={"saved": sorted(given), "gaps": gaps},
                    reason=f"Saved {len(given)} answer(s) as brief facts; "
                           f"{len(gaps)} left as gap(s). The build goes on.")
    return {"saved": sorted(given, key=[f["key"] for f in fields].index), "gaps": gaps}


def covered_fields(exceptions: list[dict]) -> set[str]:
    """Fields an open missing-facts card already asks for: their single gap cards are folded
    into it (one card, the user 2026-12-04)."""
    return {f["key"] for e in exceptions or [] if e.get("exception_kind") == "missing_facts"
            for f in fields_of(e)}


def gap_field(e: dict) -> str:
    return (e.get("evidence") or {}).get("field") or str(e.get("subject", "")).removeprefix("field:")


def folded(e: dict, covered: set[str]) -> bool:
    """A single top-fact gap card that the open missing-facts card covers."""
    return e.get("exception_kind") == "top_fact_gap" and gap_field(e) in covered

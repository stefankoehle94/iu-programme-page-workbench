"""The user's feedback on a page (Workbench "Improve with the agent", the user 2026-12-04).

  wishes(root, slug) -> [{id, text, section}]   the page's wishes for the writer and reviser,
                                               from data/briefs/<slug>.yaml `instructions:`
  requested_fields(pages_dir, slug) -> [field]  fact fields the user asked for in the chat
                                               (data/pages/<slug>/feedback.jsonl): Create page
                                               researches them; never a value for the page

A wish is never a fact (app/briefs.add_instruction refuses numbers, prices, dates). The writer
and reviser get the wishes as `user_feedback` and say per wish what they changed
(`feedback_used`); the rationale names the feedback behind each change.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

FEEDBACK_FILE = "feedback.jsonl"


def wishes(root: Path, slug: str) -> list[dict]:
    path = Path(root) / "data" / "briefs" / f"{slug}.yaml"
    try:
        brief = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return []
    out = []
    for w in (brief.get("instructions") if isinstance(brief, dict) else None) or []:
        if isinstance(w, dict) and str(w.get("text") or "").strip():
            # a wish without a chat line gets an id from its text: stable when the list changes
            out.append({"id": str(w.get("feedback_id") or "wish_" + hashlib.sha256(
                str(w["text"]).strip().encode("utf-8")).hexdigest()[:8]),
                        "text": str(w["text"]).strip(), "section": str(w.get("scope") or "")})
    return out


def read_log(pages_dir: Path, slug: str) -> list[dict]:
    """Every line of the page's feedback log; a broken line is skipped, never guessed."""
    path = Path(pages_dir) / slug / FEEDBACK_FILE
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def requested_fields(pages_dir: Path, slug: str) -> list[str]:
    """Requested fields still open: a request ends once research found its fact (a later
    fact_request_done line); asked again after that, it is open again."""
    out: list[str] = []
    for row in read_log(pages_dir, slug):
        f = row.get("field")
        if not isinstance(f, str) or not f:
            continue
        if row.get("kind") == "fact_request" and f not in out:
            out.append(f)
        elif row.get("kind") == "fact_request_done" and f in out:
            out.remove(f)
    return out


def mark_done(pages_dir: Path, slug: str, fields: list[str]) -> None:
    """Research found these requested facts: their requests end (never researched again)."""
    if not fields:
        return
    from datetime import datetime, timezone
    path = Path(pages_dir) / slug / FEEDBACK_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with path.open("a", encoding="utf-8") as fh:
        for f in fields:
            fh.write(json.dumps({"at": at, "who": "pipeline", "kind": "fact_request_done",
                                 "field": f, "text": "found by Facts research"},
                                ensure_ascii=False) + "\n")


def applied(given: list[dict], used: dict) -> list[dict]:
    """Each wish with the change the writer or reviser said it made for it (None: none said)."""
    return [{**w, "change": used.get(w["id"])} for w in given]

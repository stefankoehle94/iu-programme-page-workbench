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
from pipeline.build.safe_path import segment   # no ../ in file paths (audit 2026-12-05)

FEEDBACK_FILE = "feedback.jsonl"


def retired_ids(root: Path, slug: str) -> set[str]:
    return {str(r.get("wish_id")) for r in read_log(Path(root) / "data" / "pages", slug)
            if r.get("kind") == "wish_retired"}


def retire(root: Path, slug: str, wish_id: str) -> None:
    """The user's Remove: the wish is retired in the page's log and the decision log; the
    brief keeps it (history is never deleted), but the writer no longer gets it."""
    if wish_id not in {w["id"] for w in wishes(root, slug)}:
        raise ValueError(f"no active wish {wish_id} for {slug}")
    from datetime import datetime, timezone
    from pipeline.decisions import append_decision
    path = Path(root) / "data" / "pages" / segment(slug) / FEEDBACK_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                             "who": "user", "kind": "wish_retired", "wish_id": wish_id,
                             "text": "removed in the Workbench"}, ensure_ascii=False) + "\n")
    append_decision(Path(root) / "data" / "decisions", slug, step="write",
                    subject=f"wish:{wish_id}", action="retire_wish",
                    reason="removed in the Workbench", who="user", evidence={"wish_id": wish_id})


def wishes(root: Path, slug: str, include_retired: bool = False) -> list[dict]:
    """The page's active wishes (retired ones only with include_retired)."""
    path = Path(root) / "data" / "briefs" / f"{segment(slug)}.yaml"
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
    seen: set = set()             # two identical hand-written wishes are one wish (one id)
    out = [w for w in out if not (w["id"] in seen or seen.add(w["id"]))]
    if not include_retired:
        # a retired id stays retired: a wish re-added by hand with the same text needs a new
        # feedback_id (a chat wish always gets one)
        gone = retired_ids(root, slug)
        out = [w for w in out if w["id"] not in gone]
    return out


def read_log(pages_dir: Path, slug: str) -> list[dict]:
    """Every line of the page's feedback log; a broken line is skipped, never guessed."""
    path = Path(pages_dir) / segment(slug) / FEEDBACK_FILE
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
    path = Path(pages_dir) / segment(slug) / FEEDBACK_FILE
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

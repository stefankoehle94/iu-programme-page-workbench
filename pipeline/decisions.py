"""Shared decision log (2026-12-02): data/decisions/<slug>.jsonl, one JSON object per line.

Every agent decision (who="pipeline") carries a plain-words reason and its evidence as data.
The user overrules afterwards (who="user", overrules=<decision id>). Exceptions are the only
things that wait for the user. Format: docs/decision_log.md. Used by facts, keywords, page
build/release and tracking.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import re

# a programme slug (or "_sources") that may become a file name: no "/", "..", spaces
SAFE_SLUG = re.compile(r"^[a-z0-9_][a-z0-9_-]{0,80}$")


def safe_slug(slug) -> str:
    """The slug, if it is safe as a file name; ValueError otherwise (code audit 2026-12-05:
    path traversal)."""
    if not isinstance(slug, str) or not SAFE_SLUG.match(slug):
        raise ValueError(f"not a valid programme slug: {slug!r}")
    return slug


STEPS = ("define", "research", "facts", "seo", "write", "variants", "interact", "tracking")
WHO = ("pipeline", "user")
EXCEPTION_KINDS = ("hard_fail_3x", "top_fact_gap", "unresolved_conflict", "ready_to_publish",
                   # Create-page run (2026-12-02): a step crashed, a step isn't built yet,
                   # or the build could not release the page (e.g. a required check not run)
                   "step_failed", "not_built", "release_blocked",
                   # top facts still missing before Write: ONE card asking for each (2026-12-04)
                   "missing_facts",
                   # keyword research: a paid volume call would exceed the budget cap
                   "budget_cap",
                   # refresh loop (IU · 7): volumes older than 30 days without approval,
                   # or a fetch that keeps failing
                   "stale_data",
                   # keyword research: a paid search-volume call waits for the user's
                   # approval in the Workbench (estimate, amount, keywords)
                   "spend_approval",
                   # a page with variations whose layout shift was not audited (no Chrome, a
                   # timeout, Lighthouse skipped): never blocks the release; the card's action
                   # is "Run Lighthouse again"
                   "layout_not_checked")
DECISIONS_DIR = Path(__file__).resolve().parent.parent / "data" / "decisions"


def _path(base_dir: Path, slug: str) -> Path:
    return Path(base_dir) / f"{safe_slug(slug)}.jsonl"


def load_decisions(base_dir: Path, slug: str) -> list[dict]:
    p = _path(base_dir, slug)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]


def load_decisions_safe(base_dir: Path, slug: str) -> tuple[list[dict] | None, str]:
    """(decisions, "") or (None, what is broken). For screens that read many logs at once:
    a broken line is reported, never silently skipped."""
    p = _path(base_dir, slug)
    if not p.exists():
        return [], ""
    rows = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            return None, f"data/decisions/{slug}.jsonl line {n} can't be read"
    return rows, ""


def append_decision(base_dir: Path, slug: str, *, step: str, subject: str, action: str,
                    reason: str, evidence: dict, who: str = "pipeline",
                    overrules: str | None = None, exception_kind: str | None = None,
                    at: str | None = None) -> dict:
    """Validate and append one decision. Raises ValueError and writes nothing if invalid."""
    problems = []
    if step not in STEPS:
        problems.append(f"step must be one of {STEPS}")
    if who not in WHO:
        problems.append(f"who must be one of {WHO}")
    if not str(subject or "").strip():
        problems.append("subject is empty")
    if not str(action or "").strip():
        problems.append("action is empty")
    if not str(reason or "").strip():
        problems.append("reason is empty: every decision needs a reason")
    if not isinstance(evidence, dict):
        problems.append("evidence must be a dict of data")
    if action == "exception" and exception_kind not in EXCEPTION_KINDS:
        problems.append(f"exception needs exception_kind in {EXCEPTION_KINDS}")
    existing = load_decisions(base_dir, slug)
    if overrules and overrules not in {d["id"] for d in existing}:
        problems.append(f"overrules unknown decision {overrules!r}")
    if problems:
        raise ValueError("; ".join(problems))
    at = at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rec = {"at": at, "slug": slug, "step": step, "subject": str(subject), "action": action,
           "reason": reason.strip(), "evidence": evidence, "who": who}
    if overrules:
        rec["overrules"] = overrules
    if exception_kind:
        rec["exception_kind"] = exception_kind
    blob = json.dumps([rec, len(existing)], ensure_ascii=False, sort_keys=True)
    rec["id"] = "d_" + hashlib.sha1(blob.encode(), usedforsecurity=False).hexdigest()[:12]
    p = _path(base_dir, slug)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def latest(decisions: list[dict]) -> dict[str, dict]:
    """The decision that counts now, per subject (later lines win; a user overrule is later).
    Exceptions and their 'resolve' lines are about the exception, not the subject: skipped."""
    out: dict[str, dict] = {}
    exc_ids = {d["id"] for d in decisions if d["action"] == "exception"}
    for d in decisions:
        about_exception = d["action"] == "exception" or (
            d["action"] == "resolve" and d.get("overrules") in exc_ids)
        if not about_exception:
            out[d["subject"]] = d
    return out


def open_exceptions(decisions: list[dict]) -> list[dict]:
    """Exceptions no later decision has overruled (resolved)."""
    closed = {d["overrules"] for d in decisions if d.get("overrules")}
    return [d for d in decisions if d["action"] == "exception" and d["id"] not in closed]

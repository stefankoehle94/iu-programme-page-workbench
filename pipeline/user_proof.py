"""The user approves a link as proof (the user 2026-12-07, F24 → F25: "I just need to be able to
past the link thats it also dont care about the sentence").

The user pastes the page's address (and maybe a note) and clicks once. Nothing is fetched or
uploaded, so sites that block robots work too. What it does, all in the decision log
(who = user, with link, date and note):

- closes the open top-fact gap of that field (a user resolve), and the build counts the field
  as accepted (pipeline/build/loop.accepted_gaps), so the page can go green;
- writes NO fact: the page states nothing new about the field, nothing is derived from the
  link, its label or its address (never invent). It is "approved by the user, not
  machine-checked", never "verified";
- withdraw undoes it: the gap counts again at the next build.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

from pipeline.decisions import append_decision, load_decisions, open_exceptions

PREFIX = "userlink:"     # source ids of facts from F24 approvals (cut by F25; purged on the next facts run)
APPROVE = "approve_link"
WITHDRAW = "withdraw_link"


def _host(url: str) -> str:
    try:
        return (urlsplit(url.strip()).hostname or "").lower()
    except ValueError:
        return ""


def host_note(url: str, hosts: list[str]) -> str | None:
    """A plain warning when the link's site is not one listed to prove this field (the user
    may still approve it); None when it is."""
    if _host(url) in {h.lower() for h in hosts or []}:
        return None
    return (f"{_host(url) or 'This site'} is not one of the sites listed to prove this fact. "
            "You can still approve it; it is saved as your approval, not as a checked source.")


def _field_of(e: dict) -> str:
    return (e.get("evidence") or {}).get("field") or str(e.get("subject") or "").removeprefix("field:")


def approve(decisions_dir: Path, slug: str, *, field: str, url: str, note: str = "") -> dict:
    """Log the user's approval and close the field's open top-fact gap. ValueError (nothing
    written) when the field or a http(s) address is missing."""
    url, field, note = (url or "").strip(), (field or "").strip(), (note or "").strip()
    problems = []
    if not field:
        problems.append("no fact named")
    if urlsplit(url).scheme not in ("http", "https") or not _host(url):
        problems.append("the address must start with https://")
    if problems:
        raise ValueError("; ".join(problems))
    why = f"the user approved {url} as proof (not machine-checked)"
    resolves = [append_decision(decisions_dir, slug, step=e["step"], subject=e["subject"],
                                action="resolve", who="user", reason=why, evidence={"url": url},
                                overrules=e["id"])["id"]
                for e in open_exceptions(load_decisions(decisions_dir, slug))
                if e.get("exception_kind") == "top_fact_gap" and _field_of(e) == field]
    return append_decision(decisions_dir, slug, step="facts", subject=f"field:{field}",
                           action=APPROVE, who="user", reason=note or why,
                           evidence={"field": field, "url": url, "note": note,
                                     "resolves": resolves})


def withdraw(decisions_dir: Path, slug: str, approval_id: str) -> dict:
    return append_decision(decisions_dir, slug, step="facts", subject="user proof",
                           action=WITHDRAW, who="user", reason="the user withdrew the approval",
                           evidence={"approval_id": approval_id})


def _withdrawn(decisions: list[dict]) -> set:
    return {(d.get("evidence") or {}).get("approval_id") for d in decisions
            if d.get("action") == WITHDRAW and d.get("who") == "user"}


def active(decisions: list[dict]) -> list[dict]:
    """The newest not-withdrawn user approval per field."""
    gone = _withdrawn(decisions)
    per_field: dict[str, dict] = {}
    for d in decisions:
        ev = d.get("evidence") or {}
        if d.get("action") == APPROVE and d.get("who") == "user" and d.get("id") not in gone \
                and ev.get("field") and ev.get("url"):
            per_field[ev["field"]] = d
    return list(per_field.values())


def withdrawn_resolves(decisions: list[dict]) -> set[str]:
    """The resolve lines of withdrawn approvals: they no longer accept the gap."""
    gone = _withdrawn(decisions)
    return {r for d in decisions if d.get("action") == APPROVE and d.get("id") in gone
            for r in (d.get("evidence") or {}).get("resolves") or []}


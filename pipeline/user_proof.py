"""User-approved proof by link (the user 2026-12-07, F24: "no past the link let the user approve
that this is correct save it as users approved check it off as green").

The user pastes the page's address AND types the exact statement the page makes for one field.
Nothing is fetched or uploaded, so sites that block robots work too. The approval is a line in
the decision log (who = user, with link, date and note); every facts run turns the newest
approval per field into a fact that is approved by the user and NOT machine-checked:

- status "approved", decided_by "user": the pipeline never re-decides it and it wins conflicts
  (pipeline.fact_decide.auto_decide), so the gap closes and the checks can turn green.
- value = quote = the user's statement, word for word: nothing is invented or guessed.
- source_id "userlink:<decision id>", source.publisher says "approved by the user, not
  machine-checked". It is never called verified. Like every source detail it stays off the
  visitor page.
- Undo: a withdraw line; the next facts run drops the fact and the gap comes back.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from pipeline.decisions import append_decision

PREFIX = "userlink:"
PROOF = "user_approved_link"
APPROVE = "approve_link"
WITHDRAW = "withdraw_link"
PUBLISHER = "Approved by the user from this link (not machine-checked)"
MAX_STATEMENT = 500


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


def approve(decisions_dir: Path, slug: str, *, field: str, statement: str, url: str,
            note: str = "") -> dict:
    """Log the user's approval. ValueError (nothing written) when something is missing."""
    statement, url, field = (statement or "").strip(), (url or "").strip(), (field or "").strip()
    problems = []
    if not field:
        problems.append("no fact named")
    if not statement:
        problems.append("type the statement the page makes")
    elif len(statement) > MAX_STATEMENT:
        problems.append(f"the statement is longer than {MAX_STATEMENT} characters")
    if urlsplit(url).scheme not in ("http", "https") or not _host(url):
        problems.append("the address must start with https://")
    if problems:
        raise ValueError("; ".join(problems))
    return append_decision(decisions_dir, slug, step="facts", subject=f"field:{field}",
                           action=APPROVE, who="user",
                           reason=note.strip() or "the user approved this page as proof",
                           evidence={"field": field, "statement": statement, "url": url,
                                     "note": note.strip()})


def withdraw(decisions_dir: Path, slug: str, approval_id: str) -> dict:
    return append_decision(decisions_dir, slug, step="facts", subject="user proof",
                           action=WITHDRAW, who="user", reason="the user withdrew the approval",
                           evidence={"approval_id": approval_id})


def active(decisions: list[dict]) -> list[dict]:
    """The newest not-withdrawn user approval per field, oldest field first."""
    gone = {(d.get("evidence") or {}).get("approval_id") for d in decisions
            if d.get("action") == WITHDRAW and d.get("who") == "user"}
    per_field: dict[str, dict] = {}
    for d in decisions:
        ev = d.get("evidence") or {}
        if d.get("action") == APPROVE and d.get("who") == "user" and d.get("id") not in gone \
                and ev.get("field") and ev.get("statement") and ev.get("url"):
            per_field[ev["field"]] = d
    return list(per_field.values())


def facts_for(slug: str, decisions: list[dict], fields: list[dict]) -> list[dict]:
    by_key = {f["key"]: f for f in fields or []}
    out = []
    for d in active(decisions):
        ev = d["evidence"]
        spec = by_key.get(ev["field"])
        if spec is None:                   # a field this programme doesn't have: no fact
            continue
        h = hashlib.sha1(f"{d['id']}|{ev['statement']}".encode(), usedforsecurity=False).hexdigest()[:8]
        out.append({"id": f"f_user_{ev['field']}_{h}", "field": ev["field"],
                    "value": ev["statement"], "quote": ev["statement"],
                    "source_id": f"{PREFIX}{slug}:{d['id']}", "model": None, "tier": "user",
                    "authority": spec.get("authority"), "layer": "programme", "scope": "",
                    "programme": slug, "status": "approved", "decided_by": "user",
                    "proof": PROOF, "url": ev["url"], "approved_at": d.get("at"),
                    "decision": "approve", "decision_reason": d.get("reason"),
                    "source": {"url": ev["url"], "publisher": PUBLISHER,
                               "retrieved_at": d.get("at"), "note": ev.get("note") or ""}})
    return out


def add_to_doc(doc: dict, decisions: list[dict], fields: list[dict], slug: str) -> dict:
    """The fact file with this run's user-approved facts (earlier ones dropped first, so a
    withdrawn approval leaves no fact behind). Gaps are recomputed by auto_decide."""
    keep = [f for f in doc.get("facts") or [] if not str(f.get("source_id", "")).startswith(PREFIX)]
    return {**doc, "facts": keep + facts_for(slug, decisions, fields)}


def proof_hash(root: Path, source_id: str) -> str | None:
    """The stale check's hash for a user-approved link: of its statement and address while the
    approval is active, None once withdrawn (so a page built on it shows as stale)."""
    from pipeline.build.safe_path import segment
    from pipeline.decisions import load_decisions
    try:
        slug, approval = source_id.removeprefix(PREFIX).split(":", 1)
        slug = segment(slug)
    except ValueError:
        return None
    d = next((a for a in active(load_decisions(Path(root) / "data" / "decisions", slug))
              if a["id"] == approval), None)
    if d is None:
        return None
    ev = d["evidence"]
    return hashlib.sha256(f"{ev['statement']}|{ev['url']}".encode(), usedforsecurity=False).hexdigest()


def is_user_fact(fact: dict) -> bool:
    return str(fact.get("source_id", "")).startswith(PREFIX) and fact.get("proof") == PROOF \
        and fact.get("decided_by") == "user"


def source_urls(facts: list[dict]) -> dict:
    return {f["source_id"]: f["url"] for f in facts or [] if is_user_fact(f) and f.get("url")}

"""The user's accepted checks (Control relaying IU · 1–3, 2026-12-03): an "accept" on an open
check is honoured by the build until the page's content inputs (facts, keyword map) change.

    inputs_fingerprint(facts_path, keyword_path) -> "sha256:…"
    accepted_checks(decisions, page_id, inputs, *, prev_inputs=None, prev_built_at=None,
                    build_cfg=None) -> [{name, decision_id, reason}]

A decision counts when it is the latest on subject "check:<name>", who "user", action "accept",
evidence.page is this page (or missing), and
  - evidence.inputs equals the current fingerprint, or
  - it has no evidence.inputs, was made after the last build, and that build had the same
    fingerprint (the Workbench accepts what it was shown).
With build_cfg, only checks whose config check_fixes action is an accept_* button can be
accepted: a gate like claims_cited never is.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path


def inputs_fingerprint(facts_path: Path, keyword_path: Path) -> str:
    h = hashlib.sha256()
    for p in (Path(facts_path), Path(keyword_path)):
        h.update(p.name.encode())
        h.update(p.read_bytes() if p.is_file() else b"<missing>")
    return "sha256:" + h.hexdigest()


def _when(text) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def _acceptable(build_cfg: dict | None) -> set[str] | None:
    if build_cfg is None:
        return None
    fixes = build_cfg.get("check_fixes") or {}
    return {name for name, fix in fixes.items()
            if str(((fix or {}).get("action") or {}).get("button", "")).startswith("accept_")
            or any(str(a.get("button", "")).startswith("accept_") for a in fix.get("also") or [])}


def page_text_fingerprint(text: str | None) -> str | None:
    if not text:
        return None
    return "sha256:" + hashlib.sha256(" ".join(text.split()).encode()).hexdigest()


def accepted_checks(decisions: list[dict], page_id: str, inputs: str, *,
                    prev_inputs: str | None = None, prev_built_at: str | None = None,
                    prev_text: str | None = None, build_cfg: dict | None = None) -> list[dict]:
    """Entries {name, decision_id, reason, scope, fingerprint}. scope "page_text" (config
    check_fixes accept_scope): the accept names the previous page text; the build keeps it only
    if the new page has that same text (see loop.build_page)."""
    allowed = _acceptable(build_cfg)
    latest: dict[str, dict] = {}
    for d in decisions or []:
        subject = str(d.get("subject") or "")
        if subject.startswith("check:"):
            latest[subject] = d                       # file order = time order
    out = []
    prev_at = _when(prev_built_at) if prev_built_at else None
    for subject, d in latest.items():
        name, ev = subject.removeprefix("check:"), d.get("evidence") or {}
        if d.get("who") != "user" or d.get("action") != "accept":
            continue
        if ev.get("page") not in (None, page_id):
            continue
        if allowed is not None and name not in allowed:
            continue
        scope = (((build_cfg or {}).get("check_fixes") or {}).get(name) or {}).get(
            "accept_scope", "inputs")
        want = prev_text if scope == "page_text" else inputs
        if ev.get("inputs"):
            ok = want is not None and ev["inputs"] == want
        else:
            at = _when(d.get("at"))
            ok = (prev_inputs == inputs and prev_at is not None and at is not None
                  and at >= prev_at)
        if ok:
            out.append({"name": name, "decision_id": d.get("id"), "reason": d.get("reason"),
                        "scope": scope, "fingerprint": want})
    return out

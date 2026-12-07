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
Every check can be accepted (the user 2026-12-07: resolve or accept) except the fact-correctness
gates in config/settings.yaml never_accept (claims_cited, ...): a wrong or unproven fact on the page is fixed, never
accepted. An accept that also names evidence.page_text
holds only while the page text is that text (loop.build_page).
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


# The checks about a wrong or unproven fact on the page (the user 2026-12-07: "fact errors must be
# fixed"): Resolve only, never "Accept with a reason". Every other check can be accepted. The list
# is config/settings.yaml `never_accept` (not build.yaml: that file is prompt-gated). A missing or
# invalid list falls back to this one, never to "everything can be accepted".
FACT_ERRORS = ("claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported",
               "external_framing", "same_facts_every_view", "no_risk_stats", "price_label")
SETTINGS = Path(__file__).resolve().parents[2] / "config" / "settings.yaml"


def never_accept(settings_path: Path | None = None) -> set[str]:
    from pipeline.util import load_yaml
    try:
        listed = load_yaml(settings_path or SETTINGS).get("never_accept")
    except Exception:                                  # noqa: BLE001 - any broken config: the default
        listed = None
    if not isinstance(listed, list) or not listed or not all(isinstance(x, str) and x for x in listed):
        return set(FACT_ERRORS)
    return set(listed)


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
    blocked = never_accept()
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
        if name in blocked:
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
                        "scope": scope, "fingerprint": want,
                        **({"page_text": ev["page_text"]} if ev.get("page_text") else {})})
    return out

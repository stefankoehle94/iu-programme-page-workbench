"""Which interests are live for a programme (spec §6.8, decision 10).

data/pages/<slug>/live_variants.json = {"interests": [..], "approved": {interest: sha256}}: the
segments whose personalised view the user approved. The approval is for one text: `approved`
holds, per interest, a hash of the hook text and the move/model order rule at the time of
"Mark live". An interest whose hook or rule changed since (a rebuild, a refresh, a promoted
version) is no longer live: it is served the default view until it is marked live again. An
older file without `approved` (or an interest with no hash in it) stays as it was. An interest not
listed is served the default view. A missing, unreadable or malformed file means none is live
(never an error, never everything).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

FILE = "live_variants.json"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def approval_hash(page, interest: str) -> str | None:
    """What "Mark live" approves for one interest: its hook text and its move/model order rule
    (variants.rules). None when the page has no hook for it."""
    variants = page.get("variants") if isinstance(page, dict) else None
    if not isinstance(variants, dict):
        return None
    alts = (((variants.get("slots") or {}).get("hero_hook") or {}).get("alternatives") or {})
    hook = alts.get(interest) if isinstance(alts, dict) else None
    if not isinstance(hook, dict):
        return None
    rule = (variants.get("rules") or {}).get(interest)
    blob = json.dumps({"hook": hook.get("text"), "rule": rule}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _read_doc(folder: Path) -> tuple[set[str] | None, dict[str, str]]:
    """(marked interests or None, approved hashes) exactly as the file says."""
    try:
        doc = json.loads((Path(folder) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, {}
    items = doc.get("interests") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        return None, {}
    approved = doc.get("approved")
    approved = {k: v for k, v in approved.items() if isinstance(k, str) and isinstance(v, str)} \
        if isinstance(approved, dict) else {}
    return {i for i in items if isinstance(i, str)}, approved


def _page(folder: Path):
    try:
        return json.loads((Path(folder) / "page.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def changed_live(folder: Path) -> set[str]:
    """Interests marked live whose hook or rule changed since (no longer live: default is served)."""
    marked, approved = _read_doc(folder)
    page = _page(folder) if approved else None
    return {i for i in marked or () if i in approved and approval_hash(page, i) != approved[i]}


def read_live(folder: Path) -> set[str] | None:
    """The interests served as live in one page folder (marked, and unchanged since they were
    marked); None when there is no usable file."""
    marked, _ = _read_doc(folder)
    if marked is None:
        return None
    return marked - changed_live(folder)


def live_segments(root: Path, slug: str) -> set[str]:
    """Live interests of one programme; empty when the slug is not a plain slug or no file."""
    if not isinstance(slug, str) or not SLUG.fullmatch(slug):
        return set()
    return read_live(Path(root) / "data" / "pages" / slug) or set()


def set_live(root: Path, slug: str, interest: str, live: bool) -> set[str]:
    """Mark one interest live (or not) for a programme and return the new live set.
    ValueError with a plain reason, and nothing written, when the slug or interest is not a plain
    name, or the page has no personalised hero_hook for that interest (default is always live)."""
    if not isinstance(slug, str) or not SLUG.fullmatch(slug):
        raise ValueError(f"not a valid programme slug: {slug!r}")
    if not isinstance(interest, str) or not re.fullmatch(r"[a-z0-9_]+", interest) or interest == "default":
        raise ValueError(f"not an interest that can be marked live: {interest!r}")
    folder = Path(root) / "data" / "pages" / slug
    try:
        page = json.loads((folder / "page.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"this page's page.json can't be read ({type(e).__name__})") from e
    hooks = ((((page.get("variants") or {}).get("slots") or {}).get("hero_hook") or {})
             .get("alternatives") or {}) if isinstance(page, dict) else {}
    if interest not in hooks:
        raise ValueError(f"this page has no version for the interest {interest}")
    doc: dict = {}
    try:
        old = json.loads((folder / FILE).read_text(encoding="utf-8"))
        if isinstance(old, dict):
            doc = old
    except (OSError, ValueError):
        pass
    marked, approved = _read_doc(folder)
    new = ((marked or set()) | {interest}) if live else ((marked or set()) - {interest})
    doc["interests"] = sorted(new)
    if live:
        approved[interest] = approval_hash(page, interest)
    else:
        approved.pop(interest, None)
    doc["approved"] = {k: v for k, v in sorted(approved.items()) if k in new}
    tmp = folder / (FILE + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, folder / FILE)
    return new - changed_live(folder)

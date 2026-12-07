"""Which interests are live for a programme (spec §6.8, decision 10).

data/pages/<slug>/live_variants.json = {"interests": [..]}: the segments whose personalised view
the user approved. An interest not listed is served the default view. A missing, unreadable or
malformed file means none is live (never an error, never everything).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

FILE = "live_variants.json"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def read_live(folder: Path) -> set[str] | None:
    """The live interests in one page folder; None when there is no usable file."""
    try:
        doc = json.loads((Path(folder) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    items = doc.get("interests") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        return None
    return {i for i in items if isinstance(i, str)}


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
    current = read_live(folder) or set()
    new = (current | {interest}) if live else (current - {interest})
    doc["interests"] = sorted(new)
    tmp = folder / (FILE + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, folder / FILE)
    return new

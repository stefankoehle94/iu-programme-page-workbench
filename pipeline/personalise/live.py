"""Which interests are live for a programme (spec §6.8, decision 10).

data/pages/<slug>/live_variants.json = {"interests": [..]}: the segments whose personalised view
the user approved. An interest not listed is served the default view. A missing, unreadable or
malformed file means none is live (never an error, never everything).
"""
from __future__ import annotations

import json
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

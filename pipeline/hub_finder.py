"""Find a programme's own iu.de page when config/programmes.yaml has no hub_url (the user
2026-12-04: "We should not need an existing page to create a new one").

iu.de's navigation (in every saved iu.de page) links each programme as /bachelor/<x>/ or
/master/<x>/ with the programme's name as link text. A link counts when its text IS the
programme's full name ("(B.Sc.)"-style suffixes and counts ignored; a name that merely
contains it, e.g. "Wirtschafts<name>", never matches) and its level matches the degree (config
fact_fields.yaml degree_levels: B.* -> bachelor, M.* -> master; unknown degree -> both).
Exactly one URL -> picked; none or several -> no page, never a guess. The result names every
candidate and the reason, for the decision log.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

HOST = "www.iu.de"
LEVEL_PATH = re.compile(r"^/(bachelor|master)/[a-z0-9-]+/$")
MAX_PAGES = 3          # the navigation is the same on every page; a few pages are enough


def _norm(text: str) -> str:
    text = re.sub(r"\([^)]*\)", " ", text or "")          # "(B.Sc.)", "(7)"
    return re.sub(r"\s+", " ", text).strip().casefold()


def _level(degree: str | None) -> str | None:
    from pipeline.facts import degree_level
    return degree_level(degree or "")


def _nav_pages(sources_dir: Path) -> list[tuple[str, str]]:
    """(url, html) of saved iu.de pages, navigation pages first."""
    base, found = Path(sources_dir), []
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        mp, hp = d / "meta.json", d / "snapshot.html"
        if not (mp.exists() and hp.exists()):
            continue
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
        except ValueError:
            continue
        url = meta.get("url") or ""
        if urlsplit(url).netloc.lower() == HOST:
            found.append((meta.get("role") != "navigation", d.name, url, hp))
    return [(url, hp.read_text(encoding="utf-8")) for _, _, url, hp in sorted(found)[:MAX_PAGES]]


def find_hub(programme: dict, sources_dir: Path) -> dict:
    """{url: str|None, candidates: [{url, text, level}], reason}."""
    # the full name only: a short name may equal another programme's full name
    names = {_norm(programme.get("name") or "")} - {""}
    level = _level(programme.get("degree"))
    pages = _nav_pages(sources_dir)
    if not pages:
        return {"url": None, "candidates": [],
                "reason": "no saved iu.de page, so no navigation to search"}
    cands: dict[str, dict] = {}
    for page_url, html in pages:
        for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
            url = urljoin(page_url, a["href"]).split("#")[0].split("?")[0]
            parts = urlsplit(url)
            m = LEVEL_PATH.match(parts.path)
            if parts.netloc.lower() != HOST or not m:
                continue
            if _norm(a.get_text(" ")) in names:
                cands.setdefault(url, {"url": url, "text": a.get_text(" ", strip=True),
                                       "level": m.group(1)})
    candidates = sorted(cands.values(), key=lambda c: c["url"])
    fits = [c for c in candidates if level is None or c["level"] == level]
    where = f"{level} pages" if level else "bachelor and master pages (degree level unknown)"
    if len(fits) == 1:
        return {"url": fits[0]["url"], "candidates": candidates,
                "reason": f"the only iu.de navigation link named {programme.get('name')!r} "
                          f"among {where}"}
    if not fits:
        why = f"no iu.de navigation link is named {programme.get('name')!r} among {where}"
    else:
        why = (f"{len(fits)} iu.de navigation links are named {programme.get('name')!r} among "
               f"{where}; not guessed")
    return {"url": None, "candidates": candidates, "reason": why}

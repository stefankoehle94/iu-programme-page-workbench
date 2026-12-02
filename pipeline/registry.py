"""The pages of the Workbench: ONE overview per programme (scope reduced 2026-12-02, the user).

Read-only and derived: config/programmes.yaml + the build report on disk. No file of its own,
no switches, no tree (the tree registry is in tag before-reset-2026-12-02).

  programmes(root) -> [{slug, name, degree, origin, synced, broken}]
  pages(slug, page_type=None, root) -> [entry]   (one overview entry, [] for an unknown slug)
  get(page_id, root) -> entry | None ;  children(page_id, root) -> []
  requests(slug, root) -> [request] ;  buildable(entry) -> True
entry = {id, programme, page_type, parent, scope, label, origin {kind, url}, request, switch,
         build (None = not built, else {status, score, path, built_at, rounds, report_path,
         stale, stale_reason, stale_sources}), tracking}
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


class RegistryBroken(ValueError):
    """Kept for callers that catch it; a derived registry has no file to break."""


def _programmes_cfg(root) -> list[dict]:
    """config/programmes.yaml of this root; a root without one has no programmes (never a
    crash: the Workbench lists what it can read)."""
    p = Path(root) / "config/programmes.yaml"
    if not p.is_file():
        return []
    return list((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("programmes") or [])


def _entry(prog: dict, root: Path) -> dict:
    from pipeline.build.command import _build_status
    from pipeline.build.request import load_page_types, make_request, request_id
    req = make_request(prog["slug"], page_types=load_page_types(root))
    rid = request_id(req)
    url = prog.get("hub_url") or None
    return {"id": rid, "programme": prog["slug"], "page_type": "overview", "parent": None,
            "scope": "", "label": prog.get("name", prog["slug"]),
            "origin": {"kind": "iu.de" if url else "request", "url": url}, "request": req,
            "switch": {"build": "on", "who": "pipeline", "at": None,
                       "reason": "the overview is always built"},
            "build": _build_status(root / "data" / "pages" / prog["slug"], root),
            "tracking": {"data-page-type": "overview", "data-request-id": rid}}


def programmes(root=ROOT) -> list[dict]:
    return [{"slug": p["slug"], "name": p.get("name", p["slug"]), "degree": p.get("degree"),
             "origin": "iu.de" if p.get("hub_url") else "request", "synced": True,
             "broken": False} for p in _programmes_cfg(root)]


def pages(slug: str, page_type: str | None = None, root=ROOT) -> list[dict]:
    root = Path(root)
    prog = next((p for p in _programmes_cfg(root) if p.get("slug") == slug), None)
    if prog is None or page_type not in (None, "overview"):
        return []
    return [_entry(prog, root)]


def get(page_id: str, root=ROOT) -> dict | None:
    slug = str(page_id or "").split("__", 1)[0]
    return next((e for e in pages(slug, root=root) if e["id"] == page_id), None)


def children(page_id: str, root=ROOT) -> list[dict]:
    return []


def requests(slug: str, only_on: bool = True, root=ROOT) -> list[dict]:
    return [copy.deepcopy(e["request"]) for e in pages(slug, root=root)]


def buildable(entry: dict) -> bool:
    return True


def sync(slug: str, root=ROOT) -> dict:
    """Compatibility: the registry is derived, so syncing only reads."""
    prog = next((p for p in programmes(root) if p["slug"] == slug), None)
    if prog is None:
        raise ValueError(f"programme '{slug}' is not in config/programmes.yaml")
    return {"programme": prog, "pages": pages(slug, root=root)}

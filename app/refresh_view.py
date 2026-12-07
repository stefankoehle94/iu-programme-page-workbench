"""Workbench side of the 24h freshness loop (IU · 7 owns pipeline/refresh.py; contract
2026-12-02): publishing a refreshed version, whether it is ready, and the last run line.
While pipeline/refresh.py is not on main, both say so instead of guessing."""
from __future__ import annotations

from app.exception_view import merge_causes, when as plain


def refresh_api():
    """(last_checked, promote_version) from pipeline.refresh, or (None, None)."""
    try:
        from pipeline import refresh
    except ImportError:
        return None, None
    return getattr(refresh, "last_checked", None), getattr(refresh, "promote_version", None)


# The user, 2026-12-02: no CMS is connected, so "Publish" must say plainly what it does.
LOCAL_PUBLISH = ("Local only: marks this version as live inside the Workbench (the copy in "
                 "data/pages/<slug>/, used by the local preview and the A/B tests). The old "
                 "version is archived and the click is logged. Nothing is published to iu.de "
                 "or any CMS.")


def refreshed_versions(open_exc: list[dict]) -> list[dict]:
    """Open 'new version ready' exceptions written by the refresh loop."""
    return [e for e in open_exc if str(e.get("subject", "")).startswith("refresh:")
            and e.get("exception_kind") == "ready_to_publish"]


def publish_version(slug: str, version: str, root, promote_version) -> None:
    """Publish a refreshed version (promote_version logs who=user action=publish). Any problem
    becomes a RuntimeError with a plain message; the version must exist on disk."""
    import re
    from pathlib import Path
    if promote_version is None:
        raise RuntimeError("Publishing a refreshed version is not available yet "
                           "(pipeline/refresh.py is not on main).")
    if not re.fullmatch(r"[\w.-]+", version or "") or version.startswith("."):
        raise RuntimeError(f"not a valid version name: {version!r}")
    if not (Path(root) / "data" / "pages" / slug / "versions" / version).is_dir():
        raise RuntimeError(f"no such version: data/pages/{slug}/versions/{version}")
    try:
        promote_version(slug, version, root)
    except Exception as e:           # noqa: BLE001 - shown to the user, never a crash
        raise RuntimeError(f"Publishing failed: {e}") from e


# Control 2026-12-02: these concern keyword volume spend, not the page's correctness.
NOT_BLOCKING_PUBLISH = ("ready_to_publish", "spend_approval", "stale_data", "budget_cap",
                        "layout_not_checked")      # the layout was not audited: said, not a block


def version_ready(root, slug: str, version: str, open_exc: list[dict],
                  card: dict) -> tuple[bool, list[str]]:
    """Control decision 2026-12-02: offer 'Publish this version' only when that version is
    itself ready: its build released it, and no other exception is open for the page.
    Returns (ready, reasons it isn't)."""
    import json
    from pathlib import Path
    path = Path(root) / "data" / "pages" / slug / "versions" / str(version) / "report.json"
    try:
        rep = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, [f"no readable report for this version ({path.name} missing)"]
    reasons = []
    if not isinstance(rep, dict):
        rep = {}
    dec = rep.get("decision") if isinstance(rep.get("decision"), dict) else {}
    status = rep.get("status") or dec.get("status")
    if status != "auto_released":
        reasons.append("This version was not released: "
                       + (dec.get("reason") or f"build status {status or 'unknown'}"))
    for e in merge_causes(open_exc):           # one line per cause
        if e.get("id") != card.get("id") and e.get("exception_kind") not in (
                NOT_BLOCKING_PUBLISH):
            reasons.append(f"Still open: {e.get('reason') or e.get('exception_kind') or 'an exception'}")
    return not reasons, reasons


def last_run_line(runs_dir, slug: str) -> str:
    """Newest run for this page from data/runs: Workbench/CLI Create page runs and source
    checks (refresh) that rebuilt or checked it. '' when none."""
    import json
    from pathlib import Path
    runs_dir = Path(runs_dir)
    found = []
    p = runs_dir / f"create-{slug}_latest.json"
    try:
        r = json.loads(p.read_text(encoding="utf-8"))
        tail = (r.get("output_tail") or "").strip().splitlines()
        found.append((r.get("at", ""), f"Create page: {tail[-1] if tail else ''}"))
    except (OSError, ValueError):
        pass
    for f in sorted(runs_dir.glob("refresh_*.json"))[-50:]:     # the newest 50 are enough
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        mine = slug in (r.get("rebuilt") or []) or r.get("mode") == f"manual:{slug}" or any(
            v.get("slug") == slug for v in r.get("new_versions") or [])
        if mine:
            new = [v for v in r.get("new_versions") or [] if v.get("slug") == slug]
            found.append((r.get("at", ""), "source check" + (
                ", rebuilt, new version waiting" if new else
                ", rebuilt" if slug in (r.get("rebuilt") or []) else ", nothing changed")))
    if not found:
        return ""
    found = [(at or "", what) for at, what in found if at]
    if not found:
        return ""
    at, what = max(found)
    return f"Last run {plain(at)}: {what}"

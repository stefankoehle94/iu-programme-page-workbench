"""Workbench side of the 24h freshness loop (IU · 7 owns pipeline/refresh.py; contract
2026-12-02). Read only: 'last checked' per programme and publishing a refreshed version.
While pipeline/refresh.py is not on main, both say so instead of guessing."""
from __future__ import annotations


def refresh_api():
    """(last_checked, promote_version) from pipeline.refresh, or (None, None)."""
    try:
        from pipeline import refresh
    except ImportError:
        return None, None
    return getattr(refresh, "last_checked", None), getattr(refresh, "promote_version", None)


def last_checked_text(slug: str, root, last_checked) -> str:
    if last_checked is None:
        return "Never checked (source check not available yet)"
    try:
        when = last_checked(slug, root)
    except Exception:            # noqa: BLE001 - a broken run file must not break the page
        when = None
    return f"Last checked {when}" if when else "Never checked"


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

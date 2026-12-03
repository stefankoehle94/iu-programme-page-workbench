"""Run progress in plain words (docs/workbench_design_system.md part 10): one line, the
button's own label, never an internal run name; the raw log stays under "Show log"."""
from __future__ import annotations

LABEL = {"create": "Create page", "rebuild": "Rebuild this page",
         "recheck": "Re-run checks on this page", "keywords": "Keyword research",
         "pytest": "Run tests", "fetch": "Re-fetch all pages"}


def run_line(kind: str, running: bool, exit_code: int | None = None) -> str:
    what = LABEL.get(str(kind).split("-", 1)[0], str(kind))
    if running:
        return f"Running: {what}"
    if exit_code == 0:
        return f"Done: {what}"
    if exit_code == 1 and str(kind).split("-", 1)[0] in ("create", "rebuild"):
        # create exits 1 when the page isn't released or the run stopped before Write: a stop
        # with its reasons on the page, not a crash (Build pages 81909cd)
        return f"Stopped: {what} (not released; the page view says why)"
    return f"Failed: {what} (exit {exit_code})"

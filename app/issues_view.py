"""The page's one issue list in the Workbench (the user 2026-12-07): missing facts, failed steps
and open checks, each resolved (its own action) or accepted (the user's typed reason). The rules
are in pipeline/build/issues.py; this module only reads the page's files for it and words the
header. Read only (the Accept buttons live in app/main.py and call pipeline.build.issues).
"""
from __future__ import annotations

from html import escape
from pathlib import Path

import yaml

from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parent.parent
KIND_WORD = {"fact": "Missing fact", "step": "Step", "check": "Check"}


def _cfg(root: Path, name: str) -> dict:
    try:
        return load_yaml(Path(root) / "config" / name)
    except (OSError, yaml.YAMLError):
        return {}


def effective_for(slug: str, root, rep: dict | None, log: list[dict] | None = None,
                  page_id: str | None = None) -> dict | None:
    """pipeline.build.issues.effective for one page of the programme (default: its overview),
    from the files only: report.json (rep), the decision log and the facts / keyword
    fingerprint. None = no report, or a decision log that can't be read (never green then)."""
    if not isinstance(rep, dict) or not rep:
        return None
    from pipeline.build import issues
    from pipeline.build.accepted import inputs_fingerprint
    root = Path(root)
    if log is None:
        from pipeline.decisions import load_decisions_safe
        log, _broken = load_decisions_safe(root / "data" / "decisions", slug)
        if log is None:
            return None
    fp = inputs_fingerprint(root / "data" / "facts" / f"{slug}.json",
                            root / "data" / "keywords" / f"{slug}.json")
    target = _cfg(root, "settings.yaml").get("target_score")
    try:
        eff = issues.effective(rep, log or [], slug=slug, page_id=page_id or f"{slug}__overview",
                               inputs_fp=fp, build_cfg=_cfg(root, "build.yaml"),
                               target_score=target if isinstance(target, (int, float)) else None)
    except (KeyError, TypeError, AttributeError, ValueError):
        return None                       # an odd report is never green
    return {**eff, "inputs_fp": fp}


def header_html(eff: dict) -> str:
    """One line with the counts (the open issues are shown once each below, with their own
    buttons) and the accepted ones with the user's reason. Escaped text."""
    items = eff.get("issues") or []
    if not items:
        return ""
    n_open = sum(i["state"] == "open" for i in items)
    acc = [i for i in items if i["state"] == "accepted"]
    if n_open and eff.get("how") == "build":
        text = (f"The page is released. {n_open} open issue{'s' if n_open != 1 else ''} "
                "(cards it was released with) don't block it; resolve or accept them to close them.")
    elif not n_open:
        text = (f"All {len(items)} issue{'s' if len(items) != 1 else ''} accepted or resolved"
                + (": the page is released." if eff.get("how") == "settled" else "."))
    else:
        text = (f"{n_open} open issue{'s' if n_open != 1 else ''}"
                + (f", {len(acc)} accepted" if acc else "")
                + ". Resolve each one, or accept it with your reason; when none is open the page "
                  "is released without a rebuild.")
    rows = "".join(f"<li>{escape(KIND_WORD.get(i['kind'], i['kind']))} · {escape(str(i['name']))}: "
                   f"{escape(str((i.get('accepted') or {}).get('reason') or 'accepted'))}</li>"
                   for i in acc)
    more = (f"<details class='wb-more'><summary>Accepted · {len(acc)}</summary>"
            f"<ul class='wb-findings'>{rows}</ul></details>" if acc else "")  # html-safe: rows escaped above
    return f"<p class='wb-small'><b>Issues</b> · {escape(text)}</p>{more}"  # html-safe: more is built above with escape()

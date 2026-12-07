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


def effective_for(slug: str, root, rep: dict | None, log: list[dict] | None = None) -> dict | None:
    """pipeline.build.issues.effective for this programme's overview page, from the files only:
    report.json (rep), the decision log and the facts / keyword fingerprint. None = no report."""
    if not isinstance(rep, dict) or not rep:
        return None
    from pipeline.build import issues
    from pipeline.build.accepted import inputs_fingerprint
    root = Path(root)
    if log is None:
        from pipeline.decisions import load_decisions_safe
        log, _broken = load_decisions_safe(root / "data" / "decisions", slug)
    fp = inputs_fingerprint(root / "data" / "facts" / f"{slug}.json",
                            root / "data" / "keywords" / f"{slug}.json")
    target = _cfg(root, "settings.yaml").get("target_score")
    eff = issues.effective(rep, log or [], slug=slug, page_id=f"{slug}__overview", inputs_fp=fp,
                           build_cfg=_cfg(root, "build.yaml"),
                           target_score=target if isinstance(target, (int, float)) else None)
    return {**eff, "inputs_fp": fp}


def header_html(eff: dict) -> str:
    """One line: how many issues are open / accepted, or that all are settled. Escaped text."""
    items = eff.get("issues") or []
    if not items:
        return ""
    n_open = sum(i["state"] == "open" for i in items)
    n_acc = len(items) - n_open
    if not n_open:
        text = (f"All {len(items)} issue{'s' if len(items) != 1 else ''} accepted or resolved"
                + (": the page is released." if eff.get("how") == "settled" else "."))
    else:
        text = (f"{n_open} open issue{'s' if n_open != 1 else ''}"
                + (f", {n_acc} accepted" if n_acc else "")
                + ". Resolve each one, or accept it with your reason; when none is open the page "
                  "is released without a rebuild.")
    rows = "".join(f"<li>{escape(KIND_WORD.get(i['kind'], i['kind']))} · {escape(str(i['name']))}: "
                   f"{'accepted' if i['state'] == 'accepted' else 'open'}"
                   + (f" ({escape(str((i.get('accepted') or {}).get('reason') or ''))})"
                      if i["state"] == "accepted" and (i.get('accepted') or {}).get('reason') else "")
                   + "</li>" for i in items)
    return f"<p class='wb-small'><b>Issues</b> · {escape(text)}</p><ul class='wb-findings'>{rows}</ul>"  # html-safe: rows is built above with escape()

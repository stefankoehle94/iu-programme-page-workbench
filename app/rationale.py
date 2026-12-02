"""'Why this page' box (Stefan, 2026-12-02): why the pipeline built the page the way it did.

Reads data/pages/<slug>/rationale.json, written by the page builder:
  tldr       list of up to 5 plain lines (or one text with line breaks), always visible
  keywords   [{keyword, where, volume, reason}]
  sections   [{section, why}]
  facts      [{field, value, source}]
  decisions  [{subject, action, reason}]
  checks     [{name, status, why}]
Rows may also be plain strings. A missing or broken file, or one without a TL;DR, is
'not run' with what is missing: never an empty or green box.
"""
from __future__ import annotations

import json
from pathlib import Path

PAGES_DIR = Path(__file__).resolve().parent.parent / "data" / "pages"
PARTS = ("keywords", "sections", "facts", "decisions", "checks")
TLDR_MAX = 5


def _not_run(missing: str) -> dict:
    return {"status": "not_run", "missing": missing, "tldr": [], "tldr_more": 0, "parts": {},
            "missing_parts": list(PARTS)}


def _cell(v):
    return v if isinstance(v, (str, int, float, bool, type(None))) else json.dumps(
        v, ensure_ascii=False)


def _rows(value) -> list[dict] | None:
    """A list of rows (dicts or plain strings), or one text. Anything else is broken: None."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return None
    return [{k: _cell(v) for k, v in r.items()} if isinstance(r, dict) else {"text": str(r)}
            for r in value]


MD_SPECIAL = set("\\`*_{}[]()#+-.!|<>~")


def tldr_markdown(lines: list[str]) -> str:
    """TL;DR as a markdown list with every markdown character escaped: shown as text,
    never as links, images, headings or HTML."""
    esc = lambda t: "".join("\\" + c if c in MD_SPECIAL else c for c in t)
    return "\n".join(f"- {esc(line)}" for line in lines)


def load_rationale(slug: str, pages_dir: Path | None = None) -> dict:
    """{status: ok | not_run, missing, tldr: [≤5 lines], parts: {part: rows | None},
    missing_parts: [parts with no rows]}."""
    path = Path(pages_dir or PAGES_DIR) / slug / "rationale.json"
    if not path.exists():
        return _not_run("no rationale yet: the page builder has not written "
                        f"data/pages/{slug}/rationale.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        data = None
    if not isinstance(data, dict):
        return _not_run(f"data/pages/{slug}/rationale.json can't be read (not a JSON object)")
    tldr = data.get("tldr") or []
    if isinstance(tldr, str):
        tldr = tldr.splitlines()
    if not isinstance(tldr, list):
        return _not_run(f"data/pages/{slug}/rationale.json: tldr is not a list of lines")
    tldr = [str(t).strip() for t in tldr if str(t).strip()]
    more, tldr = max(0, len(tldr) - TLDR_MAX), tldr[:TLDR_MAX]
    if not tldr:
        return _not_run(f"data/pages/{slug}/rationale.json has no TL;DR lines")
    parts = {p: _rows(data.get(p)) for p in PARTS}
    return {"status": "ok", "missing": "", "tldr": tldr, "tldr_more": more, "parts": parts,
            "missing_parts": [p for p, rows in parts.items() if not rows]}

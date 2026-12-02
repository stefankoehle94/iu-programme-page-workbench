"""Guideline rows for the reviser, quoted word for word from the rule docs.

config/build.yaml `guidelines: {<check or topic>: [{doc, contains}]}` names, per check, the rows
of docs/seo_rules.md, docs/style_guide.md or docs/design_system.md that tell a writer how to fix
it. A row is found by a text it contains. For a markdown table row the rule cell (the first
cell) is returned; any other line is returned whole. A row or doc that can't be found gives
"not run: rule '<contains>' not found in <doc>" — never an empty or invented rule.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _row(doc: str, contains: str, root: Path) -> str:
    path = root / doc
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    line = next((l for l in lines if contains in l), None)
    if line is None:
        return f"not run: rule '{contains}' not found in {doc}"
    if line.lstrip().startswith("|"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        return cells[0] if contains in cells[0] else line.strip()
    return line.strip().lstrip("-*# ").strip()


def rules_for(keys, cfg: dict, root: Path = ROOT) -> list[str]:
    """The mapped rows for these checks/topics, in order, each once."""
    mapping = cfg.get("guidelines") or {}
    out: list[str] = []
    for key in keys:
        for ref in mapping.get(key) or []:
            row = _row(ref.get("doc", ""), ref.get("contains", ""), root)
            if row not in out:
                out.append(row)
    return out

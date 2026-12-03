"""The build loop as a Mermaid diagram, generated from the loop's own step list
(pipeline/build/loop.py LOOP_STEPS, LOOP_EDGES). Control 2026-12-03: no LangGraph.

    .venv/bin/python -m pipeline.build.loop_diagram     rewrites docs/build_loop_graph.md
"""
from __future__ import annotations

from pathlib import Path

from pipeline.build.loop import LOOP_EDGES, LOOP_STEPS

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "build_loop_graph.md"
ENDS = {"start": "Start", "done": "Done"}


def loop_mermaid() -> str:
    """Every step and every move of the loop; decisions dashed."""
    lines = ["flowchart TD"]
    for key, label in {"start": ENDS["start"], **LOOP_STEPS, "done": ENDS["done"]}.items():
        shape = f'(["{label}"])' if key in ENDS else f'["{label}"]'
        lines.append(f"    {key}{shape}")
    for a, b, label in LOOP_EDGES:
        arrow = "-.->" if a == "decide" else "-->"
        lines.append(f"    {a} {arrow}|{label}| {b}" if label else f"    {a} {arrow} {b}")
    return "\n".join(lines) + "\n"


def write_doc(path: Path = DOC) -> None:
    path.write_text(
        "# The page build loop\n\n"
        "Generated from `pipeline/build/loop.py` (`LOOP_STEPS`, `LOOP_EDGES`) by\n"
        "`pipeline/build/loop_diagram.py`. Regenerate: `.venv/bin/python -m pipeline.build.loop_diagram`.\n"
        "`tests/test_loop_steps.py` fails when the loop marks a step or a move not listed here.\n\n"
        "- **write**: the writer writes the page (round 1).\n"
        "- **checks**: the page is built, the judge reads it, the code checks and the score run.\n"
        "- **decide**: all checks pass: the release decision (released, or an exception when a\n  top fact is a gap or a required check could not run); else plan the next fix.\n"
        "- **revise**: the reviser fixes what failed; the checks run again.\n"
        "- **keep_best**: no release after the rounds ran out or 2 rounds without progress: the\n"
        "  best round is kept and the stop card routes the open checks (keywords, facts …).\n\n"
        "The whole page pipeline around this loop is drawn in the Workbench page view,\n"
        "folded under the checks: **How the agents work**.\n\n"
        "```mermaid\n" + loop_mermaid() + "```\n", encoding="utf-8")


if __name__ == "__main__":
    write_doc()
    print(f"wrote {DOC.relative_to(ROOT)}")

"""The build loop as a Mermaid diagram, generated from the loop's own step list
(pipeline/build/fix_loop.py LOOP_STEPS, LOOP_EDGES). Control 2026-12-03: no LangGraph.

    .venv/bin/python -m pipeline.build.loop_diagram     prints the Mermaid text

Not stored in docs/: the Workbench draws it from the code each time (app/loop_view.py).
"""
from __future__ import annotations

from pipeline.build.fix_loop import LOOP_EDGES, LOOP_STEPS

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


if __name__ == "__main__":
    print(loop_mermaid(), end="")

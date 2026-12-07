# The page build loop

The diagram is not stored here: it is generated from the code each time it is shown.

- Source of truth: `pipeline/build/fix_loop.py` (`LOOP_STEPS`, `LOOP_EDGES`).
- Shown in the Workbench (**How it works**, `app/loop_view.py`).
- Mermaid text on demand: `.venv/bin/python -m pipeline.build.loop_diagram`.
- `tests/test_loop_steps.py` fails when the loop takes a step or a move the code does not declare.

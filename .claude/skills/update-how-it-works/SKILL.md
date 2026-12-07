---
name: update-how-it-works
description: Use after a change to the pipeline, the Workbench, config, prompts or a plan (or when asked "update How it works") to bring the Workbench's How it works screen and docs/case_slides.md back in line with the code. Invent nothing.
---

# Update How it works

The How it works screen (app/main.py `how_it_works_screen`) has two kinds of content:
- **Generated from code/config** (agents table, pipeline and loop pictures, checks list, trust lines): app/loop_view.py
  (`AGENT_JOB`, `AGENT_WHY`, `AGENT_EVALS`, `AGENT_FAILS`, `STEP_EVALS`, `MERGED`), app/how_view.py, config/check_why.yaml.
  These follow the code by themselves; the drift tests say when an entry is missing.
- **Hand-written:** docs/case_slides.md (the case block, seven slides; the screen hides the labels and the paths in parentheses). Every claim carries a label: [built], [being built], [planned]
  (names its plan file), [given] (the user's own statement). This is the part that goes stale.

Rule above all: invent nothing. A claim you cannot trace to code, config, a committed plan or the user's words is dropped.

## Steps

1. **What changed.** `git diff --stat main...HEAD` (or the range you were given). Note changed files under
   pipeline/, app/, config/, prompts/, docs/superpowers/plans/.
2. **Run the How it works tests.**
   `.venv/bin/python -m pytest -q tests/test_how_it_works_v2.py tests/test_how_you_agents.py tests/test_how_view.py tests/test_how_it_works_pipeline.py tests/test_agents_graph_view.py`
   A failure names what is missing (a new agent, step, check, loop move, eval module path). Add the entry in the
   dict or config it names, from the code; never loosen a test to make it pass.
3. **Re-check the case doc.** In docs/case_slides.md, find every claim that cites a changed file (search the file
   names from step 1). Read the changed code and fix the sentence or its label so it says what the code does now.
4. **Flip labels.** For each [planned] / [being built] claim, open the plan it names and look up the task's commit
   subject (the plan's "Commit `…`" line). If `git log --oneline --grep "<subject>"` finds it, the work landed:
   re-read the code, relabel [built] and cite the file. Plan checkboxes are not reliable (Part A is merged with
   unticked boxes).
5. **New things.** A new agent, eval, page type, interest/stage or check the doc should mention: add one labelled
   sentence with its source. Keep the case block short; the screen is for someone with no context.
6. **Check.** Re-run the tests from step 2. If the screen changed visibly, open it in the browser on your own port
   (never commit a .claude/launch.json entry) and read it once top to bottom.
7. **Commit** with the system change or as `How it works: follow <change>`. Report which claims changed and why,
   and any claim you dropped for lack of a source.

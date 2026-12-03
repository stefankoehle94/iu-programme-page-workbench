# 2026-12-03 · Build loop steps + "How the agents work" diagram (from the LangGraph trial)

## Goal
The user asked whether LangGraph would make the build loop simpler. Half-day trial on branch
`claude/langgraph-trial-035837` (kept for the record: both engines, comparison in
`docs/langgraph_trial.md` there). The user read the comparison: "Yes, take both" = the step
split and the diagram, **without LangGraph** (relayed by Control).

## What was built (branch claude/loop-steps-diagram, from main c4146d3)
- `pipeline/build/loop.py`: the loop body cut into 5 named steps (write, checks, decide,
  revise, keep_best) in `LoopSteps`, run by `run_plain`. Code moved unchanged.
- `LOOP_STEPS` / `LOOP_EDGES`: the steps and moves; `pipeline/build/loop_diagram.py` turns
  them into Mermaid (`docs/build_loop_graph.md`).
- Workbench page view, folded under the checks: **How the agents work** = the whole page
  pipeline (create steps, the loop with all 17 checks in 6 groups, routing of open checks,
  facts research, Publish (local), refresh; A/B test and personalisation greyed: not built
  since the reset). The running loop step is marked from `progress.json` (`step`, written by
  `pipeline/build/command.py`).
- Tests: `tests/test_loop_steps.py` runs the loop and fails when it marks a step or makes a
  move the diagram doesn't list (planted missing edge caught); every edge happens in a
  scenario; the saved Mermaid is the generated one.

## Equivalence evidence (step split)
The 7 fake-model scenarios (pass round 1, fail then fixed, always failing, rounds run out,
unsupported claim, score below target, no keyword map) were run on main before the split and
on this branch after it: result + every on_round payload **byte-identical** (each scenario run
twice first: deterministic). Kept as a one-time check, not a golden test: a frozen report
would block every intended loop change by Build pages.

## What the user corrected
- "Is this the actual flow? where is the fact gathering, research, tone, SEO, A/B,
  personalisation": the first diagram showed only the loop. Now the whole pipeline, read
  from code and config, with the parts not built marked as such.

## Open issues
- The step split touches the whole loop block in `loop.py` (owned by Build pages): their
  next loop edit should start from this commit.
- Personalisation and A/B learnings are not built (cut in reset e657b47).

## Time
About half a day for the trial, ~1.5 h for the whole-pipeline view and this port.

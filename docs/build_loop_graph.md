# The page build loop

Generated from `pipeline/build/loop.py` (`LOOP_STEPS`, `LOOP_EDGES`) by
`pipeline/build/loop_diagram.py`. Regenerate: `.venv/bin/python -m pipeline.build.loop_diagram`.
`tests/test_loop_steps.py` fails when the loop marks a step or a move not listed here.

- **write**: the writer writes the page (round 1).
- **checks**: the page is built, the judge reads it, the code checks and the score run.
- **decide**: all checks pass: the release decision (released, or an exception when a
  top fact is a gap or a required check could not run); else plan the next fix.
- **revise**: the reviser fixes what failed; the checks run again.
- **keep_best**: no release after the rounds ran out or 2 rounds without progress: the
  best round is kept and the stop card routes the open checks (keywords, facts …).

The whole page pipeline around this loop is drawn on the Workbench sidebar screen
**How it works** (the page view links there and names the step a running build is on).

```mermaid
flowchart TD
    start(["Start"])
    write["Writer writes"]
    checks["Judge and code checks"]
    decide["Release or revise?"]
    revise["Reviser fixes"]
    keep_best["Keep the best round"]
    done(["Done"])
    start --> write
    write --> checks
    checks --> decide
    decide -.->|all checks pass| done
    decide -.->|fix and retry| revise
    decide -.->|rounds used or no progress| keep_best
    revise --> checks
    keep_best -->|best round kept| done
```

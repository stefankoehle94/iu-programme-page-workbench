# 2026-12-02 · Workbench: spend card, publish gating, exception cards

**Goal.** Make what waits for the user clear and decidable: spend approval in the UI, publish
only a releasable version, a rerun button, and exception cards with context and choices.

**What was built**
- Spend card on the real `pipeline.keywords.spend.approve()`: exact amounts ($0.0125, not $0.01),
  one card per request (old "hold" lines included), "already approved" on a repeat.
- Publish gating: a version is offered only when its own build released it; `stale_data`,
  `budget_cap` and `spend_approval` don't block (Control).
- "Run again" instead of "Create page" once a page exists, with a line saying what is reused.
- One card per cause: a "not released" exception caused only by open top-fact gaps folds into
  the gap card; accepting the gap closes both.
- Gap card: why it matters (the page section), what was checked (plain words, no source ids),
  what happens if nobody acts, and three choices: add the proof by hand (upload a saved page
  from an allowed official site), accept the gap, check again later. Each choice is logged.
- Plain times ("today 13:13").
- Handover §3.2, §3.5, §3.6, §4, §6, §10 brought in line with "the pipeline decides, the user
  handles exceptions and Publish" and the fact rule.

**What the user corrected**
- "Create page" on an existing page should read as a rerun.
- Exception cards needed more context and more choices than "accept the gap".
- No "laut IU" option: the fact rule stands.

**Open issues**
- The Phase 2 "Done when" in the handover waits for the user.
- "Check again later" keeps the page status "waits for you" on the Pages screen.
- The proof upload is untested with a real Hochschulkompass page (none saved yet).

**Time spent.** About 3 hours.

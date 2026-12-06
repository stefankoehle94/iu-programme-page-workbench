# 2026-12-06 Personalisation Part A: spec, variants, hooks, resolve (branch claude/personalisation-build)

**Goal:** plan Part A (docs/superpowers/plans/2026-12-06-personalisation.md, tasks A1-A4) of the approved personalisation design. Started on Control's relay of the user's "execute the plan for the personalisation". Sonnet subagents coded; Opus reviewed each task and the whole branch; spec-guardian checked the result.

**Built**
- A1 `config/personalisation.yaml` (6 interests, stages, test slots, referrer host lists, stage rules) + `pipeline/personalise/spec.py` (`load_spec`, `validate_spec` with planted errors). page_types: `cost` interest, `secondary_by_stage`; primary is always „Studienplatz sichern".
- A2 `pipeline/personalise/variants.py`: `page["variants"]` built with the page (hook, tool, secondary CTA, test slots, model order rules, skipped interests with reasons). A broken config or crash falls back to a default-only block that renders like today.
- A3 the writer writes one hook per interest whose facts hold; judge, reviser and `hook_framing` check each one. A non-default hook that keeps failing is dropped, never blocks the page.
- A4 `place.py` (signals → interest, stage, channel; host-only referrer; hostile values ignored) and `resolve.py` (pure: one view, no section removed, model cards reordered, full tool block per alternative).
- Final review fixes: judge-rejected facts are scrubbed from every variant copy; resolve(default, exploring) equals today's page (golden test).
- Full suite: 4926 passed. Golden page.json updated twice via the snapshot command (logged).
- Browser check (demo build in a temp root): default/exploring shows the brochure secondary, deciding shows none, the swapped arm makes the brochure primary, and the calculator arm renders with its rows.

**The user corrected:** nothing in this session (rulings are listed for the user's review).

**Open**
- Product questions for the user: (1) the „Angepasst …" label only when the interest differs, or also for a stage-only button change? (2) A chosen interest the page doesn't offer falls through to the next signal (plan said "default")? (3) Entry stage = the highest of the entry signals (`?stage=exploring` + email link → deciding)?
- Carried to Part B1: judge the alternative/arm tool blocks; guide checks only see the default hook.
- Part C: serve the default until the user approves a winner (decision 10); verify lead tokens.
- The demo's fake writer writes only the default hook, so no interest view shows in the demo yet.
- The worktree .venv lacked pypdf/vulture/bandit (all already in requirements files); installed.

**Time:** one session.

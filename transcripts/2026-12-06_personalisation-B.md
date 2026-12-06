# 2026-12-06 Personalisation Part B: checks per resolved view (branch claude/personalisation-checks)

**Goal:** Part B of docs/superpowers/plans/2026-12-06-personalisation.md (B1-B3), plus the user's simplification (decision 11) and new scope from Control. Sonnet subagents coded, the test-engineer wrote the B2 tests first, and Opus reviewed each task and the whole branch.

**Decided by the user (relayed by Control, or typed here)**
- Decision 11: the visitor never picks an interest. No chips, no „ändern", no „Angepasst" label; the finder sets model and stage only.
- Decision 12: an ad keyword picks the interest through the programme's keyword map (keyword → topic → interest; one table `ad_keyword_interest`). This is planned as task C1b.
- Done = Parts A+B+C working end to end, plus a Workbench journey map with a toggle per variant and its conditions (mockup approved), plus a How it works section on how personalisation fits the journey.

**Built**
- B0 `place()` no longer reads `choice`.
- B1 `pipeline/personalise/view_checks.py`:
  - `run_gates` on an unresolved page → not_run (`variants_unresolved`); callers use `run_view_gates`.
  - Every interest × stage view and every non-default test arm view is checked.
  - Merged results: not run in any interest × stage view = not_run; issues grouped ("in all views / views A, B"); findings merged.
  - Alternative hooks keep `hook:<interest>`, and a hook failing only in its own views is dropped (soft).
  - Empty tool arms are no longer built.
  - Calculator rows are checked against facts.
- B2 `pipeline/personalise/checks.py`: `same_facts_every_view`, `variant_spec_fits` (fact drift, typos, skipped-but-served), `primary_cta_label` (also on default-only pages). New "Variations" group; its status comes from its members, and it doesn't exist on pages without variants.
- B3 `no_layout_shift`: Lighthouse on 3 views rendered into `<page>/.views/`, safe file names, stale when the variants change. A fail at recheck/lighthouse_fix turns the page into an exception with one card. A pass restores the earlier decision exactly and resolves the card.
- Full suite: 5019 passed (12:08) at d022496. Golden updated via the snapshot tool only (logged).

**The user corrected:** the interest choice (decision 11), and asked for the journey map and How it works additions.

**Open**
- Parked: a hook is blamed for any failure that occurs only in its interest's views (release still blocked; only the hook is lost, with an unclear reason). "In all views" can include a crashed view (the crash is still in the warnings).
- Carried to Part C: audit the served page for a runtime swap (CLS); prefer `live_variants.json` for the Lighthouse views; serve the default until a winner is approved; verify lead tokens.
- Carried to Part D: arms are checked only at default × exploring. Either limit arms to that, or check the combinations.
- Lighthouse cost: a variants page goes from 2 to 6 audits. Measure on a real build.
- Note: the audit server now serves rel sub-pages, so their audits give real scores instead of not_run.

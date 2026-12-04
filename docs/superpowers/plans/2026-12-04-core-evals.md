# Core evals E1, E2, E6: plan and calls (Build pages, 2026-12-04)

Task from Control. The user approved "All core evals" (2026-12-04); see docs/reviews/2026-12-04_eval-coverage.md. Goal: fewer human interventions.

## E1 + E2: prompt & rule gate (`pipeline/build/prompt_gate.py`)
- **Gated set:** prompts writer/reviser/judge, config build.yaml and text_rules.yaml, hashed. It runs in `command.build` before a real build, real root only, with config settings.yaml `evals.gate_on_change`.
- **E2:** the judge prompt changed → `evals.run_live` on tests/evals/judge_labelled.yaml with the build's runner (claude -p, answer cache). The cache keeps the real answers, so the offline eval shows them, not "not run". Below `evals.judge_min_pass_rate` (0.9) → rejected, and E1 doesn't run.
- **E1:** tests/evals/loop_cases.json (written by tests/evals/make_loop_cases.py) holds 6 planted writer answers (tone, readability, keyword placement, fact_once, hook, title/meta length). Each goes to the reviser as round 1 (`revise_from`), then the normal loop to max_rounds. The target check must pass in the last round.
- **Accepted:** the set is copied to data/evals/active/.
- **Rejected:**
  - builds use the active copies (agents.ACTIVE_PROMPTS, build.yaml and text_rules from active);
  - the reason goes to data/evals/gate_log.jsonl;
  - the same change is not evaluated twice;
  - with no earlier passing set, the current set is used and the rejection says so.
- **Calls (mine):**
  - the whole set falls back together (one consistent passing version);
  - judge before loop, because a broken judge makes the loop result meaningless;
  - the case set lives in tests/evals, like the judge set;
  - the gate result is in report.json `prompt_gate`.

## E6: image fit (`pipeline/images/select.py`)
- Always coded:
  - the picture's page lies under this programme's own page (its hub snapshot, else config hub_url) → `image_fit_other_page`;
  - IU's alt text names no other programme from config/programmes.yaml → `image_fit_other_programme`.
- Per slot: config images.yaml `slot_fit.<slot family>.avoid_words` (empty by default, words not invented). A miss is skipped for that slot and logged under `fit`; the next candidate takes the slot, or it stays empty.

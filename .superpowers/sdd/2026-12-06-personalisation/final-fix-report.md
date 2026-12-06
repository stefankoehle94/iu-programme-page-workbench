# Part A final review fixes

1. Rejected facts in variants: `blocks.drop_rejected_variants` (shares `_drop_rejected_tool` with `drop_rejected`), called from `loop._drop_unsupported_values`. Test `test_plant_rejected_price_leaves_the_page_and_every_variants_block` (test_build_loop.py): RED with loop.py reverted (AssertionError), GREEN with fix. Golden default-view test `test_default_view_of_the_golden_page_equals_today`: passes at once, resolve needed no change.
2. `validate_spec` compares label/href of the next step for the `none` start stage's secondary with build.yaml cta.secondary (when set). Test planted label and href: RED before, GREEN after.
3. Vulture allowlist: removed load_spec, validate_spec, load_fact_fields, build_variants, model_order, referrer_category (called by pipeline code) and secondary_step. `request.secondary_step` and its two test uses removed (nothing called it). test_hygiene green.
4. `without_failed_hooks`: returns the base when the extra round is worse (fix_loop.worse on standing). Test `test_plant_dropping_hooks_never_keeps_a_worse_page`: RED with the guard disabled, GREEN with it.
5. place.py: no-signal fallback is `stage_rules.start.none` (test with none=comparing). resolve.py keeps constant STAGES (stays pure); test asserts it equals spec stages and start.none.
6. prompts/writer.md: clause added, Version 18 (2026-12-06).
7. loop.py docstring now "(Control ruling 2026-12-06, plan A3)".

Golden unchanged (test_golden green). Targeted run: 277 passed. tests.affected: 4543 passed (211 test files).

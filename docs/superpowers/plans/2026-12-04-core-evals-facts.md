# Core evals for the facts stage (E3, E4, E5, E9)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** fewer human interventions (the user approved "All core evals" 2026-12-04; docs/reviews/2026-12-04_eval-coverage.md). Conflicts are settled by rule, extractor quality is measured, bad snapshots never count, cosmetic page changes never trigger a rebuild.

**Tech Stack:** Python 3.13, BeautifulSoup, pytest, YAML. No network in tests.

## Global Constraints
- Never invent a fact; every automatic decision is logged with its reason and evidence.
- Rules and thresholds live in config; code only reads them.
- Tests use fixtures, never `data/`.

## E3 Conflict rules (pipeline/fact_decide.py, config/fact_fields.yaml `conflict_rules`)
Order, each logged by name: `same_meaning` (exists: not a conflict) → `same_page_newer` (same URL, newer snapshot wins) → `model_specific` (a model fact beats an all-models fact for that model; the general fact is NOT rejected, only set aside for that model) → `page_order` (existing kind order) → `tier_order` (config tiers, lower wins) → `newer_date` (different snapshot days: newer wins). Same tier, same day, real contradiction → the user (unresolved_conflict).
- [ ] Labelled cases `tests/test_conflict_rules.py` (one per rule + one that must reach the user + switch-off: rule removed from config → held).

## E5 Snapshot quality (pipeline/snapshot_quality.py, config/snapshot_quality.yaml)
Problems: cookie wall, error page, too short, no main content. In `fetch_all(..., quality=rules)`: a bad httpx page is fetched once more with the browser renderer; still bad (or no renderer) → not saved (the earlier snapshot stays), failure logged "snapshot quality: …". `run.py fetch` passes the config; `quality=None` = off (old callers and fixtures with tiny pages).
- [ ] Tests: each problem planted; good page passes; browser fallback fixes; still bad → failure, old snapshot kept.

## E9 Change significance (pipeline/change_significance.py, config/refresh.yaml `change_significance`)
fetch keeps the earlier text as `previous_text.txt` when a page changes. `significance(old, new, facts)` → cosmetic (texts equal after removing dates, times, tracking ids, years) / fact_changed (a fact's quote from this page is gone) / content_changed (other text changed). refresh: cosmetic → no rebuild, logged `ignore`; else rebuild, logged with the kind. No earlier text → rebuild (can't tell).
- [ ] Tests: footer date / tracking id → cosmetic; price changed → fact_changed; refresh end to end skips cosmetic.

## E4 Extractor evals (pipeline/extractor_evals.py, config/extractor_evals.yaml, tests/fixtures/extractor_evals/)
Labelled expected facts for Soziale Arbeit and Psychologie, read from the saved fixture pages (each label's words are on the page). `score(proposals, labels)` → precision/recall on labelled fields. `python -m pipeline.run extractor-evals` runs the real extractor on the fixtures and records proposals + prompt hash in `tests/fixtures/extractor_evals/last_run.json`. The suite re-scores that record offline and FAILS when the prompt hash differs from prompts/extractor.md (prompt changed without an eval run) or a score is below the config threshold: that blocks the change.
- [ ] Tests: scoring maths (planted FP/FN); prompt-change gate (planted hash); threshold gate.

## Decisions taken here (engineering calls, logged)
- A general fact that loses to a model fact is kept for the other models (rejecting it would drop a true fact).
- `newer_date` after tier order: the user sees only same-tier, same-day contradictions, as asked.
- Content changes that touch no fact still rebuild (new text may hold new facts); only cosmetic ones are skipped.
- Snapshot quality is opt-in per fetch_all call; the main fetch (and so refresh) uses it.

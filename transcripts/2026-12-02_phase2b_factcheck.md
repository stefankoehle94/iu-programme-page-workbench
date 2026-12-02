# 2026-12-02 · Phase 2b: fact-checking rework

## Goal
Stefan's rule: IU's own pages prove only IU's own offer. Claims about the outside world need an independent official source, or they are a gap. Marketing is not a fact. No sources list on the page; the proof lives in the report and the decision log.

## What was built (branch `claude/fact-checking-8f1ee9`)
- `config/fact_fields.yaml`: every field has `authority: iu | external`. External: state_recognition, accreditation, career_fields, next_degree, new public_funding. Marketing phrases and outside-world words (with inflections) are config.
- `config/sources.yaml`: tier 1 = www.iu.de (IU fields only); tier 2 = akkreditierungsrat.de, zfu.de, bafög.de, web.arbeitsagentur.de, kmk.org, each listed for specific external fields; unknown = blocked. `independent_pages` fetched with the iu.de safety rules (`pipeline/fetch.py`).
- Gates in `pipeline/facts.py` (one `value_problems` used by extraction, proof, merge re-check and after a trim): authority, marketing, outside-world words in IU fields, study model must be in the quote or be the page's own model, promo price (struck-through = regular; promo kept as a note), price needs a study model.
- `pipeline/fact_decide.py` (from IU · 1–3) is the only decision step; ranks independent > programme > IU-wide; `proof()` shows the new checks; a trim can no longer bring back a blocked value.
- `data/facts/soziale-arbeit.report.md`: proof per accepted fact, every gap and rejection with its reason.
- Tests: planted errors for every gate, each checked by switching the gate off.

## Result for Soziale Arbeit
57 accepted (old rule) → 38 accepted. New gaps: state_recognition, accreditation, career_fields, public_funding, (contents this run). Fernstudium prices now the regular ones (399 / 344 / 259 € mtl.), promos as notes. One open exception: top-fact gap state_recognition. No independent source could be fetched today (Akkreditierungsrat database blocks robots, ZFU and BERUFENET need scripts, Hochschulkompass 503).

## Tests
`pytest`: 1052 passed (2026-12-02). Every new gate was switched off once to confirm its planted error fails.

Full before/after list (each lost fact with its reason): `2026-12-02_phase2b_facts_before_after.txt`.
Open exception (in the report too): top-fact gap `state_recognition`. Phase 2 is "done" only when Stefan answers it.

## What Stefan / Control corrected
- Plan approved with 4 defaults (domains, accreditation gap, no Playwright, high-risk auto-accept).
- Control: don't rebuild fact_decide (merged instead); page judge found promo price + "value says more than quote".

## Open issues
- All 5 external fields are gaps: no independent page is fetchable today (only accreditation was expected). Options: Playwright for BERUFENET, or name fetchable official pages.
- `contents` was a gap on this run (quotes not found word for word); the extractor output varies between runs.
- Admission routes that rest on legal statements (Meister = Hochschulreife, Begabtenprüfung): IU or external? Stefan to decide.
- Gaps are per field, not per study model (e.g. practice for Duales myStudium is missing without a gap row).
- app/review.py: REJECT_TEXT lacks the new problem types; recommend() ranks conflicts on its own (IU · 1–3).
- Independent sources: need a fetchable official page per external field (or Playwright for BERUFENET).

## Time spent
About 4 hours.

# 2026-12-02 · Reset: facts only for the overview page (checklist items 4-5)

## Goal
The user's reset: one overview page per programme; "the facts are also just volume … simplify
the whole thing". Target about 30-40 facts per programme (before: 277-760, mostly single
course-plan modules). Keep the fact rule, conflicts, gaps and the brief source.

## What was built / removed
- Removed the page-section reader (pipeline/page_sections.py): no module rows, no career
  roles, no section coverage report. The field `career_roles` is gone from
  config/fact_fields.yaml with its gate (`external_words_in_quote_fields`).
- Variant pages: fetch takes only `layers.variants_per_model: 1` variant per study model (the
  first one linked); the extractor asks a variant page only for `layers.variant_fields`
  (price, duration, ects, trial_month). Logged call, Control approved: on 3 of 5 programmes
  price/duration/ECTS stand only on variant pages, so dropping variants would make price a gap.
- New decision step "limit": a field keeps at most `overview_max` live facts per study model
  (list fields only: contents 6, specialisations 10, study_models 6, career_fields 4, …).
  Kept first: the user's facts, then the stronger source, then page order. The rest are
  rejected with a logged reason.
- Item 5: guard test that the fact config files and extractor prompts carry no programme name.
- Tests: tests/test_reset_facts.py (fixtures only, planted switch-offs for each limit).

## What the user / Control decided
- Control (relaying the user's reset): delete module/career extraction, keep the fact rule.
- Control approved reading one variant page per study model for price, duration, ECTS, trial.

## Open issues
- config/build.yaml (Build pages' file) still lists `career_roles` in the career section; two
  Build tests fail until that word is removed there.
- config/build.yaml and config/images.yaml mention a programme name (a comment; an image rule).
  Not fact-checking files; flagged to Control.
- Fact count per programme is an estimate (~30-40) until the first Create page run on empty
  data/.

## Time
About 1 hour.

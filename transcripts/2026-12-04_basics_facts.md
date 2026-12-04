# 2026-12-04 · Facts: overview-page basics (F1, F2)

**Goal:** Control's task (the user approved design + plan 2026-12-04): extract career_roles,
locations (+ virtual_campus), trial_month, contact_channels, brochure_contents, rating, award for
any programme in the contract shapes; exception path proof_badge_from_iu (rating/award, iu.de only).

**Built**
- Plan: docs/superpowers/plans/2026-12-04-facts-basics-fields.md (TDD tasks, decisions).
- pipeline/basics.py + config/basics_rules.yaml: rule reader on page structure (headings, card
  bounds, links, image alts); wired into the facts run (pipeline/run.py).
- config/fact_fields.yaml: 6 fields with value_shape; rule-only (never the LLM extractor).
- pipeline/facts.py: structured gate (shape, every quote part on the page or an award's image alt,
  every value word a whole word of the quote, contact kind fits its label, authority or exception,
  scope); rerun re-check; pipeline/fact_decide.py: decide + proof for structured facts.
- config/source_rules.yaml `exceptions.proof_badge_from_iu` with the logged reason.
- Tests: tests/test_basics_fields.py, tests/test_proof_badge.py; real iu.de fixtures for Soziale
  Arbeit (3 pages) and Psychologie (hub, fetched once, robots allowed).

**Results on the real pages:** 24 cities + virtual campus (Duales Studium), 5 contact channels,
3 brochure items, 3 career roles, trial month "1 Monat" (Fernstudium), awards from badge alts.
Rating: gap. The only stars on the pages are single student reviews ("5,0/5"), not a score.

**Corrected after review:** virtual campus only from its quote; last role bounded by its card;
"und" lists; testimonial detection by structure; whole-word value check; scope on rerun; proof()
on structured facts; rating dedupe. Five old tests pinned the old field list; updated.

**Open:** Build/Workbench readers that print f["value"] get dict/list for these 6 fields (use
`statement` or the shapes); a user edit putting a string into a structured field is dropped on
the next rerun (shape gate). BERUFENET roles not added to career_roles.

**Time:** about 3 h.

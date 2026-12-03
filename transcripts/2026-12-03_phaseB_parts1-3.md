# 2026-12-03 · Phase B, parts 1–3 (+ part 4 reader) · Build pages

## Goal
The user's Phase B approvals (relayed by Control): same CTA up to 3×; new section order;
13-check catalogue (docs/checks.md Part 2); images IU → Pexels → FLUX; read the new fact fields.

## Built
- CTA: `one_primary_cta` = 1–3 primary buttons, one label, one target
  (config text_rules.yaml `cta.max_primary`). The button sits in the hero, after cost and at the
  end (config build.yaml `cta.places`). Header stays an outline copy.
- Order: hero → fact box → cost → admission → time model → recognition → content → career →
  FAQ → next step (build.yaml `sections`, page_types.yaml).
- Prompts: writer v7 and reviser v7 carry style guide v2 rules 1–14 + 6a. One test per rule
  marker.
- Check catalogue: build.yaml `checks`, 16 rows (14 visible), each with ui_line, threshold,
  examples and owner. Code checks unchanged; rows = worst member; hidden rows only drop on pass.
- Images: pipeline/images/stock.py fills empty slots with Pexels, then FLUX, behind env keys.
  Without keys: "not run: no key". German-alt rule, profession and claim rules apply. FLUX daily
  cap with an atomic ledger. Errors keep partial picks and the log is redacted.
- Facts reader: `statement`, plus `source.publisher` and `data_as_of` for external facts. An
  external fact without data_as_of is not usable (new record shape only).

## Corrected
- docs/checks.md said 13 checks. The real count is 14 visible (it miscounted 19 code checks as 18).
- Code review (7 fixes): no image keys in tests (conftest), English alt dropped, partial
  results kept, ledger counts before the call, partial/not_run statuses, hidden not_run shown,
  account id redacted.

## Open
- Facts has not yet confirmed the field names (proposal sent 2026-12-03).
- `used_in` is not read: config `sections.fields` is still the section source.
- An external fact dropped for a missing date shows as a plain gap ("no fact with an allowed
  status"), not with its own reason.
- Pexels download honours robots.txt for images.pexels.com. This is untested with a real key.

## Time
About 3 h.

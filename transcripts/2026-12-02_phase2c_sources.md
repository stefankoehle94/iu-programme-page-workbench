# 2026-12-02 · Phase 2c: independent official sources

## Goal
Give outside-world facts real proof: browser fetch for script-built official pages, retries for busy servers, hand-saved pages for registers that block robots (Stefan: "Hand-saved + Playwright", "keep it"), admission split (IU rule vs legal rule).

## What was built (branch `claude/fact-sources-browser`)
- `pipeline/browser.py`: Playwright renderer (new dependency). Same allowlist + robots.txt; inside the browser only the page's own site loads; status checked, 429/503 retried.
- `pipeline/fetch.py`: every redirect hop checked before it is requested (allowlist, hand-saved-only, robots.txt); `import_source` + `python -m pipeline.run import-source`; `hand_saved_pages` (missing file = gap "waiting for hand-saved source", the card says which page to save and where); `fetch --independent-only`.
- `pipeline/facts.py`: time-limited claims need a start year and must still hold; facts about the institution must name IU in quote and value; `admission_legal_basis` (KMK) split from IU admission; outside-world values must be covered by the quote alone; gap reasons say which source was checked or is not fetched yet.
- `prompts/extractor_independent.md`: independent pages read only for their listed fields.

## Result for Soziale Arbeit
37 → 45 accepted. Career fields: 3 facts from BERUFENET (Sozialarbeiter/in). Admission legal basis: 2 facts from KMK. Accreditation: the Wissenschaftsrat 2021 reaccreditation ("für fünf Jahre") is rejected as possibly expired; waiting for the hand-saved Akkreditierungsrat entry. State recognition: Hochschulkompass still 503, Thüringen ministry has no public notice: gap, one open exception. Full list: `2026-12-02_phase2c_facts_before_after.txt`.

## Tests
`pytest`: 1975 passed. Every new safety rule was switched off once to confirm its planted error fails.

## Open issues
- Accreditation: the user saves the Akkreditierungsrat entry for Soziale Arbeit B.A. and puts its exact URL into `config/sources.yaml` → `hand_saved_pages`.
- State recognition: no fetchable official page yet (Hochschulkompass 503).
- bafög.de is listed for public_funding but no page is configured.
- Gaps are per field, not per study model (auditor: semester_abroad / practice / price for some models have no gap row).

## Follow-ups done (same day)
- Accreditation stays a gap (the user's choice); changed gap reasons are logged once.
- Gaps per study model for high-risk, model-scoped fields (price, duration, ects, practice, semester_abroad): logged as decisions, no exceptions. Soziale Arbeit: 8 model gaps (price for both dual models, practice for the Fernstudium time models and Duales myStudium, semester abroad for both dual models).
- bafög.de "Was wird gefördert?" fetched for public_funding: 1 general fact. The independent prompt (v3) skips rules for schools and vocational training (the "duales System" rule would mislead on a dual-study page) and asks for complete sentences with their subject.
- `pytest`: 2086 passed.

## Time spent
About 3 hours.

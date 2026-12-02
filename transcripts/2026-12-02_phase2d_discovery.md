# 2026-12-02 · Phase 2d: reproducible source discovery

## Goal
Stefan: "rather than looking things up, write a system that is reproducible". No hand-picked URL per programme. Independent sources are found by rule for any programme in config/programmes.yaml. Proof: one command, all 5 programmes, from a clean state.

## What was built (branch `claude/fact-sources-browser`)
- `config/source_rules.yaml` + `pipeline/discover.py`: rules of kind search (BERUFENET, filtered to grundständig study subjects; the one result whose title head IS the programme name, on the search page's own host), topic (KMK Hochschulzugang, bafög.de) and disabled with a reason (Hochschulkompass 503, Akkreditierungsrat robots block). Rules may only claim fields their host is listed for in sources.yaml. No programme name allowed in the rules.
- `facts --all --fetch` and `data/facts/summary.md` (one table, all programmes). Discovery decisions are logged per field (`source:<rule>:<field>`).
- Search result pages and stale snapshots that no rule picks any more never count as sources.
- robots.txt: network errors are retried, then fail closed.
- Fact-auditor round: "vier Wochen" counts as 4, so "1 Monat" vs "4 Wochen" is a conflict; a quote must contain a word of the value (no bare lead-ins); facts from /fernstudium/ or /duales-studium/ pages keep that model.
- For the page builder: price facts carry `evidence = {price_kind: regular, markup}` only when the page shows it (struck-through regular next to a promo, or one amount with no promo words). One `study_models` fact per model page, built by rule (no LLM); the more specific sub-model wins (Duales myStudium).
- Decision log: one open copy per exception (6 copies of one exception were open before).

## Result
Clean-state run (fresh copy, empty data): exit 0, 5 minutes. All 15 rule lookups found their source (3 rules x 5 programmes). The only rule gaps are the same for all: accreditation (robots block), state recognition (Hochschulkompass 503). Branch data after the last run: accepted 50 / 35 / 40 / 46 / 35 (soziale-arbeit, psychologie, BWL, gesundheitsmanagement, wirtschaftspsychologie). Full table: `2026-12-02_phase2d_clean_state_summary.md` and `data/facts/summary.md`.

## Tests
`pytest`: 2171 passed. Every new check was switched off once; its planted error failed each time.

## What was corrected
- Code review: prefix pick ("Informatik" would match "Informatik und Gesellschaft"), next_degree claimed for a host not listed for it, duplicate decisions, stale snapshots, picked link on another allowed host.
- Fact-auditor: hidden trial-month conflict, lead-in quotes, model scope from IU-wide pages.
- Control (Stefan's decisions): brief file shape; price "regular, labelled" with evidence; study models fact by rule.

## Open issues
- next_degree stays a gap for every programme (the user, 2026-12-02: "Keep it a gap"); BERUFENET proves career_fields only.
- Price is a gap for BWL and Wirtschaftspsychologie (only IU-wide pages name a price; they may not back a programme price).
- Psychologie price is a "from" price ("Ab 249 Euro im Monat"); labelled regular because it is the only amount and no promo word is near it.
- Queued: valid_until for time-limited facts (IU · 7), programme brief as an IU source.

## Time spent
About 3 hours.

## Follow-up (same day): valid_until, next_degree from BERUFENET
- `valid_until` (contract with the IU · 7 refresh loop): accepted facts carry the last valid day (ISO) when the value or quote names a limit ("für N Jahre" + start year, "bis …", a dated study start; a list of starts holds until its last start). A fact already over is rejected, in every field, also on merge and after a trim. No limit → no key, never guessed.
- next_degree: the user first said "Keep it a gap", then allowed BERUFENET ("Yes, allow it", confirmed here and on Control's card). BERUFENET lists follow-on subjects as lines "<Name> (weiterführend)", so they are read by rule (`extract` in config/source_rules.yaml), one fact per subject; the LLM only found a generic sentence that was the same for every programme. New gate: a career_fields/next_degree value must not name IU (`about: subject`).
- Result: next_degree facts 7 / 15 / 11 / 5 / 6. Gaps per programme: SozArb accreditation, modules_per_semester, state_recognition; Psych + contents, practice, semester_abroad; BWL + contents, price, semester_abroad; GesMgmt + contents; WiPsy + contents, duration, practice, price, semester_abroad.
- Tests: 2732 passed.

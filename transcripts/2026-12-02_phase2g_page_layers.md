# 2026-12-02 · Phase 2g: page layers (hub → study model → variant) and SEA baselines

## Goal
The user: "the pipeline should be able to work on all layers", "and also SEA pages", "it reads the 2 layers but the output is not 2 layers". Trigger: BWL and Wirtschaftspsychologie had no price, because their prices sit on the third layer (e.g. /fernstudium/180-ects-de/), which was never fetched.

## Decisions (the user, typed in this window)
- Variant and specialisation pages are part of the programme, but facts keep study model AND variant, because pages differ by target (Fernstudium vs Dual: flexibility, prices).
- SEA landing pages (iu-fernstudium.de) are saved as baseline only, never a fact source.

## What was built (commit 6be496b, on main 44bdf74)
- `pipeline/fetch.py`: fetch_all follows each study-model page's direct children as variants (config/sources.yaml `layers.max_depth: 3`), with the same robots, allowlist and pause rules. Meta: role variant, model, variant.
- Facts carry `layer` (programme / study_model / variant), `scope` (slug path, e.g. fernstudium/180-ects-de) and `variant`. These names were agreed with the page builder. `data/sources/layers_<slug>.json` lists the layers per programme.
- Conflicts are compared per field + model + variant: model-page facts and all-model facts join each variant group; a variant fact without a model stays in its own variant.
- SEA pages: `baseline_only_hosts` (iu-fernstudium.de, www.iu-fernstudium.de, since it redirects) and `baseline_pages`; tier "baseline", meta `baseline_for` (not `programme`, so refresh and keywords don't read SEA text); never extracted or proof; only a 404 counts as baseline_missing.

## Result
- 25 variant pages, all real: specialisations, 180-ects-de/en, duales-studium dms/ds/virtuell. No FAQ or footer pages.
- Prices per variant for all 5 programmes, labelled regular with evidence (BWL and WiPsy 399/344/259 € on their 180-ECTS and specialisation pages).
- SEA baselines for 4 programmes; BWL has none (404, logged as missing).
- New: the trial conflict (1 Monat vs Vier Wochen) shows per Fernstudium variant, so trial_month is "conflict unresolved" for Psychologie, BWL and Wirtschaftspsychologie. Control is asking the user.

## Tests
`pytest`: 3132 passed on this branch; 3454 on Control's clean checkout of main 44bdf74. Planted errors: 4th layer, other-programme and foreign links, robots on variants, 180 vs 240 price, SEA fact, baseline robots block, variant fact without model. Each new rule switched off once: its plant failed.

## What was corrected
- Code review: a variant fact without a model was compared across variants; baseline pages counted as the programme's own pages (refresh, keywords); every SEA failure was hidden as "missing"; wording variants lacked the variant key.
- Page builder: layer and scope names adopted from its proposal.

## Open issues
- Trial conflict: one decision by the user, then one exception per variant goes away.
- Other owners (routed by Control): pipeline/compare.py shown_with_two_values groups by variant; app/review.py shows the variant on cards.
- Which layers get their own page is the user's call (Psychologie has 8 variants, BWL 9).

## Time spent
About 2.5 hours.

## Follow-up: trial conflict settled by the user's rule
The user (typed here, and in Control's window): "Use '1 Monat'" for every Fernstudium variant, decided once. Built as one rule: config/fact_fields.yaml `conflict_preferences.trial_month` (prefer "1 Monat" / "einen Monat", reason = the user's decision); auto_decide applies it to every matching conflict and rejects the 4-week wording with that reason. No match -> the conflict stays open (nothing made up). Result: all 5 programmes "1 Monat kostenlos testen"; the same 3 gaps everywhere (accreditation, modules_per_semester, state_recognition); 1 open exception each (state recognition). pytest: 3458 passed. The user also decided: only study models get their own pages; variants are sections.

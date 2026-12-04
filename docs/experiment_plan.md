# Experiment plan (A/B ideas, not built)

Ideas the user approved as **tests, not rules** (guideline update 2026-12-04, "Yes, send all";
`docs/reviews/2026-12-04_guideline-update-proposal.md`). Nothing here is built; each needs the
tracking and approval flow (`config/experiments.yaml`, the user approves winners) before it runs.

| Id | Idea | Default now | Variant | Why a test, not a rule | Measure |
|---|---|---|---|---|---|
| U2 | Lead form in 2 steps vs 1 step | 2 steps (like iu.de) | 1 step, same ≤ 4 required fields | evidence is mixed (vendor tests); drop-off at step 2 happens | brochure requests per visitor; step-2 drop-off |
| E-swap | Swap primary and secondary CTA | primary „Studienplatz sichern", secondary „Studienbroschüre anfordern" | the brochure as the filled primary, „Studienplatz sichern" as outline | the user's 2026-12-03 decision stays the default; complex offers may convert better with the low-commitment ask first | brochure requests and apply clicks per visitor |
| K4 | Mobile sticky bar with the primary CTA | off (`config/build.yaml` `cta.sticky_bar: false`) | on: shows after the hero leaves the screen, hidden while a form field has focus | lift evidence is weak (CRE); WCAG 2.4.11 must hold | apply clicks on mobile; no focus covered |

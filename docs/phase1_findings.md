# Phase 1 findings: Handover §1 re-checked against snapshots

Snapshots: `data/sources/` (28 pages, fetched 2026-12-01, all tier 1, all pass `verify_snapshot`).
Manifest: `data/sources/manifest.json`. Reading only, no facts extracted (that is Phase 2).
Counts come from a simple text scan; Phase 3 checks will measure them properly.

## Study models per programme (discovered from hub links)
| Programme | Degree (H1) | Fernstudium | Dual |
|---|---|---|---|
| Soziale Arbeit | B.A. | ✓ | ✓ |
| Psychologie | B.Sc. | ✓ | ✗ |
| Betriebswirtschaftslehre | B.A. | ✓ | ✓ |
| Gesundheitsmanagement | B.A. | ✓ | ✓ |
| Wirtschaftspsychologie | B.Sc. | ✓ | ✓ (titled "Duales myStudium") |

**Confirmed.** No other study models (campus/Präsenz, English) link from these hubs as child pages.

## §1 claims
| Handover §1 says | Result | Evidence |
|---|---|---|
| Hub has hardly any hard facts (no price, ECTS) | **Confirmed** | No ECTS or € amounts on any hub; only "72 Monate" appears |
| Model pages hold the facts (ECTS, duration, price) | **Confirmed** | ECTS 180/210, 12–72 months, € amounts on model pages |
| FAQ answers hidden on hub | **Partly wrong** | Answers are collapsed on screen but **present in the HTML** (hubs and the 3 IU-wide FAQ pages). Playwright is not needed. 5 pages also carry FAQ structured data (JSON-LD); all 27 of those answers also appear word for word in the visible text |
| 6–13 CTAs per page, mostly "Studienbroschüre anfordern" | **Not checkable yet** | Our scan counts menu links too (~27–31). "Studienbroschüre anfordern" appears 4–5× per hub. Phase 3 CTA check will count properly |
| "20+" vs "25" vs 24 locations | **Partly confirmed** | "20+ Studienorte" on every hub. "25" and "24" not found in these snapshots (may be on campus pages, not fetched) |
| "100 % flexibel" while dual has fixed campus days | **Phrase present** | All 4 dual pages say "100% flexibel" in their meta description. Whether dual has fixed campus days is not checked yet (Phase 2 fact) |
| English meta description on a German page | **Confirmed** | Psychologie hub: "Psychological Expert for Organisational Consulting" |
| "Dein Job ist absolut krisensicher" | **Phrase present** | Soziale Arbeit hub. Whether it is supported is a Phase 3 judge question |
| Two model pages carry `noindex` | **Wrong (worse)** | **All 9** model pages carry `noindex`, plus 9 of 14 IU-wide pages. Only hubs are indexable |
| Promotions at top of Fernstudium pages (code, cashback, iPad) | **Partly confirmed** | All 5 Fernstudium pages mention cashback, iPad, code, Rabatt. Position on the page not checked |
| Consistent Du | **Not checked yet** | Phase 3 Du/Sie check |
| Honest limits (no psychotherapist licensure) | **Confirmed** | Psychologie hub: "ermöglicht Dir keine Approbation als Psychotherapeut:in" |
| AI images labelled | **Not checked** | Images are Phase 11 |

## New things noticed (for later phases)
- **Re-accreditation date:** the IU FAQ says "2021 für einen Zeitraum von 5 Jahren reakkreditiert". That period may end in 2026. Phase 2 should flag it as a possibly outdated fact, not use it as-is.
- **Hub menus link to ~360 other pages**, including related programmes (e.g. Angewandte Psychologie). Discovery keeps only direct child pages, so these are ignored on purpose.
- **Wirtschaftspsychologie dual** shows only 210 ECTS; other dual pages show 180 and 210. Phase 2 must check this per page.

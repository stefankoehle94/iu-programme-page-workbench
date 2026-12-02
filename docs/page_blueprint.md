# Page blueprint

Status: **Approved by Stefan 2026-12-02** (all *(proposal)* lines accepted as written).
Code that enforces it: `pipeline/build/` (Phase 4). If code and this page disagree, the code wins and this page gets fixed.

## What a page is
- One merged page per programme (Handover §12 default; still an assumption until IU answers).
  It shows the deciding facts for each study model the programme has.
- Built from facts with status `approved` or `auto_accepted` only (Stefan, 2026-12-02).
- Exactly one primary CTA, marked `data-cta="primary"`. Other links are plain links.
- Gaps are not shown to visitors. They go to `report.json` and the workbench (Stefan, 2026-12-02).

## Sections, in this order
The order follows the 5 deciding questions (Handover §2). *(proposal: same order on every default page; Phase 6 variants reorder.)*

| # | Section | Heading *(proposal)* | Fact fields (`config/fact_fields.yaml`) |
|---|---|---|---|
| 0 | Hero | "{Programme} ({degree}) studieren" + one sentence on what you study | degree, study_models |
| 0b | Fact box "Kurz und knapp" (added 2026-12-02, Phase 4b) | "Kurz und knapp" | degree, study_models, duration, price, ects — built by code, no model text |
| 1 | Can I get in? | "Kann ich das studieren?" | admission_abitur, admission_ohne_abitur, nc |
| 2 | Can I afford it? | "Was kostet das Studium?" | price, trial_month, funding |
| 3 | Can I manage it alongside my life? | "Passt das Studium in mein Leben?" | duration, study_start, exam_format |
| 4 | Is it recognised? | "Ist der Abschluss anerkannt?" | state_recognition, accreditation, degree, ects |
| 5 | Where does it lead? | "Was kann ich danach machen?" | career_fields, next_degree |
| 6 | Next step | One sentence + the primary CTA | — |

- Facts that differ per study model (`scope: model`, e.g. price, duration) go in one small table per section: one row per study model. *(proposal)*
- A section whose fields all have no usable fact is left out of the page and reported as a gap. A section with some facts shows only those. *(proposal)*
- Length: 2–5 sentences per section, plus the table. *(proposal)*

## The one CTA
- Where: once, in section 6 "Next step". Hero has no button. *(proposal; alternative: in the hero instead)*
- Label and target for the default page: "Studienbroschüre anfordern" (Handover §5.2: exploring → brochure). *(proposal)*
- Target URL: `#` until Phase 7 builds the local "Danke – das ist eine Fallstudie" page. *(proposal)*

## Head
- `<html lang="de">`, one `<title>`, one German meta description, one `<h1>` (the hero heading).
- `noindex` and the "Fallstudie – nicht die offizielle IU-Seite" banner (Handover §6.1) are added when the page is served locally (Phase 7), not in the built file, so the SEO check scores the page itself. *(proposal)*

## Sentence types (see `docs/verification_rubric.md`)
- **fact**: states something checkable about the programme or IU. Must cite ≥ 1 fact id.
- **framing**: question, transition or invitation with no new information. Cites nothing.

## Open
- Every *(proposal)* above.

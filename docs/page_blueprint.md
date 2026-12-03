# Page blueprint: the overview page

Status: **Part 2 is approved (the user via Control, 2026-12-03) and built in Phase B**:
section order in `config/build.yaml` `sections`, CTA places in `cta.places`, gate limit in
`config/text_rules.yaml` `cta.max_primary`. Part 1 is the older blueprint (2026-12-02), kept for
history. Not built yet: the optional mobile sticky bar and the FAQ text link in admission. If
code and this page disagree, the code wins and this page gets fixed.

## Part 1 — Blueprint of 2026-12-02 (replaced by Part 2 on 2026-12-03)
- One overview page per programme (scope reduced 2026-12-02). It shows the deciding facts for
  each study model the programme has.
- Built from facts with status `approved` or `auto_accepted` only.
- Exactly one primary CTA, marked `data-cta="primary"` ("Studienbroschüre anfordern"), in the
  hero above the fold; the header has the same next step as an outline button (secondary).
- H1 = the primary keyword as an exact phrase; the degree in a subline ("Bachelor · B.A.").
- Gaps are not shown to visitors; they go to `report.json` and the Workbench.

| # | Section | Heading | Fact fields |
|---|---|---|---|
| 0 | Hero | H1 from the primary keyword + subline with the degree | degree, study_models |
| 0b | Fact box "Kurz und knapp" | built by code, no model text | degree, study_models, duration, price, ects |
| 1 | Content | "Was lernst Du in {Programme}?" | contents, specialisations, modules_per_semester, practice, learning_method, semester_abroad |
| 2 | Can I get in? | "Kann ich {Programme} studieren?" | admission_abitur, admission_ohne_abitur, admission_first_degree, nc |
| 3 | Can I afford it? | "Welche Kosten hat das Studium {Programme}?" | price, trial_month, funding |
| 4 | Does it fit my life? | "Passt das Studium in mein Leben?" | duration, study_start, exam_format |
| 5 | Is it recognised? | "Ist der Abschluss anerkannt?" | state_recognition, accreditation, degree, ects |
| 6 | Where does it lead? | "Was kann ich danach machen?" | career_fields, next_degree |
| 7 | FAQ | "Häufige Fragen" | questions from the keyword map, answered from facts |
| 8 | Next step | "Dein nächster Schritt": one sentence | — |

(The exact order and headings come from `config/page_types.yaml` and `config/build.yaml`.)

## Part 2 — Overview blueprint with CTA positions (approved 2026-12-03, built)

Rules: `docs/style_guide.md` Part 1 (copy) and Part 2 (CTA). Journey stage: **exploring**
(the overview page's visitor comes from search). Primary CTA everywhere = the same label and
target: „Studienbroschüre anfordern". ⬛ = primary button, ▫ = text link only, — = nothing.

| # | Section | Answers | CTA | Why there |
|---|---|---|---|---|
| 0 | Hero: H1 = primary keyword, subline "Bachelor · B.A.", 1–2 sentences what you study | What is it? | ⬛ primary | attention is highest at the top; a returning visitor acts at once (R-NNG-SCROLL) |
| 1 | Fact box "Kurz und knapp": duration, price per model, ECTS, start, recognition | the 5 facts at a glance | — | the facts must be visible without the brochure (style guide D1) |
| 2 | "Welche Kosten hat das Studium {Programme}?" price table per model, trial month, funding | Can I afford it? | ⬛ primary, worded for cost: line „Alle Preise und Förderwege in der Broschüre" | cost is the first question for many (R-EAB-COST); moved up from #3 *(proposal)* |
| 3 | "Kann ich {Programme} studieren?" admission with/without Abitur, NC | Can I get in? | ▫ link to FAQ "ohne Abitur" | objection answered in place |
| 4 | "Passt das Studium in mein Leben?" duration table, start, exam format | Does it fit? | — | |
| 4a | "Welches Studienmodell passt zu Dir?" one block per model (what it is, who it suits, time model) from that model's facts only, each ending with its live iu.de page *(the user, 2026-12-03)* | Which model suits me? | ▫ link to the model's iu.de page | the model pages were unreachable from the overview |
| 5 | "Ist der Abschluss anerkannt?" recognition, accreditation, ECTS | Is it recognised? | — | proof as facts (style guide rule 11) |
| 6 | "Was lernst Du in {Programme}?" contents, specialisations | What do I learn? | — | |
| 7 | "Was kann ich danach machen?" career fields (outside-world facts, framed), next degree | Where does it lead? | — | |
| 8 | FAQ: NC, ohne Abitur, Dauer, Kosten, Anerkennung (from the keyword map) | the remaining objections | — | (R-NNG-FAQ) |
| 9 | Next step: what happens after the request (one sentence) | What now? | ⬛ primary | long, complex offers convert after the content (R-UNBOUNCE, Weak) |
| — | Mobile only: sticky bar with the primary CTA, hidden while a form field has focus | | ⬛ primary (optional, to be tested) | evidence weak (R-CRE); never cover focus (R-WCAG 2.4.11) |

**Count:** 3 primary buttons with one label and one target (hero, after cost, end), plus an
optional mobile sticky bar. iu.de today shows 4–6 brochure buttons.

**Changes against Part 1 (all approved by the user, 2026-12-03):**
1. Cost moves from section 3 to section 2 (right after the fact box).
2. The primary CTA appears 3 times instead of once; the `one_primary_cta` gate becomes "one
   primary label and target, at most 3 times" (style guide Part 2).
3. "Was lernst Du?" moves after the deciding questions (it answers no deciding question).
4. The comparing/deciding CTAs (Studienberatung, Bewerbung) stay off the overview page.

Sources: see `docs/style_guide.md` (keys R-…).

# Style guide: how an IU overview page talks

Status: **Version 2, approved by the user (2026-12-03, "Yes, start Phase B"); rule 15 added 2026-12-04 (overview basics, approved).** Parts 1 and 2 are
in the writer and reviser prompts (v7) and the CTA gate. Part 3 stays a draft. Word lists still
live in `config/text_rules.yaml`.
If this page and the code disagree, the code wins and this page gets fixed.

Evidence strength: **Strong** = law, standard or peer-reviewed meta-analysis; **Medium** =
usability research with a stated method (NN/g, Baymard); **Weak** = vendor or agency case study.
Sources are listed at the end (keys R-…). Rules marked *(ours)* are our own call, not a source's.

## What we saw on today's iu.de overview pages (fetched 2026-12-03)

Three hubs (BA Soziale Arbeit, BSc Psychologie, BA Betriebswirtschaftslehre) share one template:
H1 "Bachelor {Programme} ({degree})" → a slogan H2 → careers (3 roles) → "Wie möchtest Du …
studieren?" (one tile per study model, badges like "Beliebt") → brochure form → 5 FAQ → "Warum
Du … studieren solltest" → "So sieht Dein … Studium aus" → "Blick in die Zukunft".

- **What works:** Du everywhere; FAQ built from real search questions (NC, ohne Abitur, Dauer,
  Stadt); one clear offer (the free brochure); study models side by side.
- **What we change:** no price or duration on the hub (the visitor's 2nd question needs a click
  away); the brochure CTA appears 4–6 times; long nominal sentences ("Durch die Kombination
  professionsspezifischer und transdisziplinärer Wissenschaftsbestände …"); claims nobody can
  back ("Dein Job ist absolut krisensicher"); slogans as headings ("Deine Zukunft. Startet sozial
  durch.") that answer no question; the H1 puts the degree between the keyword's words.

## Part 1 — Copy rules

Each rule: one line, why (source), a good and a bad German example.

### 1. Du, never Sie (gate)
**Rule:** Address the reader as "Du/Dein" (capitalised, as iu.de does); never "Sie/Ihr".
**Why:** IU's brand voice and principle 2; mixing forms reads as two authors (R-IU-PRINC).
- Gut: „Du kannst jederzeit starten."
- Schlecht: „Sie können jederzeit starten."

- Judge findings (the user 2026-12-07): only a formal address to the reader ("Sie müssen …" about a programme is not one), pressure and an unsupported claim block. Every other style point is a note for the writer. A programme name is never inflected, declined or flagged, and a word that is IU's own term inside a cited fact is never a failure.

### 2. Answer first
**Rule:** Each section opens with the direct answer to its heading's question, in one sentence; details follow.
**Why:** Readers skim and stop early; the inverted pyramid keeps the point for those who leave after one sentence (R-NNG-PYRAMID, R-NNG-F).
- Gut: „Ja, Du kannst ohne Abitur studieren, wenn Du eine Berufsausbildung und Berufserfahrung hast."
- Schlecht: „Der Zugang zum Studium ist vielfältig geregelt und hängt von verschiedenen Faktoren ab …"

### 3. Keep sentences short (score: readability)
- Short sentences, everyday words: on average at most 12 words per sentence, none over 20; one statement per sentence; a verb, not a noun chain. Target Flesch-Amstad ≥ 50 (lowered from 60 by the user 2026-12-07).
**Why:** Concise text tested 58 % more usable, the combined concise-scannable-objective version 124 % (R-NNG-CSO); German readability indices weigh sentence length and nesting (R-HOHENHEIM).
- Gut: „Du lernst Methoden der Beratung. Du übst sie in Fallbeispielen."
- Schlecht: „Durch die Kombination professionsspezifischer und transdisziplinärer Wissenschaftsbestände erhältst Du einen Abschluss, der Dich befähigt …"

### 4. Objective, never hype
**Rule:** Say what is true and checkable; no superlatives, no "beliebt", "einzigartig", "Karrieresprungbrett".
**Why:** Removing promotional language alone made a site 27 % more usable; users "detest" marketing fluff and trust ad-like content less (R-NNG-CSO, R-NNG-UNI).
- Gut: „Das Studium dauert in Vollzeit 36 Monate."
- Schlecht: „Dein zukunftsreiches Studium mit maximalem Praxisbezug!"

### 5. Specific numbers as digits
**Rule:** Facts that are numbers appear as digits with their unit and scope: „36 Monate", „329 € im Monat (Vollzeit)", „180 ECTS".
**Why:** Digits stop the scanning eye even inside text people otherwise skip (R-NNG-NUM).
- Gut: „In Teilzeit dauert es 48 Monate."
- Schlecht: „In Teilzeit dauert es vier Jahre und damit etwas länger."

### 6. Every claim has its fact (gate)
**Rule:** A sentence that states something about the programme cites a verified fact; a sentence with no fact adds no information.
**Why:** IU principle 1 (never invent a fact); verification rubric (R-IU-PRINC).
- Gut: „Der Bachelor ist staatlich anerkannt." (cites the recognition fact)
- Schlecht: „Dein Job ist absolut krisensicher." (no source can back it)

### 6a. Facts that help a student decide (the user, 2026-12-03; `docs/fact_model.md` §5)
**Rule:** Every claim is one clear statement with one proven source. IU's own pages prove only IU's offer (price, duration, models, admission, content). Jobs, pay, demand, recognition and "future-proof" come only from official public sources (e.g. Bundesagentur für Arbeit, IAB, BIBB, Destatis, Akkreditierungsrat), never from IU. Name the publisher and the date inside the sentence; no source list, no footnotes. Pay is always the market median of a named job. Show fewer, stronger facts: no fact, no sentence; a gap stays off the page.
**Why:** IU principle 1 and the user's fact model decisions Q1–Q5 (`docs/fact_model.md`); objective, checkable statements test as more usable than claims (R-NNG-CSO).
- Gut: „Laut Bundesagentur für Arbeit (Stand 2025) verdienen Sozialarbeiter:innen im Median {Betrag} € brutto im Monat." ({Betrag} only from that fact; never typed in)
- Schlecht: „Mit dem Abschluss verdienst Du richtig gut." / „Dein Job ist zukunftssicher."

### 7. No pressure (gate)
**Rule:** No fake urgency, scarcity or deadline; no promise of outcomes („garantiert", „sicher", „Jobgarantie").
**Why:** Fake countdowns and urgency are unfair commercial practices; the EU sweep found them on 42 of 399 shops (R-UCPD, R-EU-SWEEP, R-NNG-DECEPT).
- Gut: „Du kannst jederzeit starten."
- Schlecht: „Nur noch heute: Jetzt einschreiben und sparen!"

### 8. Headings are the visitor's questions
**Rule:** Every deciding section has a question heading in the visitor's words, naming the programme once where it helps search.
**Why:** Many readers scan headings only (layer-cake pattern); prospective students arrive with these questions (R-NNG-F, R-NNG-UNI).
- Gut: „Was kostet das Studium Soziale Arbeit?"
- Schlecht: „Deine Zukunft. Startet sozial durch."

### 9. Scannable chunks
**Rule:** 2–5 sentences per section; facts that differ per study model go in one small table, not in prose.
**Why:** Scannable layout tested 47 % more usable; tables made cost pages findable (R-NNG-CSO, R-SPARKBOX-COST).
- Gut: a table „Fernstudium Vollzeit · 36 Monate · 329 €/Monat".
- Schlecht: one paragraph listing every model's price and duration.

### 10. Handle the real objections
**Rule:** The FAQ answers the questions people search for (NC, ohne Abitur, Dauer, Kosten, Anerkennung) with a direct first sentence; it never repeats the page word for word.
**Why:** FAQ readers are often judging the offer before they commit; FAQs work when built from real user questions (R-NNG-FAQ); iu.de's own FAQ topics match search demand.
- Gut: „Brauche ich einen NC? Nein, für das Fernstudium gibt es keinen NC."
- Schlecht: „Brauche ich einen NC? Informiere Dich gern in unserer Broschüre."

### 11. Proof is a fact, not an adjective
**Rule:** Show proof as a checkable fact with its source (state recognition, accreditation, ECTS); quotes from students only when IU provides them, with name and study model.
**Why:** Students trusted content from current students more, and distrusted ad-like claims (R-NNG-UNI); photos with testimonials raise recall (R-CXL-PROOF, Weak).
- Gut: „Der Studiengang ist von der FIBAA akkreditiert." (fact with source)
- Schlecht: „Tausende zufriedene Studierende vertrauen uns."

### 12. Plain words, explained once (gate inside Tone & voice)
**Rule:** Use the glossary's preferred words; a term the reader may not know (ECTS, Modul, Präsenzphase) is explained the first time.
**Why:** Prospective students don't know university jargon yet (R-NNG-UNI).
- Gut: „180 ECTS-Punkte, also die Leistungspunkte für einen Bachelor."
- Schlecht: „Credit Points gemäß Modulhandbuch."

### 13. Decision support, not a sales pitch
**Rule:** Where study models differ, name the trade-off neutrally so the reader can choose („Vollzeit: schneller fertig · Teilzeit: weniger pro Woche").
**Why:** Comparing options is the visitor's job on this page; equal weight avoids steering (R-SCHEIB for not overloading; principle 4).
- Gut: „In Teilzeit brauchst Du länger, lernst aber weniger Stunden pro Woche."
- Schlecht: „Beliebt: Fernstudium – flexibel & praxisnah!"

### 14. Link and button text says where it goes
**Rule:** Labels name the destination or result („Studienbroschüre anfordern"); never "Mehr anzeigen", "hier", "Learn more" alone.
**Why:** Generic labels have poor information scent and fail screen-reader users (R-NNG-LINKS, R-WCAG).
- Gut: „Studienbroschüre anfordern"
- Schlecht: „Mehr erfahren"

### 15. Overview basics (the user, approved 2026-12-04; spec `docs/superpowers/specs/2026-12-04-overview-page-basics-design.md`)
- **R1 Each fact said once (gate `fact_once`).** A fact is cited by sentences in one section only;
  the FAQ is excepted (a different job). Code summaries (hero chips, the cost & time table, the
  proof strip) are exempt, but a sentence never repeats a value its own section's table shows.
  ECTS belongs to „Ist der Abschluss anerkannt?" only.
- **R2 The hook is framing (gate `hook_framing`, and the judge).** The hero's first line names
  what the field is about in the visitor's terms. No digit, no cited fact, no claim, promise or
  superlative (config `hook_claim_words`); never iu.de's slogan.
- **R3 A card per study model (gate `layer_cards`).** Every study model the facts name has a card
  with its live iu.de page; time models (Vollzeit, Teilzeit) are bullets inside the card.
- **R6 The form never claims a real transfer while it is a test (gate `mock_honest`).** It says
  „Testformular: Deine Angaben bleiben auf diesem Rechner." and posts only to the local `/lead`.
- **R8 Pictures only from IU, each with its reason (gate `images_logged`).** A slot without a
  matching IU picture stays empty.
- **R5 FAQ answer first (gate `faq_answer_first`).** A yes/no question is answered „Ja …" or
  „Nein …" first; the detail follows.
- **R7 No automation-risk numbers (gate `no_risk_stats`).** They read as a warning and don't help
  decide; such facts are held back from the writer.
- **Role cards** (`why`): a role and what you do there, from career facts only; outside-world
  roles framed „typisch …", IU's career fields as „Mögliche Berufsfelder", never an outcome.
- **Why at IU** (`why_iu`): 3–5 IU offer facts, one per sentence, the model named where the fact
  is model-specific; no comparison with other universities, no adjectives about IU.

### 16. Hard-fact copy (guideline update, the user approved 2026-12-04: "Yes, send all")
Source: `docs/reviews/2026-12-04_guideline-update-proposal.md` (sections C and E). Checks: `pipeline/build/guide_checks.py`.
- **C5 Hard fact first** (check `hard_fact_first`): each section's first sentence carries its most decisive fact, then what it means for the reader. *Control's call 2026-12-04:* in a section with a table or block, that lead sentence may repeat exactly ONE of its values; `fact_once` still fails any further repeat.
- **C6 A fact in every paragraph** (check `fact_density`): prose paragraphs in why, why_iu, admission, content, recognition and FAQ answers each cite a fact. A code-built table or block counts as its section's hard fact; lead and contact are exempt.
- **C7 No vague filler** (check `vague_filler`, list in `config/text_rules.yaml` `vague_filler`).
- **C8 Hook and chips together** (check `hook_chips`): the hook line, then the 3 chips directly under it; never a slogan alone.
- **C9 Trade-offs in numbers** (check `tradeoff_numbers`, words in `tradeoff_words`): „flexibel" only with the hours, months or euros a fact gives.
- **C1 Front-load**, **C2 what the fact means for you**, **C4 microcopy only from facts**: wording rules for the writer and reviser; the judge reports them as `style` findings.
- Gut: „Das Fernstudium kostet regulär ab 259 € im Monat; im Dualen Studium zahlst Du 0 €. So planst Du Deine Kosten genau."
- Schlecht: „Dich erwarten vielfältige Möglichkeiten und ein flexibles Studium."

## Part 2 — Calls to action (CTA)

### Which CTA per journey stage
| Stage (Handover §5.2) | Visitor | Primary CTA | Why |
|---|---|---|---|
| Exploring | first visit, from search | **Studienplatz sichern** (the user's decision, 2026-12-03); **Studienbroschüre anfordern** as the secondary button | the user chose the apply step as primary; the brochure stays the low-commitment option beside it (R-UPCEA-RFI, R-EAB-FORM) |
| Comparing | returning, looks at prices and models | **Studienberatung buchen** (or compare programmes) | questions left are personal; contact info is a top frustration when missing (R-RNL-2025) |
| Deciding | known lead | **Jetzt bewerben** | only once the facts are seen; asking early is pressure (principle 4) |

The overview's one primary CTA is **„Studienplatz sichern"** (the user's decision, 2026-12-03,
Control question card: "Yes, Studienplatz sichern", chosen after being told this guide calls an
early apply ask pressure). **„Studienbroschüre anfordern"** is a visible secondary outline
button (`data-cta="secondary"`) beside it in the hero and at the end. Principle 4 is why the
rest of the copy stays pressure-free: no urgency, no deadline, no promise around the buttons.
The button labels themselves are fixed and are never a tone finding. Parked: a brochure pop-up
for visitors who show no interest (later, with tracking and A/B).

### Where, and how many
Gate `one_primary_cta` (approved 2026-12-03, "Yes, same CTA up to 3×"): the buttons marked
`data-cta="primary"` share one label and one target and appear 1 to 3 times
(`config/text_rules.yaml` `cta.max_primary`); other links are secondary.
1. **One primary CTA, one label, one target**, repeated at most at 3 fixed places *(ours: hero, after cost, end)*. Never a second, different primary action on the same page.
   Why: more options lower choice satisfaction (R-SCHEIB); iu.de shows the same brochure button 4–6 times, which adds nothing after the third. *(ours)*
2. **Hero (above the fold):** the primary CTA, so a returning visitor can act at once; visible attention is highest at the top (R-NNG-SCROLL).
3. **After the cost section:** the same CTA, worded as the next step for cost questions („Preise und Förderung in der Broschüre"); the cost question is the most frequent reason to look further (R-EAB-COST, Medium-Weak).
4. **End of page (next step):** one sentence on what happens next, then the CTA. Long, complex offers convert after the content (R-UNBOUNCE, Weak).
5. **Sticky bar on mobile:** at most one, only the primary CTA, never covering focused content (R-NNG-STICKY, R-WCAG 2.4.11); evidence for a lift is weak (R-CRE), so it is optional and must be tested.
6. **FAQ and decision-question sections:** no button; a plain text link to the cost or admission section is allowed *(ours)*.
- Gut: three identical „Studienplatz sichern" buttons (hero, after cost, end), with „Studienbroschüre anfordern" as an outline button beside it in the hero and at the end.
- Schlecht: „Studienplatz sichern", „Studienbroschüre anfordern" and „Beratung buchen" as three equal primary buttons.

### Primary vs secondary (table E, approved 2026-12-04; check `cta_roles`)
| | Primary | Secondary |
|---|---|---|
| Label | „Studienplatz sichern" | „Studienbroschüre anfordern" |
| Look | filled button | outline button, never more prominent than the primary |
| Where | hero, after cost & time, end (max 3) | hero (next to the primary) and the lead/brochure section |
| For whom | visitors who have decided | visitors still exploring |
- Never two filled buttons side by side; no third button type (advice, apply).
- **K2/K3:** model cards, the finder result and contact (Studienberatung) use text links or the form, never a button; the finder result pre-fills the form.
- **K4:** the mobile sticky bar (primary only, after the hero leaves the screen, hidden while a form field has focus) is an A/B idea, off by default (`config/build.yaml` `cta.sticky_bar: false`, check `sticky_bars`). Swapping primary and secondary is an A/B idea too (`docs/experiment_plan.md`).

### The CTA's own words
- Verb + object, the result is clear: „Studienplatz sichern", „Studienbroschüre anfordern". Under the button one line: what you get and that it is free and without obligation (only if IU's form confirms it).
- No urgency („jetzt sofort"), no price promise next to the button (rule 7; R-UCPD).

## Part 3 — Design and interaction rules (proposal 2026-12-02; D1, D2, D3, D6, D7, D10 approved by the user 2026-12-04)

> **Approved 2026-12-04** ("Yes, send all", guideline update U3 = D2, U5 = D1, D3, D6, D7, D10). Checks: D2 → `deciding_open`; D3 → `model_equal_weight`; D6 → the Lighthouse accessibility audit (contrast, target size) and `image_alt`; D7 → `sticky_bars`; D10 → `finder_rules`. **D1 is not counted:** it needs a browser to measure screens, and in the approved section order admission is section 6 (raised to Control 2026-12-04). New from the update: **U1** lead form (≤ 4 required fields, one column, `required`/`type=email`, inline validation after leaving a field, errors clear when fixed; check `lead_form`); **U4** the hero shows the page continues (the section nav follows it; check `continue_cue`). U2 (2-step vs 1-step form) is an A/B idea (`docs/experiment_plan.md`).
>
> The other drafts (D4, D5, D8, D9, D11, D12) stay **DRAFT, waiting for Stefan's approval.** Not enforced by any check yet. Not added through the rule-improvement loop (§3.5); if Stefan wants these rules, they go through that loop like any other change. Numbers marked *(ours)* are our own proposals, not taken from a source. Evidence, source keys (R-…) and strength ratings are in `docs/design_system.md` (Parts 2–3). If approved, rules that can be counted should move to `config/` and get a planted-error test.

Layout and content order
- D1. The 5 deciding facts (admission, cost, time model/duration, recognition, career) are visible in the first two screens *(ours, based on NN/g's 74 % viewing-time figure)*, as text, not inside a brochure. (G1, G3; R-NNG-SCROLL, R-RNL-2025)
- D2. Deciding answers are never collapsed. Accordions only for secondary, independent detail (e.g. single modules, extra FAQ). (G2; R-NNG-ACC)
- D3. Study models are compared with the same visual weight: same button style, no badge like "Beliebt" unless a source backs it. (G9; principle 4)

Calls to action
- D4. One primary CTA (one label, one target, up to 3 places; superseded by Part 2, 2026-12-03) (principle 3). Header, floating contact and banners must not add a second primary button. (G4)
- D5. No promotions, discount codes or deadlines in the hero or next to the CTA. A deadline shown anywhere must be true and carry a year *(year: ours, from Handover §1 finding)*. (G5; R-UCPD Annex I.7, R-NNG-DECEPT)

Accessibility and mobile
- D6. Text contrast at least 4.5:1, interactive targets at least 24×24 CSS px, visible focus, informative images have alt text. (WCAG 2.2 SC 1.4.3, 2.5.8, 1.1.1; R-WCAG)
- D7. At most one fixed/sticky bar on small screens *(ours)*, and it must never cover a focused element. (G6; R-NNG-STICKY, WCAG 2.2 SC 2.4.11)
- D8. No render-blocking third-party scripts on our pages. (G7; R-WEBDEV-3P)

Interactivity and personalisation
- D9. Steering is chosen by the visitor and visible ("Was ist Dir wichtig?"), and it reorders blocks; it never hides a fact. (R-SUNDAR, R-AGUIRRE; Handover §5.4)
- D10. Interactive tools ask only essential inputs (≤ 4 *(ours)*; Handover §5.2 C needs one), show the result on the page at once, explain how it is worked out, and never ask for an email or name to show a result. (R-NNG-CALC1, R-NNG-CALC2; principle 5)
- D11. Steering state lives in the URL (`?intent=`), not in cookies or local storage. (R-TDDDG § 25 — legal check still open)
- D12. Don't claim an interactive feature raises conversion until our own test shows it; current outside evidence for quizzes is weak. (R-YANG, R-ASU)

## Sources
| Key | Source | Year | Strength |
|---|---|---|---|
| R-IU-PRINC | IU case brief, principles 1–5 (`docs/principles.md`) | 2026 | binding |
| R-NNG-CSO | NN/g, J. Morkes & J. Nielsen, "Concise, SCANNABLE, and Objective: How to Write for the Web", https://www.nngroup.com/articles/concise-scannable-and-objective-how-to-write-for-the-web/ — 51 users, 5 conditions | 1997 | Medium (one study, old) |
| R-NNG-PYRAMID | NN/g, A. Schade, "Inverted Pyramid: Writing for Comprehension", https://www.nngroup.com/articles/inverted-pyramid/ | 2018 | Medium |
| R-NNG-F | NN/g, K. Pernice, "F-Shaped Pattern of Reading on the Web: Misunderstood, But Still Relevant", https://www.nngroup.com/articles/f-shaped-pattern-reading-web-content/ | 2017 | Medium (eyetracking) |
| R-NNG-NUM | NN/g, "Show Numbers as Numerals When Writing for Online Readers", https://www.nngroup.com/articles/web-writing-show-numbers-as-numerals/ | 2016 | Medium (eyetracking) |
| R-NNG-UNI | NN/g, K. Sherwin, "University Websites: Top 10 Design Guidelines", https://www.nngroup.com/articles/university-sites/ — 57 sites, 33 users | 2016 | Medium |
| R-NNG-FAQ | NN/g, "FAQs Still Deliver Great Value", https://www.nngroup.com/articles/faqs-deliver-value/ ; report "Strategic Design for FAQs" | — | Medium |
| R-NNG-LINKS | NN/g, "'Learn More' Links: You Can Do Better", https://www.nngroup.com/articles/learn-more-links/ | — | Medium |
| R-NNG-SCROLL, R-NNG-STICKY, R-NNG-DECEPT, R-SCHEIB, R-UCPD, R-WCAG, R-CRE, R-RNL-2025 | see `docs/design_system.md` source tables | — | as rated there |
| R-EU-SWEEP | European Commission press release IP/23/418, dark-pattern sweep (399 shops, 42 fake countdowns) | 2023 | Strong (authority finding) |
| R-HOHENHEIM | Hohenheimer Verständlichkeitsindex (Brettschneider et al.): sentence length, share of sentences > 20 words, nesting; summary at https://wishare.univie.ac.at/fileadmin/user_upload/p_wishare/Wann_ist_ein_Satz_zu_lang.pdf | — | Medium |
| R-SPARKBOX-COST | Sparkbox, usability review of 4 university sites: cost found on a page labelled "cost", in a table, https://sparkbox.com/foundry/user_experience_tips_website_organization_for_higher_education_websites | — | Weak-Medium |
| R-EAB-COST | EAB, "Enrollment-optimized website" guide: cost is the top factor, "a single, scannable cost block", https://eab.com/wp-content/uploads/2023/11/37432-ES-Enrollment-Optimized-Website-IG-Web.pdf | 2023 | Medium-Weak (vendor) |
| R-EAB-FORM | EAB Inquiry Form Builder: short forms, optional non-essential fields, https://attachment.eab.com/wp-content/uploads/2019/07/Tool-13-Inquiry-Form-Builder.pdf | 2019 | Weak |
| R-UPCEA-RFI | UPCEA, "Generation Z Requesting Information" (audit of 100 inquiry forms), https://upcea.edu/wp-content/uploads/2020/09/Generation-Z-Requesting-Information_whitepaper_Sept-22-2020.pdf | 2020 | Weak-Medium |
| R-UNBOUNCE | Unbounce, CTA placement case study, https://unbounce.com/conversion-rate-optimization/landing-page-cta-placement/ | — | Weak |
| R-CXL-PROOF | CXL, "Which types of social proof work best", https://cxl.com/research-study/social-proof/ | — | Weak (recall, not conversion) |

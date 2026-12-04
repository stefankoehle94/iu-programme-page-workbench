# Guideline update proposal: SEO, UX, copy, CTA (2026-12-04)

Status: APPROVED by the user 2026-12-04 ("Yes, send all"). On approval, Build pages moves each rule into
`docs/style_guide.md` / `docs/seo_rules.md` / config, with a check and a planted error where it can be counted.
Evidence: **Strong** = official docs / standard / peer-reviewed; **Medium** = usability research with method
(NN/g, Baymard); **Weak** = vendor blog or single case. *(ours)* = our call.
Already in our guides and kept: answer first, short sentences, objective, digits, every claim a fact,
no pressure, question headings, scannable chunks, link text says where it goes, one primary CTA ×3.

## A. SEO and AI search
| # | Rule (new or changed) | Why | Evidence |
|---|---|---|---|
| S1 | Links are real `<a href>` with descriptive anchor text, not chained next to each other; every study model page and the relevant IU pages (admission, financing, trial month) are linked from the section that talks about them | Google uses anchor text and internal links to understand pages; generic "hier" fails users and Google | Strong: Google link best practices |
| S2 | Structured data = schema.org **EducationalOccupationalProgram** + BreadcrumbList, values only from facts. **Not Course**: Google's course markup excludes academic degree summary pages. FAQPage optional (FAQ rich results stopped in 2026) | correct type for a degree overview; no false rich-result hopes | Strong: Google course-info docs; our seo_rules |
| S3 | A visible line "Stand der Angaben: <Monat Jahr>" (date of the newest fact check) and IU as the publisher; no person names | people-first content: clear who/when; AI answers favour sources with recency metadata | Strong: Google helpful content ("Who"); Weak–Medium: 2025 citation audit |
| S4 | Keep numbers with publisher in the sentence ("Laut Bundesagentur … Stand 2025"): it makes sentences quotable for AI answers | adding citations/statistics raised visibility in generative answers (effect size disputed) | Medium: GEO paper (KDD 2024) + 2026 survey caveat |
| S5 | Title ≤ 60, meta description ≤ 155 characters *(ours)*; one H1, H2→H3 without jumps *(ours, accessibility)* | Google sets no fixed limit and heading order isn't a ranking rule; we keep them for clean snippets and screen readers | Strong (Google: no limit) + ours |
| S6 | Important content is text, not inside images or JS-only widgets: the finder's results also exist as text on the page (model cards, cost table) | crawlers and AI read text; the finder is extra, not the only place a fact lives | Strong: Google AI features docs |

## B. UX
| # | Rule | Why | Evidence |
|---|---|---|---|
| U1 | Lead form: single column; required fields ≤ 4 (interest, first name, last name, email); phone optional; HTML `required`/`type=email`; inline validation that confirms good entries and doesn't fire too early; errors vanish when fixed | most forms can lose 20–60 % of fields; inline-validation pitfalls are common | Medium: Baymard; Google forms playbook |
| U2 | 2-step vs 1-step form is an **A/B test**, not a rule (default: 2-step like iu.de) | evidence is mixed; drop-off at step 2 happens | Weak (vendor tests) |
| U3 | Deciding answers (cost, admission, duration, recognition, career) are never collapsed; accordions only for extra detail (job role details, single modules, extra FAQ) — approves draft D2 | hidden answers get missed | Medium: NN/g (our draft D2) |
| U4 | The hero shows that the page continues (no "false bottom"): the next section's heading or a cue is visible on first screen | people scroll when what they see promises more | Medium–Weak: NN/g via CXL |
| U5 | Approve drafts D1 (5 deciding facts in the first two screens), D3 (models with equal visual weight, no "Beliebt"), D6 (WCAG contrast 4.5:1, targets ≥ 24 px, alt text), D7 (max. one sticky bar on mobile, never covers focus), D10 (finder ≤ 4 questions, result shown at once, never asks for email to show a result) | already researched in `docs/design_system.md` | Strong (WCAG) / Medium (NN/g) |

## C. Copy
| # | Rule | Why | Evidence |
|---|---|---|---|
| C1 | Front-load: headings and first sentences start with the key word ("Kosten: …" no; "Was kostet …?" then "Das Fernstudium kostet …") | readers scan the first words of lines | Medium: NN/g F-pattern (in guide), Weak secondary |
| C2 | Each section's first sentence says what the fact **means for the reader**, built only from facts ("Du kannst neben dem Job studieren: In Teilzeit II sind es ca. 15 Stunden pro Woche.") | the user's "AHA" feedback; benefit framing beats bare features | Weak (copy tests) + the user |
| C3 | Hook line + 3 chips stay the hero; the hook is framing, never a claim (R2) | value proposition must be clear in seconds | Weak–Medium (HubSpot, VWO, NN/g) |
| C4 | Microcopy under buttons only from facts ("kostenlos und unverbindlich" only if IU's brochure fact says so) | risk reducers help, but only if true | Weak (CRE) + principle 1 |

## D. CTA distribution
| # | Rule | Why | Evidence |
|---|---|---|---|
| K1 | Keep: primary „Studienplatz sichern" at hero, after cost & time, at the end (max 3); brochure as secondary in hero and the lead section | complex offers need content before the ask; returning visitors act at once | Weak–Medium (CXL, Unbounce) |
| K2 | Model cards, finder result and contact use **text links / the form**, never a 4th primary button; the finder result pre-fills the form instead | one primary action per page | Medium (choice overload) + our gate |
| K3 | Contact (Studienberatung) is a text link in the contact section, not a button | it's the comparing-stage CTA; must not compete | ours (CTA by stage table) |
| K4 | Mobile sticky bar: only the primary, appears after the hero leaves the screen, hidden while a form field has focus — **test, not default** | lift evidence weak | Weak (CRE) + WCAG 2.4.11 |

## Sources
- Google, Link best practices: https://developers.google.com/search/docs/crawling-indexing/links-crawlable
- Google, Course info structured data (degree summary pages excluded): https://developers.google.com/search/docs/appearance/structured-data/course-info
- Google, Creating helpful, people-first content: https://developers.google.com/search/docs/fundamentals/creating-helpful-content
- GEO: Generative Engine Optimization (KDD 2024): https://arxiv.org/abs/2311.09735 ; critical survey 2023–2026: https://arxiv.org/pdf/2607.14035
- Baymard, inline form validation: https://baymard.com/blog/inline-form-validation ; form design: https://baymard.com/learn/form-design
- Google forms UX playbook: https://services.google.com/fh/files/events/pdf_forms_ux_playbook.pdf
- CXL, above the fold: https://cxl.com/blog/above-the-fold/ ; Unbounce CTA placement: https://unbounce.com/conversion-rate-optimization/landing-page-cta-placement/
- Rework, RFI form optimization (higher ed): https://resources.rework.com/libraries/higher-education-growth/rfi-form-optimization
- HubSpot, multi-step forms: https://blog.hubspot.com/marketing/multi-step-forms
- Existing sources (R-…) in `docs/style_guide.md` and `docs/design_system.md`.

## E. Added after the user's questions (2026-12-04)
**Primary vs secondary CTA (keeps the user's 2026-12-03 decision):**
| | Primary | Secondary |
|---|---|---|
| Label | „Studienplatz sichern" | „Studienbroschüre anfordern" |
| Look | filled button | outline button, never more prominent than the primary |
| Where | hero, after cost & time, end (max 3) | hero (next to the primary) and the lead/brochure section |
| For whom | visitors who have decided | visitors still exploring |
Never two filled buttons side by side; no third button type (advice, apply). Later A/B test: swap primary and secondary.

**Hard-fact copy:**
- C5 Hard fact first: each section's first sentence carries the most decisive number/name, then what it means for the reader.
- C6 At least one hard fact (number, date, name, place) per paragraph; code check (fact density).
- C7 No vague filler: banned list in config (e.g. vielfältig, zahlreiche, diverse, spannend, optimal, individuell, „Türen offen"); code check.
- C8 Attention = hook + hard facts together: hook line, then the 3 chips directly under it; never a slogan alone.
- C9 Trade-offs in numbers (durations, hours per week, prices), never "flexibel" alone.

Approved by the user 2026-12-04: "Yes, send all" (sections A–E).

# Soziale Arbeit: our page vs. iu.de (2026-12-04)

Compared: our build `data/pages/soziale-arbeit/page.json` (2026-12-04 09:43, kept round 4) and the live page
https://www.iu.de/bachelor/soziale-arbeit/ (snapshot 2026-12-03 + browser check 2026-12-04).
Rating = expected effect on leads (brochure requests / "Studienplatz sichern"), based on the best practices below.

## Best practices used (short)
1. Value proposition + primary CTA visible without scrolling; one main goal per page. (HubSpot, VWO)
2. Answer the 3 deciding questions on the page: do they have my programme, can I afford it, can I get in. Cost clarity is the top task. (NN/g via FIU, Enrollify, EAB)
3. Show outcomes: jobs the degree leads to, concretely. (FIU, Mississippi State)
4. Give the request-info offer a reason: say what the brochure contains; offer a human contact. (EAB, Texas Tech)
5. People read ~20 % of a page: scannable headings, lists, no repetition; plain language, ≤ 20 words a sentence. (NN/g, plainlanguage.gov)
6. Benefits over features: each line should make the reader care. (Unbounce, Practical eCommerce)
7. Risk reducers near the CTA ("kostenlos", "unverbindlich", trial) often lift clicks, but test them. (Conversion Rate Experts, Unbounce)
8. Proof (recognition, reviews, awards) builds trust; place it away from the form. (HubSpot, Unbounce)

## Where our page is better (keep)
| # | Difference | Live iu.de | Ours | Lead impact |
|---|---|---|---|---|
| K1 | Prices | none on the page ("Preise im Detail" only in the brochure) | all models, regular price, dual = 0 € | High (practice 2) |
| K2 | Time per week | missing | Teilzeit I ~25 h, Teilzeit II ~15 h | High: the lifestyle question |
| K3 | Admission | only in FAQ | own section, answer first | Medium |
| K4 | No hype | "absolut krisensicher", "unfassbar hilfreich", "Studium macht Spaß" (unbacked) | objective, facts only | Medium: trust; legal risk avoided |
| K5 | Primary CTA in hero | "Studienplatz sichern" only in the header | in hero, after cost, at the end | Medium |

## Where the live page is better (fix: these become rules)
| # | Difference | Live iu.de | Ours | Lead impact | Fix type |
|---|---|---|---|---|---|
| F1 | Professional recognition | "Staatlich anerkannte:r Sozialarbeiter:in / Sozialpädagog:in" | missing, although the fact exists (professional_recognition, auto_accepted) | **High**: for Soziale Arbeit this is a deciding fact | blueprint: required top fact per field; check |
| F2 | Hero hook | emotional benefit line ("Mach die Welt ein Stückchen gerechter") | 4 dry fact sentences incl. ECTS numbers | **High** (practices 1, 6) | style guide + blueprint: hero = 1 benefit line (framing) + 3 key facts as chips |
| F3 | Trust signals in the hero | seal "staatlich anerkannt", rating badges, award | none | **High** (practice 8) | blueprint: proof strip from facts only (recognition yes; ratings/awards need a fact + source) |
| F4 | Brochure offer | says what's inside: Inhalte, Zulassung, Preise; "kostenlos und unverbindlich" | "Hol Dir die Broschüre und informiere Dich in Ruhe." | **High** (practices 4, 7) | blueprint: CTA box with contents + risk reducer, from facts |
| F5 | Human contact | free Studienberatung, Rückruf, WhatsApp, phone | none | Medium-high (practice 4) | blueprint: contact block (fact: contact channels) |
| F6 | Jobs as concrete roles | 3 job cards with what you do (Kinder- und Jugendhilfe …) | fields list + median pay of "hoch komplexen Tätigkeiten" + "Maschinen könnten 9 %" | Medium-high (practice 3); the 9 % line reads as a warning | style guide: career = roles first; drop automation stats from lead pages |
| F7 | Study-model cards | scannable benefit bullets (flexibel, jederzeit starten, 20+ Studienorte) | prose; "Duales myStudium dauert 7 Semester und hat 210 ECTS" doesn't say what it is | Medium (practices 5, 6) | blueprint: card per model: what it is, who it suits, 3 bullets |
| F8 | FAQ answers the question | city list for dual study; clear yes/no | "In welcher Stadt?" answered with model names; BAföG question not answered yes/no | Medium | check: answer-first per FAQ; extractor must take the city list |

## Both weak / ours only
| # | Issue | Lead impact | Fix type |
|---|---|---|---|
| B1 | Repetition: ECTS appears 5× (hero, fact box, models, recognition, table); cost in text + table + fact box | Medium (practice 5) | blueprint: one place per fact; tables replace sentences, not repeat them |
| B2 | Fact box noise: "Duales Studium: Duales Studium", "344 € mtl." | Low-medium | code: no label = value rows; "im Monat" |
| B3 | Risk reducers not used: Probemonat, Comfort Start ("ab heute") | Medium (practice 7) | facts: extract Probemonat; blueprint: next to the CTA |
| B4 | Live page: no prices, no weekly hours, long brand prose | (live's weakness) | — |

## Sources
- HubSpot, landing page best practices: https://blog.hubspot.com/marketing/landing-page-best-practices
- VWO, lead generation landing pages: https://vwo.com/blog/lead-generation-landing-page/
- EAB, things missing from program websites: https://eab.com/resources/blog/adult-education-blog/6-things-missing-from-your-adult-and-graduate-program-websites
- FIU, 4 questions every prospective student asks (NN/g study summary): https://core.fiu.edu/blog/2024/4-questions-every-prospective-student-is-asking.html
- NN/g, University websites report: https://www.nngroup.com/reports/university/
- Enrollify, what students want from your website: https://www.enrollify.org/blog/what-students-really-want-from-your-website-and-what-you-might-be-getting-wrong
- Texas Tech, academic program toolkit: https://www.depts.ttu.edu/provost/protected/academic-program-toolkit/index.php
- NN/g, how little do users read: https://www.nngroup.com/articles/how-little-do-users-read/
- plainlanguage.gov, web guidelines: https://www.plainlanguage.gov/guidelines/web
- Unbounce, features vs benefits: https://unbounce.com/?p=18362
- Conversion Rate Experts, button microcopy: https://conversion-rate-experts.com/button-microcopy-win-report/
- Unbounce, conversion-centered design: https://unbounce.com/conversion-rate-optimization/conversion-design-principles-to-inspire-more-clicks/
- Most sources are practitioner guides, not controlled studies: treat thresholds as hypotheses to A/B test later.

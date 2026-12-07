# Independent fact check: 5 released programme pages vs. live iu.de (re-check)

Re-checked: 2026-12-07 evening, after tonight's rebuild of all 5 pages. Pages: `exports/pages/<slug>.html`
(copies of `data/pages/<slug>/default.html`).

Method, independent of the pipeline's own checks:
1. Every cited iu.de page was fetched fresh from the live site (27 pages, all HTTP 200, all allowed by
   robots.txt) plus bafög.de.
2. Every quote a page statement rests on was searched word for word in that live text.
3. Every statement was then read against its quote: does the sentence say what the quote says, for
   this programme and this study model?
4. Outside-world statements (Bundesagentur für Arbeit, KMK) were checked against their own live source
   (BERUFENET, Entgeltatlas, KMK Strukturvorgaben).

Legend: ✅ matches · ⚠️ different / wrong for this programme · ⚠️ᶜ true at the source but misleading in
this context · ❓ not found on the live source

## Summary

| Page | Statements checked | ✅ | ⚠️ | ⚠️ᶜ | ❓ |
|---|---|---|---|---|---|
| Soziale Arbeit | 72 | 72 | 0 | 0 | 0 |
| Betriebswirtschaftslehre | 51 | 51 | 0 | 0 | 0 |
| Gesundheitsmanagement | 62 | 62 | 0 | 0 | 0 |
| Wirtschaftspsychologie | 53 | 53 | 0 | 0 | 0 |
| Psychologie | 40 | 38 | 0 | 2 | 0 |
| **Total** | **278** | **276** | **0** | **2** | **0** |

"Statements" = every sentence, table row, fact-box value and H1 that cites a fact.
Quote check: 290 of 290 cited iu.de quotes are on the live pages word for word.

**No wrong statement remains.** The 9 errors from the first check (a dual study on Psychologie, the
campus model on Wirtschaftspsychologie) are gone, and a new hard check now stops them on any page.

## Fixed since the first check

| First check | Now |
|---|---|
| Psychologie: 7 sentences about "Im Dualen Studium …" (IU offers it only as Fernstudium) | ✅ none; every dual-study mention is gone |
| Wirtschaftspsychologie: "Im Dualen Studium lernst Du vor Ort am IU Campus …" (only Duales myStudium exists) | ✅ the page says "Als duales Studium gibt es Wirtschaftspsychologie im Modell Duales myStudium." |
| "Was lernst Du" had 3 thin sentences | ✅ 4–5 sentences per page, from the model and variant pages too (e.g. Psychologie: Statistik, Diagnostik, empirische Forschung, Sportpsychologie, Digital Mental Health, Pflichtpraktikum im 5. Semester) |

## ⚠️ᶜ True at the source, misleading in context

### Psychologie: clinical psychology as the first career example

iu.de warns on <https://www.iu.de/bachelor/psychologie/>: the degree does not lead to the licence
("Approbation") as a psychotherapist. The page does not carry this warning.

| Page sentence | Source (checked live) |
|---|---|
| "Typisch ist in der klinischen Psychologie, seelische Störungen wie Depressionen oder Essstörungen zu behandeln." | ✅ BERUFENET 93692: "In der klinischen Psychologie behandeln sie seelische Störungen wie Depressionen, Essstörungen …" |
| "Das Medianentgelt für Psychologen in „Berufen in der klinischen Psychologie – hoch komplexe Tätigkeiten" beträgt laut Bundesagentur für Arbeit (Stand 2025) 5.336 €." | ✅ Entgeltatlas 58770: 5.336 € |

Open decision for the user: add IU's "keine Approbation" note, or lead with a non-clinical example.

## Notes (not errors)

- **Soziale Arbeit:** "Ist das Studium anerkannt?" is answered with ECTS only. iu.de's main point, the
  title "Staatlich anerkannte:r Sozialarbeiter:in/Sozialpädagog:in" (with a 100-day placement), is not
  on the page. Nothing there is wrong; it is missing.
- **Gesundheitsmanagement:** "Dual gibt es auch das Virtuelle Duale Studium …" ✅ matches the GM dual
  page. IU's general dual-study FAQ says this model starts in October 2027; the page gives no date.
- **Regular prices only:** all pages show the regular prices (399 / 344 / 259 € per month) and say
  "regulär". The discounts shown on iu.de (e.g. 351 €, 379 €, codes SOZIAL26PLUS, WINTER26) are left
  out on purpose.

## Outside sources, checked against their own live source

| Claim | Live source | Result |
|---|---|---|
| Medians 4.997 € (SA), 5.336 € (Psy), 7.958 € (BWL), 5.651 € (GM), 5.314 € (WiPsy), Stand 2025 | Entgeltatlas 58775, 58770, 59183, 59293, 59555 | ✅ all five |
| Career fields "laut Bundesagentur für Arbeit" (all 5 pages) | BERUFENET 93948, 93692, 93996, 93956, 93879 (#perspektiven) | ✅ |
| "Psychosoziale Beratung und Therapie" as a further degree (SA) | BERUFENET 93948 | ✅ |
| "Laut Kultusministerkonferenz 25 bis 30 Stunden je ECTS-Punkt" (all 5) | KMK Ländergemeinsame Strukturvorgaben ("25 – max. 30 Stunden") | ✅ |
| BAföG funds a first degree (Psy) | bafög.de "Was wird gefördert" | ✅ |

## iu.de pages fetched live for this check

`/bachelor/<slug>/`, `…/duales-studium/` (where it exists), `…/duales-studium/dms/` (SA),
`…/duales-studium/accounting-controlling/` (BWL), `…/fernstudium/`, `…/fernstudium/180-ects-de/`
(where it exists); general: `/duales-studium/faq/`, `/duales-studium/zulassung/`,
`/fernstudium/einschreibung-und-zulassung/`, `/fernstudium/faq/`, `/finanzielles/kosten/`,
`/hochschule/faq/`, `/hochschule/qualitaet/akkreditierung/`, `/zulassung/studieren-ohne-abitur/`.

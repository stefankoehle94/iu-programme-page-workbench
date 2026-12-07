# Check catalogue

Status: **Part 2 approved by the user (2026-12-03, "Yes, 13 checks") and built in Phase B**: the
Workbench rows, their UI line, threshold, examples and owner live in `config/build.yaml`
`checks`. Part 1 lists the code checks behind them; they all still run, and every gate still
blocks on its own. Count correction: Part 1 has 19 code checks (not 18), so merges 1–4 give
**16 rows, 14 visible** (2 shown only when they fail), not 13. Thresholds come from config; if this page and the config disagree, the config wins and
this page gets fixed.

- **Gate:** a fail blocks the release (the page goes to the user as an open check).
- **Score:** lowers the quality score or opens a card; doesn't block on its own.
- **Agents fix:** yes = the writer/reviser rounds fix it; code = built by code, the reviser
  can't; facts = needs a fact from a source; no = the user decides.
- A check whose input is missing is **not run**, never a pass (reset checklist 13).

## Part 1 — Checks today

### Facts & trust
| Check | UI line | Measures | Threshold | Pass example | Fail example | Kind | Agents fix |
|---|---|---|---|---|---|---|---|
| claims_cited | Every fact sentence names its fact. | fact sentences without a fact id; the judge's framing verdicts | 0 uncited fact sentences, 0 framing sentences with a claim | „Das Studium dauert 36 Monate." → cites f_duration | „Das Studium ist sehr beliebt." (framing with a claim) | gate | yes |
| facts_allowed | The page uses only verified facts. | status of each cited fact (approved / auto_accepted) and its source host tier | 0 cited facts outside the allowed statuses or from a blocked host | cites an auto_accepted fact from www.iu.de | cites a needs_review fact | gate | yes (drops the sentence) |
| models_offered | The page names only study models the programme offers. | study models named or cited in sentences, title, meta, H1 and every hook; offered = the programme's own study_models facts (an IU-wide page never adds one) | 0 sentences naming a model family or model the programme doesn't offer; 0 cited IU-wide facts about such a model (same family: only family_wide_fields) | Fernstudium-only page: „Im Fernstudium dauert es 36 Monate.“ | Fernstudium-only page: „Im Dualen Studium startest Du am 1. Oktober.“ (fact check 2026-12-07) | gate | yes (rebuild) |
| numbers_in_facts | Every number on the page comes from a fact. | each number in a sentence vs. the numbers in its cited facts | 0 numbers not in a cited fact | „329 € im Monat" with a fact quoting 329 € | „299 € im Monat" while the fact says 329 € | gate | yes |
| no_unsupported | The judge found nothing the facts don't say. | judge verdict per fact sentence (supported / partly / unsupported) | 0 partly or unsupported | quote and sentence say the same | sentence adds „unter bestimmten Voraussetzungen" | gate | yes |
| no_proof_on_page | Sources stay in the report, not on the page. | „Quelle:", footnote markers, hover titles, a sources section in the HTML | 0 | page without source text | „Quelle: iu.de" under a sentence | gate | no: a pipeline bug (template) |
| external_framing | Outside-world facts are said as such. | sentences citing external facts (careers, BAföG) use the framing words | every such sentence framed | „Typische Berufsfelder sind …" | „Du wirst als … arbeiten." | gate | yes |
| price_label | A price is labelled as the regular price. | price sentences/table rows: label "Regulärer Preis", evidence price_kind regular | every shown price labelled and backed | „Regulär kostet … 329 € im Monat." | „Nur 249 €!" (promo without label) | gate | yes / facts |
| top_facts | The 5 top facts are on the page. | config settings top_facts: admission_abitur, price, duration, state_recognition, degree | every top fact used, or an accepted gap | price fact in the cost section | no usable price fact | gate | facts (upload the IU page / accept gap) |

### Tone & voice
| Check | UI line | Measures | Threshold | Pass | Fail | Kind | Agents fix |
|---|---|---|---|---|---|---|---|
| tone_voice | The page sounds like IU's style guide. | code rules: formal address mid-sentence, pressure/banned phrases, forbidden glossary terms; judge rubric findings with evidence on the page; only formal address to the reader, pressure and an unsupported claim block, style points are notes (the user 2026-12-07); a programme name and IU's own term in a cited fact never count | 0 blocking findings | „Du kannst jederzeit starten." | „Sie können …" (to the reader), „nur heute", „Credit Points" | gate | yes |

### Readability
| Check | UI line | Measures | Threshold | Pass | Fail | Kind | Agents fix |
|---|---|---|---|---|---|---|---|
| readability | Our sentences are easy to read. | Flesch-Amstad on our own sentences (not copied IU values) | ≥ 50 (config text_rules readability.target_min) | short main clauses, everyday words | long noun chains, 25-word sentences | score; below target after all rounds → released with card "Accept this readability" | yes |

### SEO & keywords
| Check | UI line | Measures | Threshold | Pass | Fail | Kind | Agents fix |
|---|---|---|---|---|---|---|---|
| keyword_fit | The planned keywords are where they belong. | share of must_appear keywords at their target (title, H1, section, FAQ), word forms/umlauts/line breaks allowed | score 0–100 (feeds keyword_minimum) | „soziale arbeit kosten" in the cost section | keyword nowhere near its section | score; required (not run without a keyword map blocks) | yes |
| keyword_minimum | Enough keywords made it onto the page. | keyword_fit % vs. the minimum; keywords without a backing fact are skipped, never written around | ≥ 75 % (config keywords.min_fit) | 6 of 7 placed | 3 of 7 placed | gate; acceptable by the user ("Accept the missing keywords as skipped") | yes; skipped keywords: facts |
| keyword_placement | Title and H1 carry the main keyword. | primary in the `<title>`; H1 holds the primary (or variant 1) as an exact phrase, never both | both met | H1 „Soziale Arbeit studieren" | H1 „Soziale Arbeit (B.A.) studieren" | gate | yes (title) / code (H1) |
| no_keyword_stuffing | No keyword is repeated too often. | the same keyword phrase per section, FAQ questions excluded | ≤ 3 per section (config keywords.stuffing_max) | 1–2 times | 5 times in one section | gate | yes |
| seo | Basic SEO items are there. | title, German meta description, exactly one H1, html lang=de, no noindex: 20 points each | score 0–100, no target | all 5 items | meta description missing | score | yes |

### Structure & next step
| Check | UI line | Measures | Threshold | Pass | Fail | Kind | Agents fix |
|---|---|---|---|---|---|---|---|
| one_primary_cta | One clear next step. | links/buttons marked `data-cta="primary"` | exactly 1 | one „Studienbroschüre anfordern" | two primary buttons | gate | code |
| headings | Each deciding section asks the visitor's question. | question headings end with "?", start with a question word, name the programme or the section's keywords | every question heading | „Welche Kosten hat das Studium Soziale Arbeit?" | „Deine Zukunft. Startet sozial durch." | gate | code (heading templates) |
| page_design | The page follows IU's page rules. | logo only with the case-study banner, header button = the primary CTA's target, no second primary mark | 0 problems | banner + logo + outline button | logo without banner | gate | code |

### Performance
| Check | UI line | Measures | Threshold | Pass | Fail | Kind | Agents fix |
|---|---|---|---|---|---|---|---|
| lighthouse | **Not implemented (switched off 2026-12-07, config/lighthouse.yaml `enabled`).** Fast, accessible, findable (lab estimate). | Lighthouse mobile + desktop: performance, accessibility, best practices, SEO, LCP, CLS, TBT | perf ≥ 0.9, a11y ≥ 0.95, best practices ≥ 0.9, SEO ≥ 0.95, LCP ≤ 2.5 s, CLS ≤ 0.1, TBT ≤ 200 ms (config lighthouse.yaml) | all met | image without alt text | score (never a gate); fixable audits get 1 reviser round | partly (alt text, meta, link text) |

Also in the report, not shown as checks: the quality score parts (support, coverage,
readability, glossary) and the rationale check (every number in the "Why this page" text is
traceable).

## Part 2 — Drops and merges (approved 2026-12-03, built)

| # | Proposal | Why | Effect |
|---|---|---|---|
| 1 | **Merge claims_cited + no_unsupported → "Every claim is backed"** | both answer one question: does each sentence say only what its facts say; users can't tell them apart | 8 → 7 Facts & trust checks; same gates inside |
| 2 | **Merge keyword_fit + keyword_minimum → "Keywords on the page"** | keyword_fit only feeds keyword_minimum; two rows for one number confuse | one row: "6 of 7 placed (min 75 %)", per-keyword reasons below |
| 3 | **Drop no_proof_on_page and page_design from the UI; keep them as build-time tests** | both test the page template, not the content; neither the agents nor the user can fix them (a fail is a pipeline bug) | they still run and block, but show as "pipeline error" only when they fail |
| 4 | **Fold seo into keyword_placement as "Title, meta and H1"** | the seo score's 5 items overlap title/H1 placement; one row with a pass/fail is clearer than a score with no target | removes a score without a target (no vacuous pass) |
| 5 | **Rename for the UI** (keep code names) | plain names per group | e.g. external_framing → "Outside facts said as such", price_label → "Prices labelled as regular" |

After 1–4 the page shows **14 checks in 6 groups** (16 rows, 2 hidden unless they fail) instead of 19. Every gate stays enforceable. Merge 4: the SEO basics count as passed only with all 5 items; they still don't block a release on their own.

# Verification rubric

Status: **Approved by Stefan 2026-12-02** (all *(proposal)* lines accepted as written).
Used by the judge agent (`prompts/judge.md`, Opus) and by the coded gates in `pipeline/build/`.

## 1. Which sentences need a fact
A sentence is a **fact sentence** if it says anything a visitor could check or rely on about the programme or IU:
- numbers, prices, dates, durations, ECTS, counts
- admission, NC, studying without Abitur
- recognition, accreditation, degree, professional titles
- time models, exam formats, study start, trial month, funding
- careers, specialisations, next degrees
- any comparison or quality statement ("beliebt", "praxisnah", "anerkannt")

A sentence is **framing** only if it adds no information: a question heading, a transition ("Hier siehst Du die Kosten."), or an invitation to the next step.

## 2. Coded gates (code decides, no judgement)
1. Every fact sentence cites ≥ 1 fact id.
2. Every cited fact id exists in `data/facts/<slug>.json` with status `approved` or `auto_accepted`.
3. No cited fact comes from a blocked source (`config/sources.yaml`).
4. Every number or date in a sentence appears in the quote of a fact it cites.
5. The existing text checks pass on the built HTML: Du, one primary CTA, no pressure, glossary.

## 3. Judge verdict per fact sentence (Opus)
The judge sees each fact sentence with the cited facts' quote and source URL, and nothing else. **The quote is the only evidence**: the fact's value is the extractor's summary and can say more than the quote, so writer, reviser and judge never see it (Stefan, 2026-12-02, after the first real run).

| Verdict | Meaning | Effect |
|---|---|---|
| supported | Everything the sentence says is in the cited value or quote. | ok |
| partly | The core matches, but the sentence adds a detail, condition or tone the quote doesn't carry. | Reviser must fix; lowers the score. *(proposal: does not block on its own)* |
| unsupported | The cited fact doesn't back it, or contradicts it. | **Blocks the pass** (Stefan, 2026-12-02) |

The judge also flags a **framing sentence that carries a claim**. That counts as gate 1 failing (fact sentence without a fact id).
Every verdict comes with a one-line reason, which the reviser sees.

## 4. Decision coverage (judge + code)
- Code: which of the 5 sections are on the page and which fields became gaps.
- Judge: for each section on the page, does it answer its question for a visitor? yes / partly / no.

## 5. Score *(proposal: draft weights)*
- Quality (0–100): claim support 40 % (share of `supported`, `partly` counts half) · decision coverage 30 % · readability 20 % · glossary 10 %.
- SEO (0–100): the existing `check_seo` score.
- Total = 0.7 × quality + 0.3 × SEO (`config/settings.yaml`).
- **Pass** = all coded gates pass AND no `unsupported` AND total ≥ `target_score` (80).
- Gaps lower decision coverage. They never block a pass on their own. *(proposal)*

## 6. Loop stop
- Pass → stop, page status `in_review` (every final page goes to Stefan, Handover §3.5).
- After `max_rounds` (3) without a pass → status `needs_human`. The kept round is the one with the fewest failed gates, then the highest score.
- The reviser may reword sentences and drop them. It may only cite fact ids the writer was given. It never adds facts.

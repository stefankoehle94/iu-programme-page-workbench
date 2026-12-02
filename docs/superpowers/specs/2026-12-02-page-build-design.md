# Page build (Phase 4) — design

Approved plan: Stefan 2026-12-02 ("as recommended"). Product rules: `docs/page_blueprint.md`, `docs/verification_rubric.md` (both approved 2026-12-02).

## Intent
Facts → one programme page that passes every coded gate and the judge, with every claim traceable to a source quote. One command, programme-agnostic, nothing invented.

## Decisions (Stefan)
Allowed statuses `approved`, `auto_accepted` · gaps only in report/workbench, not on the page · any `unsupported` blocks a pass · plain CSS in one file (swap for design system later) · no answer cache · "partly" lowers score, doesn't block.

## Builder calls (Claude)
- H1 = "{programme name} studieren" (name from `config/programmes.yaml`); the degree is stated only in a hero sentence that cites a degree fact. Reason: the H1 isn't a claim, so it can't carry an uncited fact.
- Section headings and the CTA are fixed text from `config/build.yaml`, not written by the model.
- Per-study-model tables are built by code straight from fact values, so they are traceable by construction.

## Files
```
config/build.yaml            sections (key, heading, question, fields), cta, score weights, allowed statuses
pipeline/build/inputs.py     usable_facts, load_build_config, page_gaps, writer_input
pipeline/build/gates.py      check_claims_cited, check_facts_allowed, check_numbers, run_gates
pipeline/build/render.py     render(page, facts_by_id, source_urls) -> html
pipeline/build/agents.py     schemas + write / judge / revise (runner injected)
pipeline/build/loop.py       score, build_page (writer → render → gates → judge → reviser)
templates/programme.html.j2, templates/page.css
prompts/writer.md, judge.md, reviser.md
pipeline/run.py              + `build --programme X`
```

## Data shapes
Writer/reviser output (JSON):
```json
{"title": "...", "meta_description": "...",
 "sections": [{"key": "hero|admission|cost|time_model|recognition|career|next_step",
               "sentences": [{"text": "...", "type": "fact|framing", "fact_ids": ["f_..."]}]}]}
```
Code adds sentence ids `s1…sN` (page order) → `page.json`:
```json
{"programme": "slug", "title": "...", "meta_description": "...", "h1": "...",
 "sections": [{"key": "...", "heading": "...", "sentences": [{"id": "s1", "text": "...", "type": "fact", "fact_ids": [...]}],
               "table": [{"model": "Fernstudium", "field": "price", "label": "...", "value": "...", "fact_id": "f_..."}]}],
 "cta": {"label": "Studienbroschüre anfordern", "href": "#"}}
```
Judge output: `{"sentences": [{"id": "s3", "verdict": "supported|partly|unsupported|framing_ok|framing_has_claim", "reason": "..."}], "coverage": [{"section": "admission", "answer": "yes|partly|no", "reason": "..."}]}`

## Gates (each a `CheckResult`, kind "gate")
- `claims_cited`: every fact sentence has ≥ 1 fact id; judge `framing_has_claim` also fails it.
- `facts_allowed`: every cited id (sentences and table rows) exists, has an allowed status, and its source host is not blocked (`tier_for`).
- `numbers_in_facts`: every number in a sentence appears among the numbers of the values of the facts it cites.
- `no_unsupported`: no judge verdict `unsupported`.
- Existing: `du`, `one_primary_cta`, `no_pressure`, `glossary` on the rendered HTML.

## Score
Quality = 40 % support (supported 1, partly 0.5, over fact sentences) + 30 % coverage (yes 1, partly 0.5, no/missing 0, over the 5 question sections) + 20 % readability (Flesch-Amstad score) + 10 % glossary (100/0). Total = 0.7 quality + 0.3 SEO. Pass = all gates + total ≥ `target_score`.

## Loop
Round 1 writer, later rounds reviser (gets page + failure report; may only cite ids given to the writer). Stop on pass → status `in_review`; after `max_rounds` → `needs_human`, keep the round with fewest failed gates, then highest score. No usable facts at all → no model call, status `needs_human`, reason in report.

## Output
`data/pages/<slug>/default.html`, `page.json`, `report.json` (status, rounds with gates/scores/verdicts, gaps, input hashes of facts file/prompts/config/template, model names).

## Phase 4b step 1: references on the page (Stefan approved 2026-12-02: short quote + link + date)
- `render(page, facts_by_id, source_urls, source_info=None)`; `source_info`: source_id → meta.json dict (`url`, `fetched_at`).
- Footnotes: every fact cited on the page (H1, sentences in order, then table rows) gets a number N by first appearance. A fact sentence ends with `<sup class="ref">` holding `<a href="#q-N">N</a>` per cited fact; a table cell likewise.
- After the next-step section: `<section class="sources" data-section="sources"><h2>Quellen</h2><ol>`, one `<li id="q-N" data-fact-id="…">„short quote“ — <a href="URL">host/path</a>, abgerufen am DD.MM.YYYY</li>` per cited fact. Plain links, no CTA.
- `short_quote(text, max_words)` = the first `max_words` words of the quote word for word, plus " …" if cut. `config/build.yaml`: `sources: {heading: Quellen, quote_max_words: 25}`.
- New gate `sources_listed`: each cited fact has exactly one list entry; every footnote link points to an entry; each entry's quote (without " …") is word for word in its fact's quote; no entry for an uncited fact.
- Text gates (du, no_pressure, glossary) and readability run on the HTML **without** the Quellen section: quotes are IU's words, not ours (they may hold "100% flexibel" or a formal "Sie").

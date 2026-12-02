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
Round 1 writer, later rounds reviser (gets page + failure report; may only cite ids given to the writer). Stop on pass → `auto_released` (or `exception` if a top fact is a gap); after `max_rounds` → `exception`, keep the round with fewest failed gates, then highest score. No usable facts at all → no model call, status `exception`, reason in report.

## Output
`data/pages/<slug>/default.html`, `page.json`, `report.json` (status, rounds with gates/scores/verdicts, gaps, input hashes of facts file/prompts/config/template, model names).

## Phase 4b step 1: references on the page (Stefan approved 2026-12-02: short quote + link + date)
- `render(page, facts_by_id, source_urls, source_info=None)`; `source_info`: source_id → meta.json dict (`url`, `fetched_at`).
- Footnotes: every fact cited on the page (H1, sentences in order, then table rows) gets a number N by first appearance. A fact sentence ends with `<sup class="ref">` holding `<a href="#q-N">N</a>` per cited fact; a table cell likewise.
- After the next-step section: `<section class="sources" data-section="sources"><h2>Quellen</h2><ol>`, one `<li id="q-N" data-fact-id="…">„short quote“ — <a href="URL">host/path</a>, abgerufen am DD.MM.YYYY</li>` per cited fact. Plain links, no CTA.
- `short_quote(text, max_words)` = the first `max_words` words of the quote word for word, plus " …" if cut. `config/build.yaml`: `sources: {heading: Quellen, quote_max_words: 25}`.
- New gate `sources_listed`: each cited fact has exactly one list entry; every footnote link points to an entry; each entry's quote (without " …") is word for word in its fact's quote; no entry for an uncited fact.
- Text gates (du, no_pressure, glossary) and readability run on the HTML **without** the Quellen section: quotes are IU's words, not ours (they may hold "100% flexibel" or a formal "Sie").

## Phase 4b step 2: IU design language + "kurz und knapp" fact box (Stefan approved 2026-12-02)
- Look from `docs/design_system.md` Part 1, in `templates/page.css` only:
  - text gray-1000 `#1d1d1f`; sections alternate white / gray-50 `#f3f3f5`;
  - fact box on scheme-light `#d2fafb`; strokes gray-200 `#d9d9dd`;
  - primary button: accent `#00f9ff`, dark text, 2px `#1d1d1f` border, pill, uppercase, bold, hover accent light, visible focus ring;
  - font stack "Source Sans Pro", "Source Sans 3", system-ui (no web font is loaded: no licence question); weights 400/700 only (iu.de loads no 600);
  - type scale 1.5 / 1.875 / 2.25 rem headings at 0/48/64 rem breakpoints; container max 80rem, padding 1/1.5/2 rem; sections 3rem → 4rem vertical padding; text measure 48rem.
- Not copied: logo, images, trust seals, sticky multi-CTA header, floating contact button, "Beliebt" badges, promo banners.
- **Fact box** ("Kurz und knapp", right after the hero): code-built, never written by a model. Fields from `config/build.yaml` `fact_box.fields` (default degree, study_models, duration, price, ects). One row per field; model-scoped fields list each study model. Only usable facts. A field with no usable fact is left out (it is a gap, reported as before). Each value carries its footnote, like table cells.
- `page["fact_box"]` = list of `{field, label, model, value, fact_id}`. `cited_in_order`: H1, **fact box**, sentences, table rows. Gates `facts_allowed` and `sources_listed` cover fact-box ids.

### Step 2 review fixes (2026-12-02)
- Values code copies onto the page (fact box, tables) are the extractor's *value*, which can say more than the quote. The judge now checks each one against its quote (`box:<id>`, `table:<id>`). A value not judged `supported`, or skipped, is dropped from the whole page and logged in `rounds[].dropped_values`.
- Fact box tie-break: the first usable fact by id per (field, study model). Two usable facts for the same slot are a Phase 2 matter (conflict detection).
- Report warning when the hero has no sentences.
- Known limit: the Quellen short quote (first 25 words) may end before the part that proves a value.

## Proof off the page (Stefan 2026-12-02, reverses the Quellen list)
- No Quellen section, no footnote markers, no hover titles on the page. Claims keep invisible `data-fact-ids`.
- Gate `no_proof_on_page` (replaces `sources_listed`). The trail sentence/box/table → facts → quote → source URL → fetched_at → judge verdict is in `report.json` → `trace`.

## No check passes without its input (Stefan 2026-12-02, via Control)
- Convention (until `CheckResult` gets a field): not run = `passed=False`, first issue `"not run: <what is missing>"`. `pipeline.build.gates.status(r)` → "pass" | "fail" | "not_run".
- Not run when:
  - `claims_cited`: the page has no sentences;
  - `facts_allowed`: the page cites no fact;
  - `numbers_in_facts`: the page has no sentences;
  - `no_unsupported`: no judge answer, or the judge returned no fact verdict;
  - `glossary`: the glossary has no forbidden terms;
  - `top_facts`: the key is missing from `config/settings.yaml`, or the list is empty;
  - `keyword_fit`: no `data/keywords/<slug>.json`, or no keyword with `must_appear` in it.
- Score: a part that did not run adds 0 and is listed in `score["not_run"]`. It is never counted as full marks.
- `keyword_fit` (score item, decision 4): the share of `must_appear` keywords found, case-insensitive, at their target (head = title/H1/meta; a section key = that section's text). SEO = (check_seo score + 20 × keyword_fit) / 1.2.
- `config/build.yaml` → `required_checks`: every gate above plus `top_facts`, `keyword_fit` and `glossary`. Any required check that is `not_run` makes the page an `exception`, reason "not run: …".
- Every gate in `report.json` → `rounds[].gates` gets `status`, `checked` (what and how many) and `input`.

## Phase 4b step 4: keywords in the text + FAQ (Stefan: "build into the text", "Yes, add FAQ")
Input: `data/keywords/<slug>.json`, shape agreed with Control:
`{programme, decided_at, keywords: [{keyword, topic, search_intent, target, section, priority, source, must_appear, volume, volume_source, decision_id}]}`.
- `target` ∈ title | h1 | meta | heading | section | faq | cta. `section` is a `build.yaml` section key, or "head".
- **Where a keyword counts as present** (`check_keyword_fit`):
  - title / h1 / meta / section "head" → the title, H1 or meta description;
  - heading / section / cta → that section's visible text, heading included;
  - faq → the FAQ section's questions.
- **Matching:** case-insensitive. Every word of the keyword (letters only) appears in the target text, in any order. This allows natural wording ("Du kannst Soziale Arbeit auch ohne Abitur studieren").
- **Skip rule:** a must_appear keyword whose target section has no usable fact is skipped. It is listed in `report["keywords_skipped"]` with "no fact", and it doesn't count in keyword_fit.
- **keyword_fit status:**
  - "fail" when a must_appear, non-skipped keyword is missing at its target. The issues name each one.
  - The score stays the share found.
  - The reviser gets the missing keywords as failures, so another round tries to fit them in.
  - Release stays decided by the gates and the score: a minimum for keyword_fit is a decision for Control and Stefan, so it isn't coded.
- **Writer input:**
  - `keywords.head`: the primary keyword and the keywords with target title/h1/meta, for title and meta;
  - per section, `keywords` (must_appear first);
  - `faq_questions`: keywords with target faq, only where that topic's section has usable facts.
  The prompt says: natural German, no lists of keywords, no repeats.
- **FAQ section** `faq` (heading "Häufige Fragen") sits before `next_step` and is not a deciding question.
  - Writer output adds an optional `faq: [{question, sentences:[…]}]`.
  - Code keeps only questions that match a `faq` keyword (case-insensitive, exact) and have at least one fact sentence.
  - Others are dropped and listed in `report["faq_dropped"]`.
  - FAQ answer sentences are normal page sentences (ids s…, judged, all gates). A framing sentence in an FAQ answer counts as a claim without a fact.
  - Rendered as `<section data-section="faq">` with `<h3>` per question and the answer `<p>`.
  - No FAQPage JSON-LD: the page has no `<script>` (a design test). Google stopped showing FAQ rich results on 2026-05-07 (`docs/seo_rules.md`).
- **New gate `no_keyword_stuffing`:** fails when the same keyword phrase occurs more than 3 times in one section (DRAFT threshold from `docs/seo_rules.md`). It is not run without a keyword map, and it is required.

## "Why this page" rationale (Stefan: "Yes, build it"; Workbench shape from app/rationale.py)
`pipeline/build/rationale.py`:
- `build_rationale(slug, report, page, fact_doc, keyword_map, decisions, build_cfg, settings) -> dict`
- `write_rationale(out_dir, rationale)` writes `rationale.json` and `rationale.md`.

`command.build()` calls it last, also when the page is an exception. Template text only, no model. Every row is built from logged data: `report.json` (incl. `trace`), `page.json`, `data/facts/<slug>.json`, `data/keywords/<slug>.json`, `data/decisions/<slug>.jsonl`, config.

Shape (extra keys allowed; the Workbench shows nested values as text):
- `tldr`: at most 5 lines:
  - main keyword with volume (or "no volume data") and the reason from its decision;
  - the first deciding question on the page;
  - facts used / usable / gaps;
  - score total (quality, SEO, target) and status;
  - open exception reason, or "none".
- `keywords`: one row per map keyword: `{keyword, where, volume, reason, intent, priority, on_page}`.
  - `reason` = the decision log entry for its `decision_id`.
  - `on_page` = found / missing / skipped (no fact), from keyword_fit and `keywords_skipped`.
  - Keyword decisions with action `drop` are added as rows with `where: "dropped"`.
- `sections`: page order: `{section, heading, why, question, fact_ids}`.
  - `why` is template text: the hero opens the page; the fact box is built by code; a question section is "deciding question #i in config order"; the FAQ comes from keyword-map questions; next_step holds the one CTA.
- `facts`: `{field, value, source, status, used}`.
  - Used facts come from `trace`.
  - Usable but unused facts say "usable, not used by the writer".
  - Not usable facts carry their status and the reason from the decision log for that fact id.
  - Gaps are rows with `value: "gap"`.
- `decisions`: `{subject, action, reason, step}` for every logged decision that is not a routine pick/accept/merge, plus one count line per routine kind, plus the build's own release decision.
- `checks`: `{name, status, why}` for every check of the released/kept round, `why` = issues or `checked`. Plus one row per score part: `score:<part>` with "value × weight = points, lost N". `score:total` is "0.7 × quality + 0.3 × SEO".
- `derived`: every number the builder computed itself (e.g. points lost), with how it was computed.
- A missing input makes that part a single row `"not run: <what is missing>"`. Examples: no keyword file → keywords and the keyword tl;dr line; no decision log → reasons say "not run: no decision log"; no page → sections.
- **Guards** in the same module:
  - `check_rationale(rationale, inputs_text)` → CheckResult `rationale`.
  - It fails when a number in the rationale appears neither in the inputs nor in `derived`.
  - It fails when a picked keyword has an empty reason.
  - It fails when tldr has more than 5 lines.
  - The check result goes into `rationale.json` → `checks` and into `report.json`.
- **Decisions after code review (page builder, 2026-12-02):**
  - `derived` rows are `{value, what}`. Only `value` counts for the number guard; the `what` text never whitelists a number.
  - Known limit of the number guard: a number passes when it occurs anywhere in the inputs. So a wrong count that equals some other input number is not caught by the guard. The exact counts are pinned by unit tests instead. Reason: per-row source tracing would double the module for an explanation file.
  - A failing `rationale` check flags the explanation (in `report.json` → `rationale_check` and in the Workbench checks). It does not block the page or change the exit code. Reason: the rationale explains the page, it is not part of the page.
  - A keyword without `decision_id` gets "not run: the keyword has no decision_id", never another decision's reason.

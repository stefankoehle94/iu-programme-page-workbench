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

## Keyword variants + keyword minimum (Control brief 2026-12-02; Stefan: "when the keyword score is low improve the content based on the guidlines")
Rule: `docs/seo_rules.md` row "Primary keyword in `<title>`. The H1 holds the primary or … its first close variant … never both".

- **keyword_fit checks each target exactly** (page builder's decision: today "title", "h1" and "meta" all count as one "head" text, so a title keyword found only in the meta passes):
  - `title` → `<title>`; `h1` → the H1; `meta` → meta description; `head` (old maps) → title + H1 + meta.
  - `heading` → the section's own headings (h2, h3) of `section`; `section` → the whole section text; `faq` → the FAQ questions; `cta` → the primary CTA label and the next_step section.
  - Present = every word of the keyword at that target, any order, case-insensitive (unchanged).
  - **H1 slot:** variant 1 = the first `primary_variant` with target `h1`. It counts as found when the H1 holds the variant OR the primary. Reason: the H1 is built by code from config (`h1` template) and holds the primary today; the rule allows either.
  - Score = found / non-skipped must_appear keywords (unchanged).
- **New gate `keyword_placement`** (required):
  - fails when the primary is not in `<title>`;
  - fails when the H1 holds neither the primary nor variant 1;
  - fails when the H1 holds both (both word sets complete);
  - not_run without a keyword map or without a `primary` entry.
- **New gate `keyword_minimum`** (required): fails when keyword_fit < `keywords.min_fit` (config/build.yaml, 75, DRAFT). not_run when keyword_fit is not_run.
  - A failing round goes back to the reviser like any failed gate.
  - After max_rounds the exception reason starts with "keywords below minimum (<fit> % < 75 %)" when keyword_minimum is among the kept round's failed gates.
  - Between 75 % and 100 %: unchanged (another round, then the best round may release).
- **Reviser input** `failures.keywords`: `{fit, min_fit, missing: [{keyword, target, section}], rules: [...]}`.
  - `rules` are the guideline rows quoted word for word from `docs/seo_rules.md`, picked by `pipeline/build/guidelines.py` from a mapping in config/build.yaml (`guidelines: {check: [{doc, contains}]}`).
  - A mapped row that can't be found → the instruction says "not run: rule '<contains>' not found in <doc>", never an empty or invented rule.
  - prompts/reviser.md v5: work each missing keyword into its target; title keywords go into `title`; never add a claim for a keyword.
- Hero variant 2 (topic basics, no heading): the writer places it in the hero text (target `section`/`heading` hero both read the hero text, since the hero has no h2).

## Outside-world facts in the text (Control 2026-12-02, after the fact-checking rework 3f8ea65)
Rule: a fact with `authority: external` from an independent source (e.g. BERUFENET career fields) is a fact about the outside world. The page says it as such ("Typische Arbeitsfelder von Sozialarbeiter*innen sind …"), never as a claim about IU graduates or IU outcomes.
- The writer input (`_brief`) carries `authority` per fact. writer.md v5 and judge.md v5 state the rule. The judge marks an outcome framing `partly`, with the reason "outside-world fact stated as an IU outcome".
- **New gate `external_framing`** (config/build.yaml `external_framing: {fields, require_any, forbid}`):
  - Looks at every fact sentence, FAQ answers included, that cites a fact with `authority: external` whose field is in `fields` (career_fields, public_funding: BERUFENET and bafög.de facts are general statements about the job and about BAföG, never a promise to IU students; IU · 2 via Control 2026-12-02).
  - Fails when such a sentence contains none of `require_any` (today: "typisch"), or contains a `forbid` phrase (IU, Absolvent, nach dem Studium, nach Deinem Studium, Du wirst, danach). Case-insensitive; a phrase matches from a word start and may run on ("Absolvent" hits "Absolventen"; "IU" doesn't hit "Studium"). `require_any` may be a list or a per-field map (career_fields: typisch; public_funding: typisch or BAföG).
  - not_run when no sentence cites such a fact. It is not in required_checks, so a page without career sentences is not blocked. A failing gate blocks the release like every failed gate.

## Study models for the template (Design system via Control, 2026-12-02)
`page.json` gets two fields, built by code from the fact box after unsupported values are dropped. So every value in them was already judged `supported`; no extra judge items, and the fact box contract (order, entries) is unchanged.
- `study_models`: `[{model, family, duration, price, ects, fact_ids}]`.
  - One entry per study model in the fact box (the entries with a model), sorted by model name.
  - `duration`, `price`, `ects` are the fact-box value strings, or null.
  - `fact_ids` maps each field to its fact id, e.g. `{"price": "f_…"}`.
  - `family` = the longest other model in the list whose name plus a space starts this one ("Fernstudium Vollzeit" → "Fernstudium"), else the model itself.
  - `price` is the regular price, because the fact value is the regular price. A fact's `note` (promo) is never copied.
- Model gaps (IU · 2 via Control 2026-12-02): the fact doc's `model_gaps` lists per study model the fields with no fact (price, practice, semester_abroad). Each `study_models` entry gets `gaps: [fields]` from it (empty when the doc has no `model_gaps`), and that field stays null. A value is never borrowed from another model, not even from the model's family. Planted error: a tile showing another model's value fails (test on study_models()).
- `eyebrow` (Design system, Control 2026-12-02; replaces the earlier `hero_eyebrow`): `{text, fact_ids}`. The text is the values of the fact-box entries with field `study_models`, joined with " / " in fact-box order. The key is absent when there is no such entry.

## Keyword skipped when its backing fact is a gap (Control 2026-12-02, bug)
Bug: "soziale arbeit staatlich anerkannt" (must_appear, heading of recognition) was not skipped although state_recognition is a gap. Cause: keyword_plan skipped a keyword only when its whole section had no usable fact; recognition still has degree and ects. The map entry has `fact_ids: null`; the backing fact id is only in the pick decision's evidence. The map is also older than the fact rework (3f8ea65).
- `keyword_plan(keyword_map, usable, sections, all_facts=None, decisions=None)`:
  - The backing fact ids of an entry come from its `fact_ids`. When those are empty, they come from the evidence `fact_ids` of the decision named by `decision_id`, or else of the latest seo pick decision for that keyword.
  - A must_appear keyword with backing ids is skipped when none of those ids is usable AND no usable fact has a field of a backing fact (fields looked up in `all_facts`, any status). Reason: "no fact: its backing fact(s) <fields> have no usable fact".
  - Without backing ids, the old section rule applies (unchanged).
- command.build() passes the fact doc's facts and the decision log. Skipped keywords don't count in keyword_fit (unchanged). The rationale shows them as "skipped: …".

## Section headings with the programme name (Stefan: "Yes, option A", via Control 2026-12-02)
Headings may carry the programme keyword through config templates, filled by code like the H1. The question stays the same; nothing is invented. FAQ questions are not affected.
- config/build.yaml per question section: `heading` (the deciding question, unchanged) plus optional `heading_template` with `{programme}`. Examples:
  - "Kann ich {programme} studieren?"
  - "Welche Kosten hat das Studium {programme}?"
  - "Ist der Abschluss in {programme} anerkannt?"
- `heading_words` (config): the small words a template may add (welche, hat, in, …). `question_words` (config): the words a deciding question may start with (was, wie, welche, kann, ist, …).
- The code uses a template for a page only when its words fit, otherwise the plain `heading`. The choice is logged in report.json `headings`.
  - The words of the template, minus `{programme}`, must be in: the base heading ∪ `heading_words` ∪ the words of this page's map keywords that target this section (heading or section).
  - So "Kosten" in the cost template is only used when the page's map has a cost keyword with that word.
- **New gate `headings`** (required) on the rendered page. For each question section:
  - the heading ends with "?" and starts with a `question_words` word;
  - its words ⊆ base heading ∪ `heading_words` ∪ programme name words ∪ this section's map keyword words.
  - Planted errors: a template that drops the question (no "?" or no question word); a heading carrying a keyword word that isn't from the map.
  - not_run when the page has no question section.
- The judge's `question_sections` uses the page heading. no_keyword_stuffing already counts section text including its headings; a test pins that.

### Decisions after code review (page builder, 2026-12-02)
- Skip: backing ids unknown to the fact doc (a stale map) don't skip; the section rule decides. The field match ignores the study model on purpose: the skip only decides whether the writer is asked for the keyword; every sentence is still judged against its own quote.
- Heading templates ignore keywords that were skipped for having no fact.
- `headings`: not_run without a programme name; a question section without an h2 is an issue.
- `page_design`: not_run when the page has no header, CTA or image to check.
- `study_models.fields` lives in config/build.yaml; a model that only has gaps still gets a tile (all values null, its gaps listed).

## Regular price, labelled (Stefan: "Regular price, labelled", via Control 2026-12-02)
The page shows the regular monthly price per study model, e.g. "Regulärer Preis pro Monat: 399 €". Discounts stay off the page.
- Evidence comes from IU · 2's price gate on the fact: `evidence: {price_kind: "regular", markup: "<the struck-through amount snippet>"}`. Shape assumed until IU · 2 lands it; the code reads only `evidence.price_kind` and passes `evidence.markup` on.
- config/build.yaml (page builder's call, the label belongs to the page, not to the fact): `price_label: {fields: [price], regular: "Regulärer Preis pro Monat"}`.
- Code-built values (fact box, tables, study_models):
  - a price fact with `price_kind: "regular"` gets the regular label (`label` of its box entry and table row; study_models gets `price_label`);
  - a price fact without it is not shown (it can't be told apart from a promo amount) and is logged in report.json `price_unlabelled`.
- Judge: each copied price item carries its label and `evidence` (price_kind, markup). judge.md v6: a regular price whose evidence marks it regular is `supported` with that label; a price shown without the regular label, or labelled regular without the evidence, is `partly`.
- Writer: `_brief` of a price fact carries `price_kind`. writer.md v6: a price sentence names it as the regular price ("Regulär kostet … 399 € im Monat"); never a discount.
- **New gate `price_label`** (required):
  - every code-built price value on the page comes from a fact with `price_kind: "regular"` and is shown with the configured regular label;
  - every fact sentence that cites a price fact contains "regulär" (start-of-word match, like external_framing);
  - not_run when the page shows no price and cites none (price is a top fact, so that page is an exception anyway).
  - Planted errors: a price shown without the label; a promo amount (a fact without price_kind regular) shown as the price; a price sentence without "regulär".

## Readability on our own prose (page builder's decision, 2026-12-02; logged)
The readability score measures the text the writer and reviser can change: every sentence of the page (section sentences and FAQ answers). Copied fact values (fact box, tables, study_models), headings, labels and the CTA are IU source wording or code text the reviser can't rewrite.
- loop.score(): readability = check_readability on an html made only of our sentences (one `<p>` per section's sentences, in page order). The hardest paragraphs sent to the reviser come from the same prose html.
- report.json round `readability`: `{prose_score, page_score, prose_words, copied_words}`. `page_score` is the old whole-page value, kept for comparison and labelled "IU source wording, not rewritable" in the rationale.
- No prose (no sentences) → readability not_run (unchanged rule: never full marks by default).
- Planted error: a page whose fact box is long, hard IU wording but whose sentences are short must score readability on the sentences only (prose_score > page_score), and a page with hard sentences must still score low.

### Decisions after code review (price label, 2026-12-02)
- The writer and reviser never get a price fact without regular-price evidence; `price_label` also fails a sentence that cites one, even if it says "regulär", and a study_models price whose fact isn't regular.
- Known limit: the gate checks code-built values and sentences that cite a price fact. A price written in a sentence that cites another fact, or in title/meta, is caught by numbers_in_facts (a number must be in the cited quotes) and by the writer rule "no numbers in title/meta", not by price_label.
- `is_regular_price` lives once in pipeline/build/inputs.py.
- Eyebrow (Control 2026-12-02): only study_models facts whose `proposed_by` equals config `eyebrow.proposed_by` ("rule:model_page"), one per model page.

## Diagnose → targeted reviser loop + refinement rubric (Stefan: loops "need to run without specific promting"; Control brief 2026-12-02)
After every round, code (no model) says what lost points and why. The reviser gets that diagnosis with the matching guideline rows, quoted word for word. Nothing new is added to the facts.

**`pipeline/build/diagnose.py`**: `diagnose(round_entry, page, build_cfg, rules, settings) -> list[dict]`. Each item: `{kind: "gate" | "score" | "rubric", name, cause, where: [section keys or sentence ids], instruction, rules: [rows]}`.
- A failing gate gives one item: its issues are the cause; `where` is the sentence ids or sections named in the issues.
- A score part below full marks gives one item each:
  - support: sentences judged partly/unsupported → "cut the sentence to what its quote says, or delete it";
  - coverage: question sections judged partly/no → "make the first sentence answer the heading with a fact";
  - readability: prose score below `readability.target_min` → the 3 hardest prose paragraphs → "split sentences: under 12 words, one idea each";
  - keyword_fit below 100: the missing keywords with targets.
  - glossary is a gate already.
- `rules` come from config/build.yaml `guidelines` (pipeline/build/guidelines.py), keyed by the item `name`.
  - New mapping rows: readability → docs/style_guide.md "Short sentences, everyday words"; coverage and rubric answer_first → docs/seo_rules.md "Direct answer first"; headings → "Visitor-question headings".
  - A row that is not found → "not run: rule … not found in …" (never empty).

**Refinement rubric** (coded, from the guidelines). Each question section is scored on 4 checks (config `rubric:` holds the numbers):
- `answer_first`: the first sentence is a fact sentence (docs/seo_rules.md "Direct answer first");
- `short_sentences`: no sentence over `rubric.max_words` (12, writer rule 5);
- `scannable`: 2–5 sentences (writer rule 9; `rubric.min_sentences` / `max_sentences`);
- `concrete_fact`: at least one fact sentence.
The next_step section has one more check, `cta_clarity`: exactly one sentence, a framing one.
- Section score = share of checks passed. Page rubric = mean over the scored sections, 0–100.
- Sections below `rubric.min_section` (DRAFT 75) are "weak". Each weak section is one rubric diagnosis item.
- The rubric does NOT change the total score or its weights (a product decision; not asked). It goes in the round report as `refinement: {score, sections: {key: {score, failed: [...]}}}`.

**Loop**:
- The reviser input gets `failures.diagnosis` (the items above), every round.
- A round that passes every gate and the target score but has weak sections or missing keywords becomes a candidate: one more round is tried while rounds remain, and the best candidate is released (ranked by missing keywords, then weak sections, then total).
- The round report gets `diagnosis` and `refinement`.
- On an exception, `report["decision"]["diagnosis"]` holds the kept round's items (name + cause).

**Logged**: command.build() appends one decision per round with a diagnosis to data/decisions/<slug>.jsonl (step "write", action "diagnose", subject "round <n>", who pipeline, reason = the item names and causes in one line, evidence = the items). This happens before the rationale is built, so the rationale's decisions list shows them.

**Planted errors**:
- A writer page with long sentences, and a reviser that returns short sentences only when its input holds a readability diagnosis with the style-guide row. Must improve and release without outside input. Readability must rise from round 1 to round 2, and the reviser input must contain the instruction and the row word for word.
- A question section whose first sentence is framing → answer_first weak → a rubric item for that section.
- A missing guideline row → "not run: rule … not found …" in the item.
- An exception carries the diagnosis.

## Accepted gaps (Stefan: "Publish without it", via Control 2026-12-02)
A top-fact gap that the user accepted in the Workbench ("Accept as gap") no longer blocks release.
- Accepted = a decision in data/decisions/<slug>.jsonl with `who: "user"`, `action: "resolve"`, that overrules a `top_fact_gap` exception whose `evidence.field` (or subject `field:<name>`) is the gap's field. The log is per programme, and a decision with a `slug` for another programme doesn't count.
- A resolve by `who: "pipeline"`, a resolve of another exception kind or field, or no resolve: the gap still blocks.
- Void when the field has a usable fact again: then it's not a gap, so nothing is accepted.
- build_page(decisions=…): the `top_facts` check fails only for gaps that aren't accepted. report.json `accepted_gaps: [{field, who, when, reason, decision_id}]`; the release reason names them ("top-fact gap accepted by the user: state_recognition").
- Rationale: one decisions row per accepted gap (action "gap accepted", the user's reason); the gap's fact row says "gap accepted by the user".

### Decisions after code review (diagnose loop, 2026-12-02)
- Stop spending: a passing round that fixes neither a missing keyword nor a weak section compared with the best candidate so far ends the loop, and the best candidate is released.
- Checks on code-built parts (config `diagnose.code_owned`: headings, page_design, one_primary_cta) stay in the round's diagnosis and the log, but aren't sent to the reviser.
- Every exception (not run, top-fact gap, no pass) carries `decision.diagnosis` from its round.
- A diagnose decision identical to the last one logged for that round isn't logged again (no log growth on rebuilds).
- Accepted gaps: the decision's slug must equal the programme (no slug doesn't count).
- The refinement page score is null when no section is scored.

## Phase 5 comparison: old iu.de page vs new page (Handover §2; Stefan approved steps 1–4, 2026-12-02)
`pipeline/compare.py`, command `python -m pipeline.run compare` → `docs/phase5_comparison.md` and `data/compare/summary.json`. Template text only, no model, no fetch.
- Old page = the saved hub snapshot `data/sources/src_iu-de_bachelor_<slug>/snapshot.html` (located through its meta.json `url` = the programme's `hub_url`). New page = `data/pages/<slug>/default.html` + its report.json.
- **Same code for both pages** (§2: "scored the same way"). `score_page(html, rules, cfg, report=None) -> {proxy: {value, detail} | {value: None, not_measurable: why}}`:
  - `decision_coverage`: per deciding question (config `compare.questions`: key → terms), answered = a term appears in the visible text. `value` = answered count / 5. `detail` = the position of the first hit per question, as % of the visible text (how early).
  - `traceability`: % of claim spans (`[data-sentence-id]` with `data-fact-ids`) and the count of unsupported claims (from report.json). A page without claim markup (the old page) → not measurable ("no claim markup: claims can't be traced").
  - `one_next_step`: the number of distinct primary next steps: `[data-cta="primary"]` elements, else (a page without that marker) distinct link/button labels matching `compare.cta_terms`. Target 1.
  - `plain_german`: readability (check_readability on the visible text, so both pages are scored the same way, copied wording included), Du (check_du pass/fail), glossary (check_glossary pass/fail).
  - `consistency`: new page = open fact conflicts in data/facts/<slug>.json + fields shown with more than one value for the same study model. Old page → not measurable ("one page; fact checking across pages is a pipeline step").
  - `seo_health`: check_seo score, plus the H1 count, title, meta and noindex.
- **Status per programme**: the new report's status. An exception that is only a top-fact gap shows as "exception: <gap>" (Stefan: "Yes, mark as exception"). A missing new page shows "not built", never a score.
- Planted errors: a page with 2 primary CTAs scores worse on one_next_step; a page with an unsupported claim (report) scores worse on traceability; a page missing a deciding-question term scores lower coverage; an old page never gets a traceability number.
- **Builder calls after the first real run (2026-12-02, executor, logged reasons):**
  - Coverage and readability read the page without site chrome (`nav`, `header`, `footer`, `[role=navigation]`), on both pages. Reason: the old iu.de mega-menu is one 385-word line without a full stop, so readability scored 0, and menu words ("Karriere", "Fernstudium") counted as answers. Next steps, Du, glossary and SEO still read the whole page (what a visitor sees).
  - `consistency` ignores `option_list_fields` from config/fact_fields.yaml (several valid options side by side, e.g. specialisations). Reason: they are not contradictions by Stefan's own rule.
  - `cta_terms` has no bare "Beratung": iu.de menus link topics like "Angewandte Psychologie und Beratung". "Studienberatung", "Beratungstermin", "Beratung vereinbaren" stay.
  - Next steps (after code review): ONE rule for both pages = distinct link/button labels in the content (chrome removed) matching `cta_terms`. `data-cta="primary"` is only a detail (`marked_primary`). Reason: counting marked primaries on the new page but every matching link on the old page compared two different things.
  - Unknown is never 0: no report → `unsupported` None; empty `compare.questions` or `cta_terms` → not measurable; a built page without claim markup → not measurable with "build bug".
  - Accepted limit: terms match as substrings ("Euro" also in "Europa"). Same rule for both pages, so fair, but a coarse proxy.
  - Status "exception: <gap>" only when the failed gates are exactly `top_facts` and nothing was not_run; otherwise "exception: <reason>".

## After the real Phase 5 run (the user's answers via Control, 2026-12-02)
- **Short name in heading** ("Short name in heading"): optional `short_name` per programme in config/programmes.yaml. With it the H1 is `h1_short` "{short} studieren: {name} ({degree})" (or `h1_short_no_degree`), e.g. "BWL studieren: Betriebswirtschaftslehre (B.A.)". Without it the H1 is unchanged. Only Betriebswirtschaftslehre has one (BWL). No programme names in code. Tests: tests/test_build_short_name.py.
- **A missing price is like a top-fact gap** ("Like a top-fact gap"): config/build.yaml `not_run_when_gap: {price_label: [price]}`. A required check that could not run only because every listed field is a top-fact gap (open or accepted) doesn't block as "not run". The gap decides: open → exception "top facts are gaps: price" (status in the comparison: "exception: price"); accepted by the user ("Accept as gap") → released without a price. The check stays in decision.not_run, and decision.excused_not_run says why. Tests: tests/test_build_price_gap.py.
- **Price gate:** only a sentence that states an amount (a digit, "€" or "Euro") must say "regulär". Reason: the real run failed Psychologie on "Der Preis hängt vom gewählten Zeitmodell ab.", which shows no price.
- **Code review fixes:** only a check that ran with its config and found nothing (non-empty `input`) is excused; "no price_label config" is never excused. Every exception decision carries `blocked_by` (not_run | top_fact_gap | gates); the comparison status reads it, and falls back to the reason text only for older reports. A made-up amount with an accepted price gap is still blocked (numbers_in_facts).
- **Fields per degree** (Fact checking's admission_first_degree, the user's option A): build_page reads `programme.degree` once. Top facts go through facts.top_facts_for (a Master: admission_first_degree stands in for admission_abitur; an empty list after filtering is not_run, never a pass). page_gaps and the usable facts skip fields that config/fact_fields.yaml says don't apply to the degree, so a Bachelor admission fact never reaches a Master writer. A field unknown to fact_fields.yaml is never dropped, and a config test requires every section field and top fact to be known. The admission section lists admission_first_degree. Tests: tests/test_build_degree_fields.py.

## Page tree (the user 2026-12-02, via Control: "its a page tree"; SEA and dynamic deferred)
- One generated page per page of the tree: `data/sources/layers_<slug>.json` (Fact checking's discovery), else the brief's `pages:` (docs/intake_pages_contract.md), else the overview only and "layer pages not run". config/page_types.yaml `layer_pages: [study_model, variant]`, `extra_pages: []`.
- `python -m pipeline.run build --programme X --tree` → `command.build_tree`. Every page has the same gates plus `links`, which is not required but blocks when it fails. A bad entry or a crash on one page gives an error row, and the other pages are still built. Links to pages that weren't written are reported (`broken_links`). The command exits 1 on either.
- Facts per page: own scope plus parents, never a sibling model. A layer page needs its model (a variant inherits its study model's). `model_gaps` are filtered to the page's model. A user's accept of a model-specific gap counts only for that model's pages. The decision log names the page (`evidence.request_id`). The rationale uses the page's own facts.
- Builder calls:
  - **Links:** "Mehr zu diesem Studiengang" sits above the footer, using the existing section markup (Control: option A, the user can change it). Sibling study models are linked by name only, never with their facts.
  - **Fact box:** per (field, model), the fact at the page's own scope wins, then the closest level. A variant's value never stands in for its study model's (a field without a model-level fact stays a gap on the overview).
  - **keyword_placement:** words that only come from the page's study-model name ("Duales Studium") don't count as variant 1 in the H1.
  - **Tracking IDs** are inserted into real tags only (not into comments, style or script).

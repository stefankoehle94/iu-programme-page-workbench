# Overview page basics: content, structure, pictures (design, 2026-12-04)

Status: DRAFT for the user's approval. Owner: Control. Builders: Facts, Build pages, Workbench sessions.
Inputs: the user's 6 observations (2026-12-04), `docs/reviews/2026-12-04_soziale-arbeit_vs_iu-de.md`,
`docs/page_blueprint.md` Part 2, `docs/style_guide.md`, `config/page_types.yaml`, `config/build.yaml`.

## 1. Intent (why)
Our overview page states facts but doesn't help a visitor decide or act. iu.de does that better
(the user: "the existing page does it much better"), while our page is better on prices, weekly
hours and admission. Goal: **get the basics right for every overview page**, so the pipeline builds
a page that answers *why this programme, why at IU, what after* and leads to a brochure request or
"Studienplatz sichern", from facts only.

The user's priorities: **content first (structure, wording, facts) and pictures**. Visual design
may take shortcuts: reuse the existing IU-style renderer and CSS; no new design system.

## 2. The user's observations → what changes
| # | Observation (the user) | Change |
|---|---|---|
| 1 | Hero text creates no AHA moment, disconnected | Hero = hook line + 3 key-fact chips + proof strip (§4.1) |
| 2 | "Kurz und knapp" unclear, no job to be done | Fact box removed; its facts go to hero chips and one cost & time table (§4.5) |
| 3 | Repeats info; never says why this programme, why IU, what after | New sections "Why this", "Why at IU"; each fact said once (§4.2, §4.3, rule R1) |
| 4 | No interactive elements, no pictures | Interactive slot (A finder default / B calculator / C expandable boxes); a picture per section where IU has one (§4.4, §5) |
| 5 | No CTA to the layer pages (Fernstudium, Duales Studium …) | A card per layer with a link to its page (§4.4) |
| 6 | No area to interact and capture data | Inline 2-step lead form, mock submit (§4.7) |

## 3. Goals, non-goals, anti-goals
**Goals**
- G1 Every overview page (any programme) has the section set in §4, built by the pipeline.
- G2 Each section has one job (the question it answers) and says each fact once.
- G3 Pictures: a matching IU picture per section where one exists.
- G4 Layer cards link every layer the programme has (read from the page tree / sources).
- G5 One interactive slot with 3 interchangeable blocks; the finder is the default.
- G6 A mock lead form that stores entries locally and can later be wired to a CMS through one adapter.
- G7 Every new rule has a check with a planted error that fails it.

**Non-goals (later projects)**: journey placement, tracking, A/B testing, personalisation per
visitor (a separate session starts after this design is approved); a real CMS or lead store;
a new visual design.

**Anti-goals (a failure even if it works)**
- Any invented fact, number, role, rating or promise. A block without facts is left out, not filled.
- Per-programme hand edits; a rule that only works for Soziale Arbeit.
- Hype or pressure copy (style guide rules 4 and 7 stay gates).
- A form that sends data anywhere.

## 4. Page structure (overview, all programmes)
Order replaces `config/page_types.yaml` `overview.sections`. Headings stay the visitor's question
(style guide rule 8). Primary CTA stays „Studienplatz sichern", secondary „Studienbroschüre anfordern".

```
1 hero        H1 = keyword · eyebrow models · hook line · 3 fact chips · proof strip · CTAs · picture
2 why         "Was machst Du mit {Programme}?" 3 job-role cards (picture, expandable)
3 why_iu      "Warum {Programme} an der IU?" 3–5 offer facts as short bullets
4 models      "Welches Studienmodell passt zu Dir?" card per layer + link · interactive slot
5 cost_time   "Was kostet es und wie lange dauert es?" ONE table + 2–3 sentences · CTA
6 admission   "Kann ich {Programme} studieren?"
7 content     "Was lernst Du?"
8 recognition "Ist der Abschluss anerkannt?" incl. professional recognition where it exists
9 lead        "Hol Dir die Broschüre": what you get + 2-step form (mock)
10 faq        "Häufige Fragen"
11 contact    "Noch Fragen?" Studienberatung and contact channels, from facts
```

### 4.1 Hero
- **Hook line**: one framing sentence that names the purpose of the field in the visitor's terms
  (e.g. for Soziale Arbeit: helping people in difficult situations). No number, no IU claim, no
  promise, no superlative; judged by Tone & voice for hype. Written by the writer from the
  programme's career/content facts' topic, never copied from iu.de's slogan.
- **3 fact chips** (code, not prose): degree · shortest duration · lowest regular price per month
  ("ab 259 € im Monat") or "0 € im Dualen Studium" when a dual model exists. From facts only.
- **Proof strip** (code): state recognition (fact) + ratings/awards shown on iu.de (§6, exception).
  Each badge has its source page; no badge without a fact.
- 1 sentence max of hero prose besides the hook. No ECTS in the hero.
- Picture: the programme's IU hero picture (exists today).

### 4.2 Why this programme ("what you do after")
- 3 **job-role cards**: role title + 1–2 sentences "what you do there" + picture if IU has a
  matching one. Roles come from facts: BERUFENET (outside-world, framed "typisch …") and/or IU's
  career section (IU claim about its graduates' fields: allowed as "Mögliche Berufsfelder" only,
  never as an outcome promise).
- Pay and demand only as framed outside-world facts with publisher; automation-risk statistics
  are **not** used on overview pages (they read as a warning; no decision value at this stage).

### 4.3 Why at IU
- 3–5 bullets, each one IU offer fact: e.g. no NC, trial month (Probemonat), start any time
  (Fernstudium), number of study locations / virtual campus (dual), weekly hours, Comfort Start.
- Only facts that are true for this programme and model; a model-specific fact names its model.
- No comparison with other universities, no adjectives about IU.

### 4.4 Models (layers) + interactive slot
- One card per layer the programme has (from the page tree / registry, not hardcoded):
  what it is, who it suits, 3 short bullets, button "Mehr zum {Layer}" → the layer's iu.de page.
  Variants of one layer (Teilzeit I/II, Vollzeit) are bullets inside its card, not cards.
- **Interactive slot** (one block, config-switchable for later A/B):
  - **A Study-model finder (default)**: 3 questions (e.g. "Arbeitest Du gerade?",
    "Hast Du Abitur?", "Wie viele Stunden pro Woche?") → the matching model(s) with duration,
    price, link to the layer page, and the lead form pre-filled with the answers. Questions and
    mapping come from facts (admission, weekly hours, model descriptions); a question no fact
    can answer is left out. Plain JS in the page, no tracking.
  - **B Cost calculator**: pick model + time model → total regular cost and end date.
  - **C Expandable boxes only**.
  - The slot choice lives in config (`page_types.overview.interactive: finder`).

### 4.5 Cost & time
- One table: model · time model · duration · hours/week · regular price/month · start.
- 2–3 sentences: the trade-off (style guide rule 13), dual = 0 € because the partner pays.
- CTA after it (unchanged). The old "Kurz und knapp" box is removed.

### 4.6 Admission · content · recognition
- As today, but **R1 (each fact once)**: ECTS appears in recognition only (and the table if
  needed), not in hero or models.
- Recognition must include **professional recognition** (e.g. „staatlich anerkannte:r
  Sozialarbeiter:in") when the programme has that fact; it becomes a **top fact** for programmes
  where the field defines one (config, not code: `top_facts` per field).

### 4.7 Lead form (mock)
- Left: 2 steps like iu.de (step 1: interest + first/last name; step 2: email, optional phone,
  consent text). Right: "Das erhältst Du kostenlos" list built from the brochure's contents fact.
- Submit: shows a thank-you, stores the entry in `data/leads/<programme>.jsonl` marked
  `"mock": true`, via one adapter (`pipeline/serve/leads.py` or similar). Nothing leaves the machine.
- Finder answers (§4.4) pre-fill the interest field.
- The page says nothing untrue: no "Deine Daten werden sicher übertragen" while it's a mock.

### 4.8 FAQ and contact
- FAQ rule tightened: the first sentence answers the question asked (yes/no, the number, the list).
  "In welcher Stadt?" needs the city list fact; without it the question is skipped.
- Contact: Studienberatung + channels (call-back, phone, WhatsApp, email) from an IU contact fact.

## 5. Pictures
- Source: IU's own pictures from the programme's and its layers' iu.de pages (reuse allowed by
  the user 2026-12-02), via the existing image step (`pipeline/images`).
- Slots: hero, each job-role card, each layer card, why_iu (one), lead (brochure image).
- Match by the image's page section and IU alt text; a slot without a match stays empty
  (no stock, no generated image in this project). Keep the "KI-generiert" label where IU marks it.
- The selection log says why each picture was chosen.

## 6. Facts: what the pipeline must extract (for any programme)
| Field | Source | Status today (Soziale Arbeit) |
|---|---|---|
| career_roles (title + what you do) | BERUFENET, iu.de career block | partly (fields only) |
| professional_recognition | iu.de, state rules | fact exists, not on page |
| locations / virtual campus | iu.de FAQ "In welcher Stadt" | missing (extractor missed the list) |
| trial_month (Probemonat) | iu.de | missing |
| study_start incl. Comfort Start | iu.de | exists |
| weekly_hours per time model | iu.de | exists |
| contact_channels | iu.de footer/contact block | missing |
| brochure_contents | iu.de brochure box | missing |
| ratings, awards (proof badges) | as shown on iu.de, quoted with page | missing; **exception** to the independent-source rule, approved by the user 2026-12-04 for proof badges only |
| model descriptions (what/who) | layer pages | partly |

Rule unchanged otherwise: IU pages prove IU's offer; outside claims need an approved source;
a missing fact is a gap, never invented.

## 7. Rules (style guide / blueprint) and their checks
| Rule | Check (gate unless noted) | Planted error |
|---|---|---|
| R1 Each fact said once (tables replace sentences) | `fact_once`: the same fact id or value cited in > 1 section (except the table + its section) | ECTS cited in hero + models + recognition |
| R2 Hook line: framing, no claim/number/promise | inside Tone & voice + code: hook has no digits, no fact ids | hook with "180 ECTS" or "garantiert" |
| R3 Every layer has a card with a working link | `layer_cards`: layers in registry == cards on page | a programme with 2 layers, 1 card |
| R4 Top facts per field present (e.g. professional recognition) | existing `top_facts` gate, config per field | page without professional_recognition |
| R5 FAQ answer first | judge rule + code: first sentence of a yes/no question starts with Ja/Nein | BAföG answer without yes/no |
| R6 Lead form never claims a real transfer while mock | `mock_honest`: no "sicher übertragen"/"gesendet" text when adapter is mock | form with the iu.de privacy line |
| R7 No automation-risk stats on overview pages | `no_risk_stats` (config list of fields) | page with the IAB 9 % sentence |
| R8 Pictures only from IU sources with a log entry | `images_logged` (exists in part) | an image without a selection-log entry |

## 8. Approaches considered
1. **Rules + blueprint drive the pipeline (chosen).** Config/blueprint define sections and
   slots; style guide defines copy rules; facts are extracted for any programme; each rule has a
   check. Works for every programme, keeps every sentence explainable.
2. Hand-designed template per programme: fast for one page, breaks the reproducible pipeline goal.
3. Let the writer choose structure freely: flexible, but pages can't be explained or checked.

## 9. Decided by the user (2026-12-04)
- Content and pictures before visual design; design shortcuts allowed.
- Data capture is a mock for now; prod later connects a CMS and real lead capture.
- Finder, calculator, expandable boxes = 3 interchangeable variants for later A/B tests.
- Ratings/awards: "fine for now taking what's already on the pages".
- Order: basics design → approval → then a separate session designs journey, tracking, A/B,
  personalisation; building that waits for the basics merge.
- Earlier, still valid: primary CTA „Studienplatz sichern", brochure secondary; links to live
  iu.de layer pages; FAQ 6–8 questions; Du; no hype; no invention.

## 10. Who builds what (one branch each, Control merges)
0. Control merges the Tone & voice fix `e4d579d` first (the new rules build on its prompts).
1. **Facts**: §6 fields for any programme; ratings/awards exception; planted test that a badge
   needs an iu.de quote.
2. **Build pages**: §4 sections, writer/reviser/judge prompts, R1–R7 checks, hero chips/proof
   strip, layer cards, interactive slot (A default, B, C), lead section markup.
3. **Workbench**: mock lead adapter + local store + a "Leads (mock)" list; images per slot in
   the page view; the page view's check groups gain the new checks.
4. Test: one Rebuild of Soziale Arbeit **and** Psychologie (second programme) by the user;
   every R-check passes or names a gap.

## 10a. Answers to the builder check (Control's calls, 2026-12-04; the user may overrule)
1. **Layer = study model.** The page tree was cut in the reset; layers are the study models
   discovered as `study_models` facts, linked via `page.json` `model_links`. `layer_cards`
   compares cards with those facts. No layer registry is rebuilt in this project.
2. **Badges**: the badge shows what iu.de shows (e.g. "4,6 Sterne", award name), never a source
   name in page text (`no_proof_on_page` stays). The source page goes to the rationale and the
   fact. Status: `auto_accepted` through a new, named exception path `proof_badge_from_iu`
   (fields `rating`, `award` only), with a planted test that other fields can't use it.
3. **Top facts**: no "field" per programme (that would be a hand look-up). Rule instead:
   `professional_recognition` is a top fact **when the programme's facts contain it**; a
   programme without that fact isn't failed for it. Config: `top_facts_if_present`.
4. **0 € chip**: allowed; the dual funding fact already says "0€ für Studierende" and passes
   `numbers_in_facts` on today's page. No dual fact with 0 € → no chip.
5. **R1 scope**: R1 applies to prose sentences. Code-rendered summaries (hero chips, the cost &
   time table, the proof strip) are exempt; a sentence must not repeat a value a summary shows
   in the same section.
6. **Psychologie test**: done by the user's Create page click in the Workbench, like any page.
   Model calls run on the subscription login; uncached keyword volumes ask for approval in the
   UI as always. No spend without that click.
7. **Order**: Control merges `e4d579d` into main before any builder starts; each builder
   session plans and builds only its part of §10 on its own branch.

## 11. Left to the builders
Exact headings wording within the rules; table layout; finder question wording (from facts);
CSS for cards/chips (reuse the IU tokens in `app/theme.py` / page CSS); file and module names.

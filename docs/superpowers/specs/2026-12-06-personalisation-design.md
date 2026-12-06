# Personalisation, journey placement, tracking and A/B tests (design, 2026-12-06)

Status: APPROVED by the user 2026-12-06 ("Approve, write plan"). Design only; building waits for the plan approval.
Builds on: `docs/superpowers/specs/2026-12-04-overview-page-basics-design.md` (the overview page and
its interactive slot), `docs/style_guide.md` Part 2 (CTA) and Part 3 D9–D11, `docs/experiment_plan.md`
(approved test ideas U2, E-swap, K4), `docs/experiment_plan_old_phase8.md` and tag
`before-reset-2026-12-02` (old tracker, simulator, winner rule).

## 1. Intent (why)
The user (2026-12-04): capture visitors by the interests they have and the part of the journey they
are on, to reach **higher conversion rates**. The page should feel made for the visitor's question
without ever changing what is true, and we must be able to **learn** whether a change works.

- **Primary conversion:** „Studienplatz sichern" leads to a (mock) Studienplatz form; the visitor
  shares more data and becomes a lead IU can work on.
- **Secondary conversion:** the brochure request (also gives contact data), for visitors not ready
  to secure a place.

## 2. Decided by the user (2026-12-04 to 2026-12-06)
1. Conversion: primary = Studienplatz form sent; secondary = brochure form sent.
2. All three data levels (§6.2): anonymous, consented, known lead.
3. Primary button is **always** „Studienplatz sichern"; only the **secondary** button changes by
   stage (exploring: brochure, comparing: Studienberatung, deciding: none).
4. One page per programme with swappable parts, not separate pages.
5. Checks must see each variation in its own page context, never all alternatives at once.
6. Each variation must be A/B-testable; we must be able to learn what works.
7. Triggers must be clear and testable in the Workbench; How it works explains personalisation.
8. After research (2026-12-06), accepted: AI-assistant visitors start at *comparing*; read the
   referrer **host only** and keep only its category; the visitor's own choice beats our guess (superseded by decision 11).
9. Defaults accepted with "write the design doc": follow-up emails designed (§10) but built later;
   the user approves every winner while visitors are simulated; retention 90 days (anonymous
   events), 30 days (consented profile), leads until deleted.
10. Builder check (2026-12-06): **the default page stays live**; a personalised view is only the
    challenger in each segment's first test and goes live when the user approves its win.
    The **Studienplatz mock form uses the same fields as iu.de's own "Studienplatz sichern" form**,
    extracted as facts like everything else (missing = gap, never invented).
11. User 2026-12-06 (after Part A): **the visitor never picks an interest.** The interest comes
    only from the search question and the link the visitor uses (`?intent` from the keyword map,
    ad, email). No chips, no „ändern", no „Angepasst …" label; the finder sets model and stage,
    never the interest. Simpler page, nothing to explain.
12. User 2026-12-06: **ad keyword → page version.** An ad link carries `?intent=` or the keyword
    (`utm_term` / ValueTrack `keyword`). The keyword is looked up in that programme's keyword map
    (kept by the keyword service); its topic maps to an interest through one short table
    `ad_keyword_interest` in `config/personalisation.yaml` (the user edits only that table).
    No match = default view. Every URL with `intent`/`utm_*`/`keyword` carries a canonical to the
    plain URL, so search engines and visitors without a signal see the default page (no
    cloaking). Organic SEO intents are separate pages in the page tree, not variants. Local only:
    no ad account, no spend. `?intent=` beats the keyword when both are present.

## 3. Goals, non-goals, anti-goals
**Goals**
- G1 When a page is created, all its variations are created too, from one written spec (§6.3).
- G2 Every variation is checked in its own page context (§6.6); a failing variation names its view.
- G3 Triggers are explicit, logged and previewable in the Workbench (§6.1, §6.9).
- G4 Every variation can be A/B-tested against the default within its own visitors (§6.8).
- G5 How it works explains what personalisation is, where it comes from and what never changes (§6.10).
- G6 Every new check has a planted error that fails it.

**Non-goals (this project)**: sending real emails; a real CMS, CRM or consent platform; real
visitor traffic; bandits / automatic traffic shifting; personalisation of pages other than the
overview; per-visitor text written live by a model.

**Anti-goals (a failure even if it converts)**
- A fact, price or section hidden or changed for some visitors. A variation reorders and frames; it
  never removes.
- Pressure: countdowns, scarcity, fake deadlines, more than one reminder, a consent bar that nudges.
- Personal data leaving the machine, stored before consent, or read from IP, fingerprint or
  third parties.
- A check that passes because it never saw a variation (no vacuous pass).
- Per-programme hand rules; everything comes from config + facts for any programme.

## 4. Constraints
- Everything local (127.0.0.1); simulated visitors are always labelled SIMULATED.
- Text only from facts; the writer may produce new text only at build time, checked by the same gates.
- Code reuses the existing build loop, blocks, render, server and check catalogue; old A/B and
  tracking code from the tag is reused where it fits.
- `config/page_types.yaml` `next_step` per stage changes from *primary* to *secondary* (decision 3).

## 5. Approaches considered
1. **One page + variation slots, resolved per visitor on the local server (chosen).** The pipeline
   builds the page once plus a few alternatives per slot; `resolve()` turns it into one view;
   checks run on views. One URL, one set of facts, cheap checks, clean A/B arms.
2. **A separate page per interest × stage.** Simple to check, but 18+ pages per programme to build,
   keep fresh and index (duplicate content); a fact change touches all of them.
3. **Live per-visitor text from a model (current industry trend).** Most flexible, but nothing a
   visitor sees can be checked first; breaks "every sentence explainable".

Also considered and dropped for now: a contextual bandit instead of A/B tests. It needs much more
traffic per segment than we will have; plain A/B with a fixed rule gives a defensible answer.

## 6. Design

### 6.1 Signals, triggers and journey placement
**Signals** (all read on the server or in the page; nothing read from the device before consent):

| Signal | Where from | Gives |
|---|---|---|
| `?intent=` | link on an ad, search result (keyword map), email | interest |
| `?utm_term=` / `?keyword=` (ad keyword, decision 12) | ad click | interest, via the programme's keyword map: keyword → topic → interest |
| `?stage=`, `?ch=` | same links | stage, channel |
| referrer **host only** → category (search, ai_assistant, social, email, none) | request header; the full URL is never stored | channel |
| finder answers | visitor | model, stage |
| sections opened (cost table, model link) | visitor | stage |
| saved profile | level 1, after consent | interest, stage, model |
| known lead | level 2/3 personal link | stage = deciding |

**Interests:** `default`, `no_abitur`, `working_professional`, `career_changer`, `first_degree`
(= already holds a first degree, Master audience; repo: `config/fact_fields.yaml`
`admission_first_degree`, Master only, so it is skipped on Bachelor pages), **`cost` (new value)**.
**Stages:** `exploring`, `comparing`, `deciding`.

**Precedence (highest first, decision 11):** saved profile (an interest that came from an earlier link) >
link parameters > referrer category > default. The stage **only moves up** within a visit.

**Starting stage by entry:**
| Entry | Stage |
|---|---|
| broad search, social, no signal | exploring |
| admission search („… ohne Abitur") | exploring, interest no_abitur |
| cost or model search, ads for a model | comparing |
| AI assistant referrer | comparing (research 2026-12-06: these visitors arrive pre-informed) |
| brand search, email link, known lead | deciding |

**Moves up during the visit:** cost table or a model link opened → comparing; finder finished →
deciding; form sent → known lead.

All rules live in config (§6.3), never in code. Every resolve logs which signal won and why.

### 6.2 Data levels and storage
| Level | What | Where, how long | Basis |
|---|---|---|---|
| 0 anonymous | link + referrer category + in-visit behaviour | page memory, this visit only | no device storage |
| 0 anonymous | events (§6.7), random ID per page view, no IP | `data/tracking/events.jsonl`, 90 days | legitimate interest + opt-out (contested: DSK vs EDPB) |
| 1 consented | random visitor ID + last interest, stage, finder answers, model, visit count | browser storage + local server, 30 days | consent (§25 TDDDG) |
| 2 brochure lead | name, email, programme, optional phone; marketing opt-in yes/no + time | `data/leads/` mock, until deleted | the visitor's request; opt-in = consent + double opt-in |
| 3 application | Studienplatz form fields = iu.de's own form fields, as facts (decision 10) | `data/leads/` mock, until deleted | the visitor's request |

**Consent bar:** one small bottom bar, „Ja" and „Nein" equal in size, colour and position, on the
first layer (LG München I 2022, OLG Köln 2024). „Nein" gives exactly the same page; nothing is
written to the browser before „Ja". A footer link reopens the choice.

**What each data point may change:** see the flowchart agreed in the session (2026-12-06):
link → hook, order, model card, slot; stage → secondary button; finder → model card,
slot result, form pre-fill; saved profile → the same again on the next visit; lead data → form
pre-fill (and later emails). Anonymous events change nothing per visitor; they feed A/B results only.

### 6.3 The variation spec: how the pipeline knows what to build
New `config/personalisation.yaml`, same style as `config/keyword_templates.yaml` (`needs:` facts):

```yaml
interests:
  no_abitur:
    needs: [{field: admission_ohne_abitur}]      # missing → this interest is skipped, logged
    hook: {topic: "studying without Abitur", from_fields: [admission_ohne_abitur]}
    move_up: admission                            # section placed right after the hero
    model_first: {rule: admits_without_abitur}    # rule names are code, the table is config
    slot: {kind: finder, preset: {abitur: nein}}
  working_professional:
    needs: [{field: study_models, value_contains: "Fernstudium"}]
    hook: {topic: "studying alongside your job", from_fields: [study_models, duration]}
    move_up: cost_time
    model_first: {rule: part_time}
    slot: {kind: finder, preset: {working: ja}}
  career_changer:   {needs: [...], hook: {...}, move_up: why, model_first: {rule: most_flexible}, slot: {kind: finder}}
  first_degree:     {needs: [{field: admission_first_degree}], hook: {...}, move_up: admission, model_first: {rule: matches_first_degree}, slot: {kind: finder}}   # Master pages only
  cost:
    needs: [{field: price}]
    hook: {topic: "what it costs and how to fund it", from_fields: [price, funding]}
    move_up: cost_time
    model_first: {rule: lowest_price}
    slot: {kind: calculator}
stages:
  exploring:  {secondary: brochure}
  comparing:  {secondary: advisor}
  deciding:   {secondary: none}
signals: {referrer_categories: {...host lists...}, stage_rules: {...}}   # §6.1 as data
```

Each slot is described by: name, group (interest | stage | test), allowed alternatives, how an
alternative is made (writer / code), and which checks apply. The exact field list for each
interest's `needs` is left to the builder, but must use existing fact fields only.

### 6.4 Build: variations are created with the page
- **Writer:** in the same call that writes the page, writes one hook per interest whose `needs`
  are met (`hooks: {interest: text}` replaces the single `hook`). Judge and reviser run on every
  hook, read inside the hero section. Hook rules unchanged (R2: framing, no number, no promise).
- **Code:** builds, per interest and stage, the section order, model-card order, slot preset and
  secondary button from the spec and facts. No model call.
- **page.json** gains `variants`:
  ```
  variants.slots.hero_hook   {group: interest, alternatives: {default: …, no_abitur: …}}
  variants.slots.slot_tool   {group: test|interest, alternatives: {finder, calculator, boxes}}
  variants.slots.second_cta  {group: stage, alternatives: {brochure, advisor, none}}
  variants.rules             {interest → move_up, model_first, slot preset}
  variants.skipped           [{interest, reason: "fact admission_ohne_abitur missing"}]
  ```
- Everything outside `variants` is shared by every view.

### 6.5 Resolve and serve
- `resolve(page, interest, stage, arms) → view`: one concrete page with **exactly one alternative
  per slot**, sections reordered by the rules, all sections present.
- The local server reads the signals, resolves and serves the view. A visitor never receives
  unused alternatives in the HTML. No `?intent` = default view (what search engines see);
  `?intent` URLs carry a canonical link to the plain page URL.
- **In-visit changes** (finder, opened sections) only reorder sections, swap the model-card
  order and the secondary button, in the page's own JS. The hook is chosen once at load, so the
  page never jumps and every reachable view is a checked view.
- No „Angepasst …" label and no „ändern" link (decision 11): the visitor cannot change the interest.

### 6.6 Checks: variations included, never seen as a whole
- **Views, not the raw page.** Whole-page checks run on resolved views only. The pipeline renders
  every reachable view (interests with met `needs` × stages ≈ 18 per programme) and runs the
  **code** checks on each: one primary CTA, each fact once (R1), keyword stuffing, top facts,
  headings, title/meta/H1, `layer_cards`, `mock_honest`.
- **Alternatives in context.** Text checks and the judge run once per alternative, inside its own
  section (a hook is checked as part of the hero). No judge call per view.
- **Findings name their view or alternative** (e.g. "view no_abitur × comparing: admission missing").
- **Guard:** a check handed an unresolved page (with `variants` alternatives) returns *not run* with
  the reason, never pass. Planted error: two hooks visible at once must fail.
- **New checks (test-engineer first, planted error each):**
  | Check | Fails when | Planted error |
  |---|---|---|
  | `same_facts_every_view` | a view lacks a section or fact id the default has | rule that drops `recognition` |
  | `variant_spec_fits` | a rule names a section/model/fact that doesn't exist, or a skipped interest is served | `move_up: costs` (typo) |
  | `no_layout_shift` | Lighthouse CLS > 0.1 on 2–3 resolved views | swap after first paint |
  | `privacy_local` | a request leaves 127.0.0.1, browser storage written before „Ja", an event field not on the allowlist, a full referrer stored | event with `email` field |
  | `one_reminder_max` (with emails, later) | more than one reminder per application | two reminders queued |
- Existing Workbench check groups gain a "Variations" group: grid of views × pass/fail/skipped.

### 6.7 Tracking (local, own tracker)
Reuse the tag's `pipeline/tracking/events.py` pattern: allowlisted fields only, anything else
rejects the event; personal-looking values rejected; server adds time and `simulated`.
- **Events:** `page_view`, `section_reached`, `cta_click` (known labels only),
  `finder_done`, `slot_used`, `form_step`, `form_submit` (brochure | studienplatz), `consent`
  (ja | nein).
- **Common fields:** page, view (interest, stage, arms), channel category, view_id (random per page
  view), visitor_id only at level 1.
- `POST /event` on the local server; opt-out link in the footer stops events for that page view.

### 6.8 A/B tests: learn what works
- **Defined** in `config/experiments.yaml`: id, segment (e.g. `interest=no_abitur`), slot or rule,
  arms with split, primary metric (Studienplatz form sent per visitor), secondary (brochure form
  sent), guardrails (bounce, read to end, form drop-off; later unsubscribe), baseline, smallest
  effect worth finding, seed.
- **Rules (from the old Phase 8 loop):** frozen with a hash before start; minimum visitors per arm
  computed; runs once; two-sided two-proportion z-test, alpha 0.05, power 0.8, guardrail tolerance
  0.02; below minimum = *not enough visitors* (never pass).
- **First test per segment:** default view (live) vs personalised view (challenger). Until the user
  approves a win, `resolve()` serves the default to that segment outside the test.
- **One test per segment and slot at a time.**
- **Known tests ready:** interactive slot finder vs calculator vs boxes; U2 2-step vs 1-step lead
  form; E-swap primary/secondary; K4 mobile sticky bar; per-interest hook vs default hook.
- **Winner:** the user approves every winner while visitors are simulated (decision 9). An approved
  winner becomes the default alternative for that segment; losers stay logged and are not retested
  by accident.
- **Across programmes:** a winner on one programme becomes a *suggested* test on the next; a rule
  becomes general only when the user decides.
- **Simulated visitors** (tag `pipeline/tracking/simulate.py`) carry interest/stage/channel mixes
  from config, labelled SIMULATED in every result and report.

### 6.9 Workbench: see and test every variation
Layout changes, so each needs the user's OK when built (memory: no silent UI changes; links, not
radios, for navigation).
- **Page view → "View as" links** (interest × stage × arm). Each opens that resolved view with its
  own check results and the log line "why this view" (which signal won).
- **Variations grid:** every view and alternative with pass / fail / skipped and the reason.
- **Trigger tester:** paste or pick a link (`?intent=…`, referrer category) and see which view it
  resolves to and why.
- **Experiments page:** list tests, define one from the spec, run simulated visitors, see results
  (SIMULATED), approve or reject the winner.
- Existing "Leads (mock)" list shows both forms.

### 6.10 How it works: a personalisation section
A new part in the How it works screen (`app/main.py how_it_works_screen`):
1. **What personalisation is here:** one page, a few swappable parts; what may change, what never
   changes.
2. **Where it comes from:** the signals table and precedence (§6.1) as a picture.
3. **How variations are made:** spec → writer hooks + code rules → checked per view.
4. **What we store:** the data-level flowchart (§6.2).
5. **How we learn:** A/B tests, winner rule, user approval.
Text and pictures generated from config where possible, so the explanation stays true when rules change.

## 7. Research basis (2026-12-06; not legal advice, a lawyer must confirm before real traffic)
- Message match (hook matching the search) lifted conversions 31.4% in one vendor test (Unbounce /
  Campaign Monitor): directional only.
- Privacy-first personalisation = contextual data, first-party only (here: no visitor-declared interest, decision 11) (multiple
  2026 vendor guides; Chrome retired most Privacy Sandbox APIs in 2025).
- AI-assistant referrals: small share, convert higher (Microsoft Clarity, Seer, Ahrefs; numbers vary).
- Bandits need traffic; A/B is clearer for small segments (Optimizely, Adobe).
- §25 TDDDG: device storage needs consent; whether reading URL parameters falls under it is
  **not settled**; server-side counting without cookies under legitimate interest is **contested**
  (DSK vs EDPB). Consent bar: equal reject on the first layer (LG München I 2022, OLG Köln 2024).
- Email marketing: explicit consent + double opt-in, neutral confirmation email (UWG §7, BGH 2011).
- EU Digital Fairness Act proposal (11 Nov 2026) targets dark patterns and unfair personalisation.

## 7a. Builder-check answers (Control's calls, 2026-12-06; the user may overrule)
1. **A/B split unit:** level 0 splits per page view (`view_id`, no storage before „Ja"); a
   consented visitor (level 1) keeps one arm via `visitor_id`. Known limit: an anonymous person
   returning may see both arms; reports state it. The simulator models both.
2. **E-swap vs decision 3:** decision 3 sets the *default*. E-swap stays an approved test
   (`docs/experiment_plan.md`, user 2026-12-04) and is the only allowed exception: in its arm the
   brochure is the primary. `one_primary_cta` checks "exactly one primary per view", not a fixed label.
3. **Deciding stage:** the `lead` (brochure) section stays on every view (nothing is removed);
   only the secondary *button* next to the primary disappears.
4. **Slot conflict:** inside a running slot test, the test arm decides the slot kind; the interest
   only sets the preset if the arm is the finder. Outside a test, the interest decides.
5. **Mid-visit change** (finder done, section opened): no reload; JS reorders sections, model cards and the
   secondary button; the hook stays as loaded (§6.5).

## 8. Left to the builder
Module and file names; exact `needs` fields per interest (existing fact fields only); exact
referrer host lists; event payload shapes within the allowlist; resolve caching; grid styling;
how the simulator's visitor mix is configured.

## 9. Former open points (all answered)
- ~~`first_degree` meaning~~ answered by the repo: already holds a first degree (Master). No
  school-leaver interest is added (the user, 2026-12-06: "no").
- ~~Studienplatz form fields~~ decided (decision 10): iu.de's own form fields, as facts.

## 10. Later: follow-up emails (designed, not built in this project)
Brochure email without advertising; with confirmed opt-in, one email that answers the visitor's
interest question with a personal link; returning via that link = deciding, form pre-filled; an
unfinished Studienplatz form gets one reminder ("progress saved", no deadline), then nothing;
max 1 email per week, pause and unsubscribe in every email. Mock emails would be stored locally,
never sent.

## 11. Who builds what (one branch each, Control merges after a green suite)
1. **Spec + build:** `config/personalisation.yaml`, writer hooks per interest, code rules,
   `page.json variants`, `resolve()`, `page_types` secondary-by-stage fix.
2. **Checks:** views, per-alternative judge, guard, the new checks with planted errors.
3. **Serve + track:** server resolve, consent bar, Studienplatz mock form, `/event`, tracker reuse.
4. **Experiments:** config, simulator, winner rule, reports (reuse tag code).
5. **Workbench:** View as, variations grid, trigger tester, experiments page, How it works section.

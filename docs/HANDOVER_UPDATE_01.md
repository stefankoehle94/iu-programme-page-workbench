# Handover Update 01: IU answers, universal page creation, measurement, journey

> **For Claude Code.** This **extends** `HANDOVER_ClaudeCode.md`; it does not replace it. Where the two conflict, **this file wins**.
> The pipeline is already being built. Don't restart anything. First tell Stefan what this changes for the current phase and the ones already done, propose the smallest set of changes, and wait for approval.

---

## 1. What IU told us (Fabian, 2 Dec 2026)

| IU answer | What it means |
|---|---|
| The target is the **programme overview page** (e.g. `iu.de/bachelor/soziale-arbeit/`), **but the concept should apply to other goals too** | Build for the overview page, but page creation must be **universal**: page type and goal are inputs, not hard-coded (§2) |
| **No internal numbers** can be shared. Use public data and assumptions | Measurement relies on proxies + public estimates + a tracking plan for the real numbers later (§3) |
| Traffic: **mostly SEA, then SEO/Social. SEA goes to separate landing pages** (e.g. `iu-fernstudium.de/lp/bachelor/soziale-arbeit/`) | There are **two front doors**. The overview page mainly gets SEO, social, AI-assistant and returning traffic (§4) |
| Deciding questions: **FAQs plus public forums**, "a lot to base this on" | Add a sourced question-research step (§5) |

**Observed on the SEA landing page** (re-verify from a snapshot): no main navigation, roughly 9 CTAs (mostly brochure), a promo bar (code, discount, cashback, iPad, deadline), reviews and awards, and **no duration, fees, ECTS or admission rules**. It's a lead-capture page by design.

---

## 2. Universal page creation: inputs and variables

The pipeline must create any page from a **page request**, not from a fixed template. Everything below is a selectable input with a sensible default.

### 2.1 The page request (one YAML file per page)
```yaml
# requests/soziale-arbeit_overview.yaml
programme: soziale-arbeit          # from config/programmes.yaml (any programme)
page_type: overview                 # overview | sea_landing | study_model | comparison
goal: help_decide                   # help_decide | capture_lead | start_application
study_models: auto                  # auto = discovered from sources | [fernstudium, dual, campus]
market: DE                          # DE | AT | CH | INT  (affects facts like prices, recognition, wording)
language: de                        # de | en
audience_intent: default            # default | working_professional | no_abitur | career_changer | first_degree
journey_stage: exploring            # exploring | comparing | deciding  (drives the ONE next step)
entry_channel: seo                  # seo | sea | social | ai_assistant | email | direct (for assumptions + tracking)
deciding_questions: [admission, cost, time, recognition, career]   # order = emphasis
sections:                           # optional overrides; default comes from page_type
  include: []
  exclude: []
length: standard                    # short | standard | detailed
personalisation: off                # off | variants | visitor_choice | decision_helper | qa
images: reuse                       # reuse | generate | none
seo_target_queries: auto            # auto = from question research | list of queries
```

### 2.2 Page types (config/page_types.yaml)
| Page type | Goal (default) | Blueprint | One next step (default) | Success proxy |
|---|---|---|---|---|
| **overview** (target) | help_decide | Facts per study model + the 5 deciding questions + careers + choose model | By stage: brochure → advisor → apply | Decision coverage, facts found early, model chosen |
| **sea_landing** | capture_lead | Message match to keyword, short proof, key facts, form | Brochure request | Lead conversion proxy, message match |
| **study_model** | start_application | All model facts: price, time models, starts, exams | Apply / trial month | Completeness, consistency with overview |
| **comparison** | help_decide | 2–3 programmes side by side from facts | Advisor | Coverage of differences |

### 2.3 Rules
- **Same gates for every page type** (facts traced, Du, one CTA, no pressure, same core facts). Only blueprint, goal and proxies change.
- **Goal ≠ pressure.** Even `capture_lead` follows "never pressures or misleads". Promotions are only allowed if true, dated and sourced.
- **Facts depend on market** (DE/AT/CH prices and recognition can differ). The fact schema gets a `market` field; a missing market-specific fact is a gap, not a copy of DE.
- The **workbench Create screen** shows these inputs as dropdowns, with defaults from the page type.

---

## 3. Numbers and tracking: SEA vs. organic

IU shares no numbers, so we build three things: **public estimates now, proxies now, and a tracking plan for real numbers later.**

### 3.1 Public estimates (Phase 1 research, all sourced in `docs/channel_research.md`)
| Question | Public source | Output |
|---|---|---|
| How big is paid vs. organic for iu.de and iu-fernstudium.de? | Similarweb (free), Semrush (free tier) | Rough split, labelled "estimate" |
| Which queries trigger IU ads, and where do they land? | Google Ads Transparency Center, manual SERP checks for each programme's main queries | Query → ad/organic result → landing URL table |
| Which organic queries does the overview page rank for? | Manual SERP checks, Semrush free | Target query list per programme |
| What do AI assistants say about the programme? | Ask 3 assistants the top questions | Correct / wrong / missing facts |
| Page speed and real-user experience | PageSpeed Insights / CrUX | Baseline numbers |

### 3.2 Tracking plan (deliverable: `docs/measurement_plan.md`, used as owner)
- **Every generated page carries IDs:** `data-page-type`, `data-block-id`, `data-question`, `data-cta-id`, `data-variant`. Built into the renderer now, so tracking is possible later without changing pages.
- **Channel detection:** `utm_medium=cpc` or `gclid` → SEA; referrer Google with no click ID → SEO; social UTMs → social; AI referrers (chatgpt.com, perplexity.ai, etc.) → AI assistant; email UTMs → CRM.
- **KPIs per page type:** overview = engaged research (scroll to facts, model chosen, next step clicked) and assisted leads; LP = lead conversion; study model = application starts.
- **Attribution note:** with SEA dominant and last-click attribution, the overview page's **assist role** (people research there after an LP or email) is undervalued. Recommend reporting assisted conversions or a position-based/data-driven model. This is a hypothesis to validate.
- **Baseline as owner, week 1:** pull current numbers per page type and channel before any test.

### 3.3 In the case (no traffic)
Score old vs. new pages on the proxies (§2 of the main handover) **per page type**, and show the public channel estimates with clear "estimate" labels.

---

## 4. Journey: entry points and where users go next

![Journey v2](journey_v2.png)

**Two front doors, one decision:**
- **Lane A, paid search:** Google Ads → SEA landing page → brochure request → nurture emails → (assumed) back to iu.de to research.
- **Lane B, organic, social, AI, returning:** → programme overview → study model page / compare programmes / other providers → one next step by stage → advisor → application → enrolment.

**Design rules from the journey**
1. **Every page type has exactly one next step**, chosen by `journey_stage`.
2. **Page types link to each other on purpose:** LP → "Alle Details zum Studiengang" (overview); overview → study model page; overview → compare. Generated pages include these links from `programmes.yaml`.
3. **The overview page answers the deciding questions openly.** Hypothesis: today both page types hold the facts back behind the brochure; the overview page should not, because it serves researchers, SEO and AI assistants. The LP keeps lead capture as its job. **Risk:** fewer brochure leads, so this is the first A/B test (main handover §6).
4. **Personalisation on the overview page** relies on social/CRM UTMs, arrival from an LP or email, returning visits, and **visitor choice** ("Was ist Dir wichtig?"). SEA keyword intent applies to the LP page type, not here.

**Deliverables:** `docs/journey_v2.png` (provided) plus `docs/journey.md`: entry points → page type → next step per stage, marked as confirmed or assumed.

---

## 5. Question research (new Phase 1 step)
- Sources: IU FAQs (all programmes), Google "People also ask", forums (e.g. Reddit r/Fernstudium, gutefrage), review portals (StudyCheck, fernstudiumcheck).
- Output: `data/questions/<programme>.json` with question, category (admission, cost, time, recognition, career, other), frequency hint, source URLs.
- Forum and review content is **evidence of what people ask, never a source of facts** (tier ✗ for facts, allowed for question research only). Encode that in `config/sources.yaml` as a separate permission.

---

## 6. Changes to the build phases

| Phase | Change |
|---|---|
| 1 Sources | + snapshot SEA landing pages (baseline only) · + question research (§5) · + public channel research (§3.1) |
| 2 Facts | + `market` field on facts |
| 3 Checks | Gates unchanged; scores and proxies become **per page type** |
| 4 Write | Writer reads a **page request** (§2.1) + page-type blueprint, no fixed template |
| 5 Scale | + generate one **sea_landing** page from the same facts to prove universality · + the sixth-programme test from the main handover |
| 6 Personalisation | Overview: visitor choice + stage-based CTA first; campaign intent only for social/CRM/LP arrivals |
| 7 Workbench | Create screen = page request form with dropdowns (§2.1); pages list filters by page type and programme |
| 8 Docs | + `measurement_plan.md`, `channel_research.md`, `journey.md` |

---

## 7. Open assumptions (add to `docs/assumptions.md`)
1. LP leads come back to iu.de to research. *Test: path analysis from LP sessions as owner.*
2. The overview page assists conversions credited to SEA or email. *Test: assisted-conversion report.*
3. Showing facts openly on the overview page doesn't reduce qualified leads. *Test: A/B test, new default vs. current.*
4. The 5 deciding questions cover most of what people ask. *Test: question research coverage + advisor team check.*

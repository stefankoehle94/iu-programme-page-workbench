# Handover: IU Programme Page Workbench

> **For Claude Code.** This file is the brief for building the project. Read all of it before writing code. Build in the phases in §10, one phase per session, and stop at each "Done when" so the human can review.
> **Update:** read [`docs/HANDOVER_UPDATE_01.md`](docs/HANDOVER_UPDATE_01.md) (with `docs/journey_v2.png`) too. It extends this file and **wins where they conflict**; its steps start only after Phase 5.
> **Scope reduced 2026-12-02: overview page only.** One overview (Übersicht) page per programme, made only by a pipeline run. Study-model/variant pages, SEA pages, personalisation variants, tracking, simulated visitors and A/B tests (§6, §6.1, Phases 6–8) are out of scope for now; tag `before-reset-2026-12-02` has the removed code and data.
> **Owner:** Stefan Köhle (product owner, not an engineer). Explain decisions in plain words, keep the code simple, and prefer boring tech.

---

## 0. Context in one paragraph

IU Internationale Hochschule (Germany's largest university, about 130k students) set an interview case: *"Build a pipeline that produces programme detail pages (text and images) for five bachelor programmes: Soziale Arbeit, Psychologie, Betriebswirtschaftslehre, Gesundheitsmanagement, Wirtschaftspsychologie. Use the public pages on iu.de as source. Show the journey, personalisation, a readme, and how you worked."* The goal of this project is a **small local workbench** that can **create, review and fix** programme pages through one trusted pipeline, demonstrated on those five programmes, and designed so it could later publish to a CMS (e.g. Storyblok).

### IU's principles (hard requirements, quoted from the brief)
1. We never invent a fact. Every claim on a page can be traced to a source.
2. We speak to prospects in German, informally (Du), in plain words.
3. Every page has one clear next step.
4. Personalisation helps the visitor decide. It never pressures or misleads.
5. Use only public data. No real personal data.

### What IU evaluates
"How you think and work, not visual polish. A plain page from a pipeline you trust beats a beautiful page you cannot explain."

### Deliverables required by the brief → where they come from
| Brief asks for | Produced by |
|---|---|
| The pipeline + the five pages it produced | Phases 1–5 |
| The journey (one picture) | `docs/user_flow.png` (exists) |
| Personalisation shown on ≥1 programme, with reasoning | Phase 6 |
| A short readme | Phase 8 |
| How you worked (agent transcripts / session logs) | `transcripts/` (all phases) |

---

## 1. What we know about today's pages (input and baseline)

> ⚠ This comes from automated reads of 7 pages (Dec 2026). **Phase 1 must re-verify it from real snapshots.**

**Structure: 3 levels per programme**
| Level | Example URL | Contains |
|---|---|---|
| Hub | `https://www.iu.de/bachelor/psychologie/` | Pitch, careers, FAQ *questions* (answers collapsed), study-model choice. Hardly any hard facts (no price, duration, ECTS, admission) |
| Study model | `…/psychologie/fernstudium/`, `…/soziale-arbeit/duales-studium/` | The facts: ECTS, duration, price, start dates, trial month, promo |
| Conversion | brochure anchor `#info-material`, application `/obw/fs/`, callback, AI chat, WhatsApp | Leads, applications |

> **The pipeline is programme-agnostic.** The five programmes are only the **demo set** the brief asks for. Nothing in the code may be specific to them. Any IU programme (Bachelor, Master, MBA, other study models, other languages) must run through the same pipeline by adding one entry to `config/programmes.yaml`, with no code changes.

**Rules that follow from this**
- Programmes, their URLs and their study models are **data, not code** (`config/programmes.yaml`, or discovered from the hub page).
- Study models are **discovered from the sources**, not assumed. IU offers more than Fernstudium and Dual (e.g. campus/Präsenz, dual myStudium, English-taught), and each programme has its own mix.
- The page blueprint, checks and personalisation rules work on **generic fields** (admission, cost, time model, recognition, career), not on programme names.
- A programme with no public page uses a programme brief (§3.6).

**Example from the demo set (observed Dec 2026; re-verify in Phase 1)**
| Programme | Degree | Fernstudium | Dual |
|---|---|---|---|
| Soziale Arbeit | B.A. | ✓ | ✓ |
| Psychologie | B.Sc. | ✓ | ✗ |
| Betriebswirtschaftslehre | B.A. | ✓ | ✓ |
| Gesundheitsmanagement | B.A. | ✓ | ✓ |
| Wirtschaftspsychologie | B.Sc. | ✓ | ✓ |

**Issues observed** (the pipeline should fix these, and the review mode must detect them):
- Hard facts missing where most visitors land (hub); FAQ answers hidden
- Roughly 6–13 CTAs per page, mostly "Studienbroschüre anfordern"; two labels lead to the same URL
- Inconsistencies (e.g. "20+" vs "25" vs 24 listed locations; "100 % flexibel" while dual has fixed campus days; English meta description on a German page)
- Unsupported claims (e.g. "Dein Job ist absolut krisensicher")
- Two model pages checked carry `noindex`
- Promotions (code, cashback, iPad, deadline with no year) at the top of Fernstudium pages
- Keep: consistent Du; honest limits (e.g. Psychologie does not lead to psychotherapist licensure); AI images already labelled

---

## 2. What we optimise for

**Owner-level goal (real world):** more *qualified* sign-ups that turn into enrolments, not just more brochure clicks.
**What we can measure in the case (no traffic data):** proxies we control. These are scored the same way for old and new pages:

| Proxy | Meaning |
|---|---|
| **Decision coverage** | Does the page answer the 5 deciding questions, and how early? |
| **Traceability** | % of claims with a valid source (target: 100 %); count of unsupported claims (target: 0) |
| **One next step** | Number of primary CTAs (target: 1) |
| **Plain German** | Readability score, Du, glossary compliance |
| **Consistency** | Same facts across hub, model page and variants |
| **SEO health** | Indexable, title/meta/H1, schema matches visible text, not a near-duplicate |

### The 5 deciding questions (page blueprint backbone)
Evidence: IU's own FAQs (NC, ohne Abitur, Dauer, Ort) plus public question data. Re-check in Phase 1.
1. **Can I get in?** admission, without Abitur, NC
2. **Can I afford it?** price per model, funding, trial month, dual = partner pays
3. **Can I manage it alongside my life?** time models, duration, flexibility, exams
4. **Is it recognised?** state recognition, accreditation, professional title (e.g. Sozialarbeiter:in)
5. **Where does it lead?** careers, specialisations, next degree

---

## 3. Architecture

![System](system.png)

### 3.1 Three layers of knowledge (the core idea)
```
SOURCES  →  FACTS  →  PAGES
(snapshots,   (value + exact quote    (only use facts,
 tiered)       + source id)            every claim → fact id)
```
- One source feeds many facts; one fact feeds many pages and variants.
- If a source changes (hash differs), every fact and page that uses it gets flagged `needs_update`.

### 3.2 Source registry and reliability tiers (enforced in code)
| Tier | Examples | Allowed for |
|---|---|---|
| 1 IU's own pages | iu.de | **IU's own offer only** (fields with `authority: iu`: price, duration, study models, admission rules, start dates, exams) |
| 2 Independent official | Akkreditierungsrat, ZFU, BAföG.de, Bundesagentur für Arbeit (BERUFENET, Entgeltatlas), KMK, Hochschulkompass | **Outside-world claims** (`authority: external`: state recognition, accreditation, career fields, BAföG), and only the fields listed for that host in `independent_fields` |
| 3 Research | Peer-reviewed studies (optionally screened with scite for retractions or contrasting citations) | Only when a claim needs it |
| ✗ Blocked | Blogs, forums, portals, social media, competitors, AI-generated text | Never |

Fact rule (the user, 2026-12-02): IU's own pages never prove an outside-world claim; with no independent source listed for that field, the field is a gap and stays off the page. No source list on the page: the proof lives in the fact report and the decision log. When sources conflict, the order is `conflict_page_order` in `config/fact_fields.yaml` (independent, programme, IU-wide, external).

Rule: an **allowlist in `config/sources.yaml`** decides the tier. An agent may *suggest* a tier for an unknown domain, but unknown means blocked until a human adds it.

**Page kind (Stefan, 2026-12-02).** Besides the tier, the kind of iu.de page matters. Programme and study-model facts about IU's offer (price, duration, ECTS, degree…) come only from the programme's own pages. IU-wide rules (NC, Probemonat, funding, study start, exam format, admission) may come from the programme's pages or from IU-wide pages. Accreditation and state recognition are outside-world claims: they need an independent source (tier 2), never an iu.de page. The list lives in `config/fact_fields.yaml` (`rules.both_page_kinds`). Study models come from a fixed list in the same file; the extractor cannot invent a model name.

### 3.3 Deterministic vs. agent steps
| Step | Type | Why |
|---|---|---|
| Fetch + snapshot sources | Code | Repeatable |
| Tier/allowlist check | Code | Policy, not judgement |
| Extract facts | **Agent** (structured output) + code validation | Pages are messy |
| Quote exists verbatim in snapshot | Code | Backbone of "never invent" |
| Conflict detection between sources | Code (+ agent to explain) | Same field, different values |
| Write page | **Agent** | Language |
| Numbers/dates in text exist in the Fact DB | Code | Catches most inventions |
| Every claim has a fact id | Code | Structural |
| Du not Sie, banned phrases, glossary terms | Code | Word lists |
| Exactly one primary CTA | Code | Count in HTML |
| Readability | Code (German formula, e.g. Wiener Sachtextformel / Flesch-Amstad) | Proxy only |
| SEO basics, schema = visible text, near-duplicate | Code | Deterministic |
| Claim actually supported by its fact | **Agent judge** (separate model/context) with evidence | Needs judgement; weakest link |
| Answers the 5 deciding questions | **Agent judge** + code (section presence) | Judgement |
| No pressure tactics in variants | Code word list + agent judge | Both |
| Revise after failures | **Agent** | Language |
| Image fit / no implied claims | **Agent with vision** | Judgement |

### 3.4 Checks → gates vs. scores
- **Hard gates** (all must pass, never averaged): quote in source · numbers in Fact DB · every claim has a fact id · no blocked source · Du · one primary CTA · core facts identical across variants · no pressure words.
- **Quality score (0–100, weight 0.7):** claim support (judge), decision coverage, readability, glossary.
- **SEO score (0–100, weight 0.3):** title/meta/H1, internal links, schema = visible text, not a near-duplicate, indexable.
- **Pass** = all gates pass AND weighted score ≥ `target_score` (config, start at 80).
- **Loop:** on fail → reviser gets the structured failure report → rewrite → re-check. Max `max_rounds` (config, start at 3), then escalate to a human.

### 3.5 Human in the loop: exceptions only
The pipeline decides on its own (the user, 2026-12-02; this replaces the earlier review queue for high-risk facts and the 1-in-20 audit sample). For every fact, keyword, release, variant and A/B winner it accepts, trims, rejects or records a gap, using coded gates (source tier, exact quote, conflicts, the fact rule in §3.6). Each decision goes to the decision log (`data/decisions/<slug>.jsonl`, `docs/decision_log.md`) with a plain-words reason and its evidence. High-risk fields (price, admission, recognition, duration) get no human queue. They pass stricter coded gates; a top fact that fails them becomes a gap, never a guess.

**Goes to the user (exceptions only):** a top fact is missing, a conflict the rules can't settle, a hard check that still fails after `max_rounds`, a step that failed or isn't built, the keyword spend cap, a paid lookup to approve, out-of-date data, and **Publish** for a released page or refreshed version. The full list is `EXCEPTION_KINDS` in `pipeline/decisions.py`. The user can overrule any logged decision; an overrule is stored with its reason and classified as **fact / rule / check / page-specific**. Repeated overrules should become new rules or checks, so the exceptions shrink over time.

**Publish is local only** (the user, 2026-12-02: no CMS is connected). The button marks a version as the live one inside the Workbench (the copy in `data/pages/<slug>/`, served by the local preview and used by the A/B tests). The old version is archived and the click is logged. Nothing is sent to iu.de or any CMS. Every "publish" in this file means this.

**Rule-improvement loop** (decided by Stefan 2026-12-01). Word lists and thresholds in `config/text_rules.yaml` improve from what the checks find:
1. **Log every hit:** phrase, page, surrounding sentence → `data/check_log.jsonl`.
2. **Find mistakes both ways:** a hit overruled by a human or the judge = false alarm → proposal to remove/narrow; a problem the judge or page-reviewer finds that no list caught = miss → proposal to add.
3. **Report after every run:** which rules fired, how often they were overruled, proposed changes.
4. **The user approves** each change before it reaches the config; the change log records who decided what and why.
5. **Every approved change gets a test:** the real sentence becomes a planted error or a known-good case, so a fixed mistake cannot return unnoticed.

### 3.6 New programme with no public source
Core facts about IU's own offer (price, duration, modules, admission, start dates, exams) are **decisions IU makes**; no AI can find them. Input is a **programme brief** (`briefs/<slug>.yaml`, ~10 fields) treated as a tier-1 internal source, **for IU's own offer only** (the user's fact rule, 2026-12-02). Claims about the outside world (state recognition, accreditation, career fields, BAföG) can't come from a brief or from IU's pages. They need an independent official source (e.g. ZFU, Akkreditierungsrat, BERUFENET, BAföG.de); with none, they stay a gap and don't appear on the page. The system reuses IU-wide facts about the offer (trial month, exam format), adds tier-2 context (job market) from independent sources, and outputs a **gap list** for missing facts instead of inventing them. The facts count as complete when every field in `config/fact_fields.yaml` that applies to the programme's degree (field `degrees`; unknown degree = all fields) is a fact or a listed gap.

---

## 4. The workbench (local web app)

One local app, three actions, one pipeline underneath.

| Screen / action | Input | Output |
|---|---|---|
| **Pages list** | — | All pages with state (what waits for the user, ready to publish, needs update), scores, last run |
| **Create** | Programme slug + source URLs, or a programme brief | New page + variants; the pipeline decides and logs; exceptions go to the user (§3.5) |
| **Review** | Any URL (also current iu.de pages) | Audit report: facts found, sources, gates, scores, issues. **No rewrite.** |
| **Fix / Improve** | URL or page + optional instruction ("too long", "lead with admission") | Rewritten page through all checks; the same automatic decisions and exceptions |
| **Exceptions and decision log** | — | Only what needs the user (§3.5): open exceptions and pages ready to publish, plus every logged decision with its reason. Side-by-side: page · claim → fact → source quote · check results · diff vs. previous/old page. The user resolves an exception or overrules a decision with a reason (classified fact/rule/check/page-specific), or clicks **Publish** (local only, §3.5) |
| **Compare** | Old IU page vs. new page | Both scored on the same proxies (§2) |

Click any sentence to see its fact id, value, source URL and quote. This is the demo moment.

---

## 5. Personalisation

### 5.1 Principle
The AI **chooses, orders and phrases from verified blocks**. It never invents facts. Core facts are identical in every variant (hard gate). The **default page** is complete and the strongest version, because most visitors are anonymous or decline consent.

### 5.2 Four mechanisms (build A and B; C and D if time allows)
| | Mechanism | Signal | What changes | Data/consent |
|---|---|---|---|---|
| **A** | **Intent from entry** | UTM/campaign or search term (e.g. "ohne Abitur", "berufsbegleitend"), simulated via URL param | Order of the 5 deciding-question blocks, hero framing, FAQ selection | Contextual, no personal data |
| **B** | **Visitor shapes the page** | "Was ist Dir wichtig?" chips: Vollzeit-Job · kein Abitur · Budget · Quereinstieg · Karrierewechsel | Same as A, chosen by the visitor | None needed, fully transparent |
| **C** | **Decision helper** | Visitor enters hours per week | Fitting time model, months, cost, **calculated from facts** | None |
| **D** | **Fact-grounded Q&A** | Visitor's own question | Answer **only** from the Fact DB, source shown, "I don't know" otherwise; unanswered questions are logged as content gaps | None |

**Stage → one CTA:** exploring → brochure · comparing (returning) → advisor / compare programmes · deciding (known lead, simulated) → application.

### 5.3 How it's assembled
- Each block (per deciding question, per programme, per study model) is written and checked once.
- A **variant config** (`variants/<programme>.yaml`) maps intent → block order + hero + CTA.
- The renderer assembles from blocks. A combination check re-runs the gates (one CTA, same core facts).
- Optional: the intent classifier can be rules (default) or a decision model such as TypeSafe Jev (typed decision + confidence). Low confidence → default page.

### 5.4 Never
Different prices per person · fake urgency or scarcity · claims about the person · hiding facts · runtime free-text generation without checks.

### 5.5 Demo scope
**Soziale Arbeit** (strong angles: Quereinstieg, ohne Abitur, berufsbegleitend, dual with state recognition): default + 3 intent variants + the chips (B) + the decision helper (C) if time allows.

---

## 6. Experiment design, tracking and learning loop (run in the case)

> Changed 2026-12-01 by Stefan: A/B tests are **run**, and learnings feed back into the user flow. A clear winner is **promoted to live by the pipeline** (the user chose "Auto-promote winners", 2026-12-02), using the fixed statistical rule, and logged with why; the user can overrule afterwards. Other new versions still wait for the user's Publish click (local only, §3.5). **For the case, everything runs locally with simulated visitors** and our own simple tracking; no external host or tracking service. Real hosting/tracking (e.g. a static host + PostHog EU) is a later swap behind the same interface. Draft: `docs/proposal_handover_update_tracking.md`.

### 6.1 Local test pages, own tracking, simulated visitors
- **Hosting:** pages are served locally (one command). Every page carries `noindex` and a banner "Fallstudie – nicht die offizielle IU-Seite", so a later real deploy needs no change.
- **Tracking:** our own small tracker: a tiny script in the page sends events to a local endpoint, which appends them to `data/tracking/events.jsonl`. No cookies, no personal data. Events: page view, scroll depth, deciding-question section reached, CTA click, entry intent, variant.
- **Simulated visitors:** a simulator sends visits through the same tracker. Visitor types (intents) and their behaviour are **assumptions in config** (`config/simulation.yaml`), listed in `docs/assumptions.md`, with a fixed random seed so results are reproducible. Every simulated event is marked `simulated: true`, and every report says so on top. Simulated results show that the loop works; they prove nothing about real visitors.
- **Control:** our copy of today's iu.de page vs. the new page; later variants vs. the default.
- **CTAs:** tracked as clicks, lead to a "Danke – das ist eine Fallstudie" page. No form collects names or emails (principle 5).

### 6.2 Learning loop (a clear winner auto-promotes; the user can overrule)
1. **Measure** per page and per intent.
2. **Learn:** weekly report names weak spots.
3. **Propose:** agent suggests a new flow (block order, hero, CTA) from already-verified blocks only → `variants/*.yaml`. Never new facts.
4. **Check:** all gates re-run (one CTA, same core facts, no pressure words). The loop may never learn pressure tactics, even if they get more clicks.
5. **Test:** A/B vs. the current winner. Minimum sample size fixed before the test starts.
6. **Promote:** a fixed statistical rule picks the winner; a clear winner is promoted to live (local, §3.5) by the pipeline and logged with its data and why. The user can overrule afterwards in the workbench. No automatic bandit.
7. **Log:** every change with its data, decision and result in `data/experiments/`.

### 6.3 Test design
1. **Test 1:** new default page vs. current page, 50/50. Primary metric: qualified sign-up rate (lead → enrolment once known). Guardrails: bounce, advisor load, unsubscribe/complaint rate.
2. **Test 2+:** each intent variant vs. the default **within its own traffic** (e.g. only "ohne Abitur" ad traffic), never 5-way splits across all traffic.
3. Decide metric, guardrails, minimum detectable effect and duration **before** starting; duration comes from the baseline traffic and conversion IU provides.
4. No automatic bandit: a fixed rule decides, and a clear winner auto-promotes to live, logged; the user can overrule (decided 2026-12-01; auto-promote 2026-12-02). Only winners from **real** visitors auto-promote; a winner from simulated visitors is logged as would_promote and waits for the user's Publish (local only).

Write this as `docs/experiment_plan.md`; fill in real numbers from our own tracking as they come in.

---

## 7. Images

- **Demo:** reuse the images on the current iu.de pages. Store each like a source: original URL, page it came from, alt text, and `rights: unconfirmed`. The readme must state that rights need confirming before any real use.
- **Built but off by default:** `images.generate: false` in config. Provider interface for an image API (e.g. Adobe Firefly, OpenAI, Google, FLUX). Flow: image brief (agent, from page content) → generate → **vision check** (no text/logos, no implied campus/lab/real person, fits the brief) → human approval → AI label + IPTC "AI-generated" metadata + alt text.
- Personalise text, not people. Keep images neutral across variants.

---

## 8. Tech choices (keep it simple)

| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.11+ | Simple, well supported |
| LLM | Claude Code headless (`claude -p`, `pipeline/llm.py`) on the owner's Claude Code login, no API key (Stefan, 2026-12-02); models configurable per agent in `config/models.yaml` | Swap without code changes; reproducing needs Claude Code installed and logged in |
| Structured output | JSON schemas + Pydantic validation; reject and retry on invalid output | Agents return data, not prose |
| Grounded writing | Claude's citations feature where useful, plus our own fact ids | Traceability by construction |
| Fetching | `httpx` + `trafilatura`/BeautifulSoup; Playwright (pre-installed) if content is rendered by JS (e.g. collapsed FAQ answers) | Robust snapshots |
| Storage | Plain files in the repo (JSON/YAML/HTML) | Git-diffable, no database to set up |
| Page rendering | Jinja2 templates → static HTML | Plain pages are fine per the brief |
| Workbench UI | Streamlit (or FastAPI + simple HTML if Streamlit gets in the way) | Fastest to build and run locally |
| Tests | pytest, including a **planted-errors suite** | Proves the checks work |
| Secrets | None for model calls (Claude Code login). `.env` only for future outside tools (e.g. keyword data); `.env.example` committed | Shareable |
| CMS | **None now.** `publishers/` interface with a `LocalPublisher`; Storyblok adapter later | Keeps the core independent |
| Hosting | Local only for the case; static host (e.g. Cloudflare Pages) later as a second publisher | No setup, swap later |
| Tracking + A/B | Own local tracker → `data/tracking/events.jsonl`, simulated visitors with fixed seed; PostHog EU later | No external service, reproducible |
| Reproducibility | Docker + one command (`make all`); CI runs `pytest` on every change | Anyone can rerun it |

### Repository layout
```
iu-page-workbench/
├── README.md
├── AGENTS.md / CLAUDE.md        # short; point to docs/principles.md
├── .env.example
├── requirements.txt
├── config/
│   ├── settings.yaml            # target_score, max_rounds, weights, feature flags
│   ├── programmes.yaml          # one entry per programme: slug, name, degree, hub URL (models discovered)
│   ├── models.yaml              # model per agent
│   └── sources.yaml             # allowlist + tiers
├── docs/
│   ├── principles.md            # IU principles + our rules (single source of truth)
│   ├── style_guide.md           # Du, plain German, examples, banned phrases
│   ├── glossary.yaml            # preferred terms, explanations, forbidden terms
│   ├── page_blueprint.md        # 5 deciding questions, sections, one CTA
│   ├── seo_rules.md             # from Google Search Essentials etc., with "last checked" dates
│   ├── verification_rubric.md   # supported / partly / unsupported; which sentences need facts
│   ├── experiment_plan.md
│   ├── assumptions.md           # assumption · why · how to test · what changes if wrong
│   ├── system.png, user_flow.png
├── prompts/                     # one file per agent, versioned
│   ├── extractor.md  writer.md  reviser.md  judge.md  image_brief.md
├── pipeline/
│   ├── fetch.py  extract.py  facts.py  write.py  render.py  run.py
│   ├── checks/  gates.py  quality.py  seo.py  personalisation.py
│   ├── personalise/  variants.py  assemble.py  intent.py
│   ├── images/  reuse.py  generate.py (off)  vision_check.py
│   └── publishers/  base.py  local.py
├── app/                         # workbench UI
├── data/
│   ├── sources/<id>/            # snapshot.html, text.txt, meta.json (url, date, hash, tier)
│   ├── facts/<programme>.json
│   ├── pages/<programme>/       # default.html, variants/*.html, page.json (claims→fact ids), report.json
│   ├── reviews/                 # decisions + classification
│   └── baseline/                # scored current iu.de pages
├── briefs/                      # programme briefs for new programmes
├── tests/  planted_errors/
└── transcripts/                 # session logs + README index
```

### Core data shapes (start here, refine as needed)
```json
// source
{"id":"src_iu_psy_fs","url":"https://www.iu.de/bachelor/psychologie/fernstudium/","fetched_at":"2026-12-02","hash":"…","tier":1,"type":"official_programme_page"}
// fact
{"id":"f_psy_fs_ects","programme":"psychologie","model":"fernstudium","field":"ects","value":"180","quote":"180 ECTS-Punkte","source_id":"src_iu_psy_fs","risk":"high","status":"auto_accepted|needs_review|approved|conflict"}
// claim on a page
{"sentence_id":"s12","text":"Dein Bachelor umfasst 180 ECTS.","fact_ids":["f_psy_fs_ects"],"type":"fact|framing"}
```

---

## 9. Commands (target)
```
python -m pipeline.run fetch   --programme psychologie
python -m pipeline.run create  --programme psychologie
python -m pipeline.run review  --url https://www.iu.de/bachelor/psychologie/
python -m pipeline.run fix     --page psychologie --instruction "lead with admission"
python -m pipeline.run all                     # five programmes end to end
streamlit run app/main.py                       # workbench
pytest                                          # incl. planted-errors suite
```

---

## 10. Build phases (one per session; stop and show the human at each "Done when")

> **Focus (Stefan, 2026-12-01): core first.** The brief's main deliverable is the pipeline and the five pages it produced. Workbench v2 is frozen. Next: Phase 2 (facts) → Phase 3 (remaining checks) → Phases 4–5 (one command produces all five pages) → Phase 6 (personalisation on one programme) → readme. Tracking/A-B (Phases 7–8), the continuous keyword loop and automation (Phase 10) become "what I'd do next as owner" unless time remains.

**Phase 0: Setup**
Repo skeleton, config files, `docs/principles.md`, `.env.example`, `transcripts/README.md` index.
*Done when:* repo runs `pytest` (empty) and the README explains setup.

**Phase 1: Sources and baseline**
For every programme in `config/programmes.yaml`, fetch the hub page, discover its study-model pages from the links, and snapshot them all (use Playwright if FAQ answers need rendering). Write `data/sources/`. Re-verify §1 findings and update `docs/assumptions.md`.
*Done when:* every snapshot has url/date/hash/tier; a short findings note lists what's confirmed or wrong in §1.

**Workbench v1** (moved earlier by Stefan on 2026-12-01, so he can follow and review each phase; it grows with every phase, Phase 9 completes it)
Streamlit app over plain files: Overview (phase status, last fetch and test run), Sources (all snapshots, status, text, meta), **full page preview** of any snapshot (later: our pages) with check hits highlighted, Checks (run the text checks on any page), Gaps (filled from Phase 2), Docs. Review: approve/reject + comment classified fact/rule/check/page-specific → `data/reviews/decisions.jsonl` (feeds §3.5; since 2026-12-02 the decision log is `data/decisions/<slug>.jsonl`). Buttons: Run fetch (asks before overwriting) and Run tests, with live log.
*Done when:* Stefan can open the app, see all snapshots and a full preview of each, run the checks and see hits highlighted, store a classified review decision, and run fetch/tests from the UI.

**Workbench v2** (Stefan, 2026-12-01: organise the workbench around his job — building a page — not around files)
The page journey (steps live in `config/workflow.yaml`; each lights up as its phase lands):
1. Find a page or define a new one · 2. Research (existing page + facts out there) · 3. Collect, rank and analyse facts with agents · 4. SEO, keywords, search volume · 5. Write and design the page with facts embedded · 6. Variants per entry point · 7. Interactive / personalisation · 8. Tracking that feeds improvements.
Screens: **Pages** (one row per page, progress across the 8 steps, "+ New page") · **Page workspace** (steps with Run/Re-run, preview of *our* page with the **checks shown on the page**: marks on each hit with check + rule on hover, a check bar for page-level checks, hard paragraphs underlined; today's iu.de page as a "before" tab) · **Rules & knowledge** (all checks and their rules; edit style guide, glossary, word lists, keyword brief, page blueprint, SEO rules, facts DB — every edit needs a reason, is logged, and a word-list change takes an example sentence that becomes a test; pattern view across pages) · System (tests, fetch, logs) kept small.
**Keyword research is continuous, aimed at conversion** (Stefan, 2026-12-01): step 4 is a loop, not a one-off. Each run (on demand now, scheduled in Phase 10) suggests keywords per page from public sources — today IU's own pages (FAQ questions, headings, programme × study model), later Google Trends / Search Console / a paid API — each with the source it came from; new suggestions since the last run are flagged; the pipeline picks each keyword and logs its reason (§3.5), and the user can overrule; a paid search-volume lookup needs the user's approval (`spend_approval` exception). From Phase 7–8 every keyword/entry intent gets its conversion signal from tracking (CTA rate per entry intent), so the list is ranked by what converts, and weak keywords are proposed for removal.
Defaults (Stefan, "build it"): one page per programme; keywords = keyword brief per programme in `config/keywords.yaml` (filled by IU, never invented) checked on the page; search volume needs a data source (Google Trends / Keyword Planner / paid API) — decided later.
*Done when:* Stefan can pick a page, see its progress over the 8 steps, run the built steps, see checks on the page preview, and edit the rule files and facts with logged reasons.

**Phase 2: Facts**
Extractor agent → `data/facts/*.json`. Gates: quote-in-source, schema, allowlist. Conflict detection. Automatic decisions with logged reasons, exceptions to the user, per §3.5.
*Done when:* one programme's facts are complete, every fact's quote is found verbatim, and conflicts are listed. "Complete" (confirmed by the user 2026-12-02) = every field in `config/fact_fields.yaml` that applies to the programme's degree (field `degrees`; unknown degree = all fields) is a fact or a listed gap (the user, "fields per degree", 2026-12-02), and all fact exceptions are resolved by the user or accepted as gaps.

**Phase 3: Checks first** (before writing)
Implement all gates and scores. Build the **planted-errors suite** (invented price, quote not in source, "Sie", second CTA, blocked source, urgency phrase, variant with a different fact, unsupported claim). Run **Review** mode on the current iu.de pages → `data/baseline/`.
Every check hit is logged to `data/check_log.jsonl` (§3.5 rule-improvement loop).
*Done when:* every planted error is caught, known-good content passes, the baseline report for five current pages exists, and check hits are logged.

**Phase 4: Write and loop (thin slice: ONE programme)**
Writer → checks → reviser loop → page.json with claims → fact ids → render default HTML.
*Done when:* one programme passes all gates and the target score, and every sentence is traceable to a quote.

**Phase 5: Scale to five and compare**
Run all five. Compare old vs. new on the §2 proxies.
*Done when:* five pages are produced by one command, plus a comparison table, AND a sixth programme (e.g. a Master) runs end to end by only adding it to `config/programmes.yaml`, with no code changes.

**Phase 6: Personalisation (Soziale Arbeit)**
Blocks, variant config, intent via URL param (A), chips (B), decision helper (C, stretch), Q&A (D, stretch). Combination gates.
*Done when:* default + 3 variants render, core facts are identical, one CTA per variant, and reasoning is written in `docs/personalisation.md`.

**Phase 7: Local serving, tracking and visitor simulator** (§6.1; can start on a dummy page after Phase 3, in parallel with Phases 4–6)
Local server, banner, `noindex`, own tracker → `events.jsonl`, thank-you page, control page (copy of today's page), visitor simulator driven by `config/simulation.yaml`.
*Done when:* pages run locally, every listed event lands in `events.jsonl`, simulated events are marked as simulated, the same seed gives the same events, and no personal data is collected.

**Phase 8: A/B tests and learning loop** (§6.2)
Experiment config with sample size fixed upfront, A/B split, report, flow proposals from verified blocks, gates re-run, change log in `data/experiments/`.
*Done when:* one A/B test runs on simulated visitors, the report is generated automatically (marked "simulated"), and one proposed flow change has passed the gates and waits for its A/B test (a clear winner then auto-promotes, §6.2).

**Phase 9: Workbench UI**
Pages list with states, Create / Review / Fix, exceptions and decision log with claim→source click-through, overrule with a classified reason (including an auto-promoted winner), Publish (local only) for released pages, approval of proposed rule/word-list changes (§3.5), experiment log.
*Done when:* a full loop works in the UI (create → exception → overrule with a reason → fix → mark live (Publish, local only)), and an auto-promoted winner can be overruled there.

**Phase 10: Automation and reproducibility**
Scheduled re-fetch → source hash changes → `needs_update` → regenerate → gates → a new version waits for the user's Publish click (local only). After every run, the rule-improvement report (§3.5) proposes list changes for the user's approval. Docker + one command. CI runs `pytest` on every change.
*Done when:* a changed source flows through to an updated version ready to publish without manual steps, and a fresh clone runs end to end with one command.

**Phase 11: Images, readme, presentation material**
Image reuse with provenance; generation stub behind flag; vision check. README (setup, run, what each step does, limits). Export the session log index. Note total time spent.
*Done when:* someone else can clone, add a key, and reproduce the five pages.

---

## 11. Working rules for Claude Code
- **Never fill a missing fact.** Mark it as a gap.
- **Checks before features:** a check you haven't seen fail can't be trusted (planted errors).
- Every rule lives in one place (`docs/` or `config/`), and code checks are the source of truth when both exist.
- Small commits with clear messages; log each session in `transcripts/` (date, goal, what the agent did, what was corrected, open issues).
- When unsure about a product decision, ask Stefan. Don't decide silently.
- Keep the UI plain. Polish is explicitly not valued.

---

## 12. Open decisions (waiting on IU answers; see `Fragen_an_Fabian.md`)
- Page level: hub, model page, or a merged programme page? **Default assumption: one merged page per programme** that shows the deciding facts for each available study model.
- Success metric and baseline (CTR, sign-ups, lead → enrolment) and benchmark pages
- Main entry channels and landing pages per channel
- Image rights for reusing current IU images

**Open with Stefan (2026-12-01):**
- Phase 1: may `www.iu.de` go into tier 1 in `config/sources.yaml` now?
- Phase 1: snapshot IU-wide pages too (admission without Abitur, trial month, prices, recognition, FAQ)?
- ~~Where do visitors come from?~~ Decided 2026-12-01: simulated, local (§6.1).

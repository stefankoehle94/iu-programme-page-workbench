# Fact model (Phase A, 2026-12-03; Q1–Q5 decided by the user)

Status: **research and written rules only, no code yet.** Owner: IU · 2 Fact checking.
Approved scope: the user's "Yes, start Phase A" (relayed by Control, 2026-12-03).

The user's words, the reason for this page:
> "the facts should not just be a DB of facts it needs to be clear what clear statement, where
> does it come from, where is it used, external information like what jobs can I do with this
> programme or how future proof is it should not come from IU, I dont need every single sentence
> cross referenced with what the IU has on other pages, we should be using clear convincing
> proven facts and data from reputable sources to allow the students to make the decision to
> study at IU. this principle should also live in the style guide"

---

## 1. What a fact is

A fact is **one clear statement**: a short German sentence the overview page can use as it is,
plus the proof behind it. It is not a quote dump and not a list of everything a page says.

| Part | What it holds | Example |
|---|---|---|
| `statement` | One short German sentence, Du-free and neutral, max ~15 words. The writer may rephrase it for flow, but not add to it. | "Das Fernstudium dauert in Vollzeit 36 Monate." |
| `value` | The bare value, typed: number + unit, yes/no, date, or a short name. Used by checks and the fact box. | `{amount: 36, unit: "Monate", model: "Fernstudium Vollzeit"}` |
| `field` | Which question it answers (config/fact_fields.yaml key). | `duration` |
| `authority` | `iu` (IU's own offer) or `external` (an official public body), the names already used in config/fact_fields.yaml. Decides which sources may prove it. | `iu` |
| `source` | ONE source: `url`, `publisher`, `title`, `retrieved_at`, `data_as_of` (date or year the data stands for), `licence`, and the `quote` (word for word) that proves the statement. | publisher "IU Internationale Hochschule", data_as_of 2026-12-03 |
| `scope` | Programme, or one study model. | `Fernstudium Vollzeit` |
| `used_in` | The overview sections that show it (hero, content, admission, cost, time_model, recognition, career, faq). Set by the blueprint, not by the extractor. | `[time_model, hero]` |
| `status` + `reason` | accepted / rejected / gap, with the logged reason (as today). | |
| `valid_until` | When it must be re-checked (as today: pages 24 h, volumes 30 d). | |

Rules:
- **One statement, one source.** A fact never needs a second IU page to agree with it.
- **IU proves only IU's offer** (price, duration, models, admission rules, start dates, exams,
  content). **Outside-world claims come only from an official public source** (section 3).
  IU text about jobs, salaries, demand, recognition or "future-proof" is never proof, even when
  it is true. This stays as decided on 2026-12-02 and is now the core rule.
- **Only facts a section needs** (section 4). A field with no convincing fact is a gap and is
  left off the page, never filled with a weaker sentence.
- **Numbers carry their basis.** An external number names who measured it and for when
  ("Median der Vollzeitbeschäftigten im Beruf …, Stand 2025"). Without `data_as_of` it is
  rejected.
- **Derived facts** (e.g. total cost = monthly price × months) are made only by code from two
  accepted facts, and keep both as their source. The writer never calculates.

## 2. What is dropped, and what replaces it

Dropped (today's behaviour):
- Reading every IU page of a programme (hub, all models, all variants, IU-wide pages) and
  comparing every proposal with every other one ("cross-reference every sentence").
- Conflict checks between IU pages that say the same thing in other words, and the promo price
  comparison across page layers as a general mechanism.
- Facts that no overview section uses (single modules, IU's role texts, long option lists).

Proposed replacement (my design, for the user to approve):
1. **One owner page per IU fact.** The blueprint says where each IU field is read:
   - programme facts (degree, content, specialisations, admission) → the programme hub page;
   - model facts (price, duration, ECTS, trial month) → the model page, or one variant page
     of that model when the model page shows only "ab" values (already built, 2026-12-02);
   - IU-wide rules (exams, start dates, admission without Abitur) → the one IU-wide page
     listed for that field.
   This narrows today's `both_page_kinds` rule (Handover §3.2: NC, trial month, funding, start,
   exam format, admission may come from programme OR IU-wide pages) to one named page each.
2. **Conflicts only where they matter:** the owner page vs the programme brief or the user's
   own input. A different wording on another IU page is not looked for.
3. **Freshness instead of cross-checks:** when the owner page's hash changes, its facts are
   re-read and re-checked (the refresh loop already does this).
4. **The page keeps its proof link:** every sentence on the page still cites the fact it uses
   (check `claims_cited`). That is "where is it used", seen from the page.

Kept: the quote must stand word for word on the source; marketing words are rejected;
gaps stay gaps; every decision is logged with its reason; the brief source.

Decided by the user (2026-12-03, answered in the Control window, relayed by Control):
- **Q1 Naming the source on the page: "Name it in the sentence".** The publisher is credited
  inside the sentence ("laut Entgeltatlas der Bundesagentur für Arbeit, Stand 2025"). Still no
  source list and no footnotes. This meets the credit the Destatis (dl-de/by-2-0) and BA
  statistics licences require.
- **Q2 Salary figures: "Yes, framed as market median".** Only when BERUFENET names the
  occupation for the study subject, and always as "Median aller Vollzeitbeschäftigten im Beruf
  X", never as what an IU graduate earns.
- **Q3 ZFU: hand-saved only** (zfu.de blocks named AI crawlers), like
  antrag.akkreditierungsrat.de.
- **Q4 New hosts: "Yes, all four".** Statistik der BA (Engpassanalyse), IAB, BIBB and Destatis
  may prove external career/job-market facts. Which field each host proves goes into
  config/sources.yaml `independent_fields` in Phase B.
- **Q5 Fact count: ~28–32 per programme** is right. **Changed 2026-12-03 (Phase B): "Lower target to ~24–28"**, because one statement per field reaches at most 27 (Bachelor) / 26 (Master). The value is the statement; the writer makes the sentences ("No, value is enough").

## 3. Sources for external claims

Checked on 2026-12-03: robots.txt fetched with a generic client name; licence from the
publisher's own terms where found. "Allowed hosts" = already listed in config/sources.yaml
tier 2 (2026-12-02). New hosts need the user's OK before config changes (Handover: widening
which host proves which field is the user's call).

| Source (publisher) | Host | Can prove | robots.txt (2026-12-03) | Licence / terms of use | In config today |
|---|---|---|---|---|---|
| BERUFENET (Bundesagentur für Arbeit) | web.arbeitsagentur.de | Typical occupations and fields for a study subject; next degree; tasks of an occupation | allows all | BA content: may be passed on with source credit, unchanged; own calculations must be marked as such | yes: career_fields, next_degree |
| Entgeltatlas (Bundesagentur für Arbeit) | web.arbeitsagentur.de/entgeltatlas | Median gross monthly pay of full-time employees per occupation (KldB), by region, age, gender | allows all (app needs the browser renderer) | as above; "© Statistik der Bundesagentur für Arbeit"; median only, min. 1,000 cases | host yes, field no (Q2) |
| Statistik der BA: Engpassanalyse, Arbeitsmarkt nach Berufen | statistik.arbeitsagentur.de | Shortage of skilled workers per occupation; job openings; unemployment per occupation | no robots.txt (404 = no rule) | official statistics data "may be used without restriction"; credit "© Statistik der Bundesagentur für Arbeit" | no (new host) |
| IAB Job-Futuromat / Substituierbarkeitspotenzial (Institut für Arbeitsmarkt- und Berufsforschung) | job-futuromat.iab.de, iab.de | Share of an occupation's core tasks that technology can already do ("future-proof" angle). IAB: **not a forecast**; must be framed so | iab.de: allows pages, blocks search URLs; job-futuromat: no robots.txt | copyright IAB; cite the IAB-Kurzbericht and access date; licence for reuse not found → quote + credit only | no (new host) |
| BIBB-IAB Qualifikations- und Berufsprojektionen (QuBe) (Bundesinstitut für Berufsbildung) | www.bibb.de | Projected demand per occupation field up to ~2040 | allows all | not checked yet → quote + credit only until checked | no (new host) |
| Destatis (Statistisches Bundesamt) | www.destatis.de, genesis.destatis.de | Students and graduates per subject; earnings statistics | allows pages (blocks /SiteGlobals/); GENESIS: no robots.txt | **dl-de/by-2-0** (open; credit + retrieval date + licence code) | no (new host) |
| Akkreditierungsrat (Stiftung Akkreditierungsrat) | akkreditierungsrat.de; antrag.akkreditierungsrat.de | Programme accreditation | main site allows; the database host blocks robots → hand-saved only | not checked → quote + credit only | yes: accreditation (hand-saved) |
| Wissenschaftsrat | www.wissenschaftsrat.de | Institutional accreditation of the university | allows pages | not checked → quote + credit only | yes: accreditation |
| Hochschulkompass (HRK) | www.hochschulkompass.de | State recognition of the university; programme listed | robots.txt answers 503 (unreachable) → no automatic fetch until it answers | not checked | yes: state_recognition |
| ZFU (Staatliche Zentralstelle für Fernunterricht) | zfu.de | Distance-learning approval | allows all, blocks named AI crawlers → hand-saved only (Q3) | not checked | host yes, no field |
| KMK (Bildungsministerkonferenz) | www.kmk.org | Legal basis for study without Abitur; degree levels | allows all | not checked → quote + credit only | yes: next_degree, state_recognition, admission_legal_basis |
| BAföG.de (Bundesministerium für Bildung) | www.bafög.de | Whether and how BAföG applies (e.g. to part-time or distance study) | allows pages (blocks /services/) | not checked → quote + credit only | yes: public_funding |

"New host" rows are approved (Q4, 2026-12-03); they enter config in Phase B. "Quote + credit only" is my interim proposal for sources
whose reuse licence I could not find: show a short quote or one number with the publisher
named, never a copied table.

Not a source: IU pages for any of the above; portals, rankings, blogs, forums, press articles,
AI-written text, competitors (as today).

## 4. The facts each overview section needs

3–6 convincing facts per section, in order of weight. **IU** = IU's own page; **ext** = one
official source from section 3. A missing one is a gap. The statements are shapes, not facts.

**Hero (what is it?)** — 3
1. Degree and title (IU): "Du schließt mit dem Bachelor of Arts (B.A.) ab."
2. Study models offered (IU): "Du kannst im Fernstudium oder im Dualen Studium studieren."
3. ECTS and standard duration (IU, per model).

**Was lernst Du? (content)** — 4
1. 3–5 core subject areas of the programme (IU, hub page), as one sentence or a short list.
2. Specialisations offered, by name (IU).
3. Practice element: project, Praxisphase or practice partner (IU, per model).
4. Learning method: online, self-paced, what supports you (IU).

**Kann ich das studieren? (admission)** — 4
1. With Abitur or Fachhochschulreife (IU); Master: the first degree needed.
2. Without Abitur: the route IU offers (IU) **and** its legal basis (ext: KMK).
3. Numerus clausus: yes or no (IU).
4. Start: when you can begin (IU).

**Was kostet das Studium? (cost)** — 4
1. Regular monthly price per study model (IU, labelled "Regulärer Preis pro Monat").
2. Total cost for the standard duration (derived by code from 1 and the duration).
3. Trial month and how to cancel (IU).
4. Funding: employer or practice partner pays (IU) and what BAföG.de says for this study form
   (ext: BAföG.de).

**Passt das Studium in mein Leben? (time model)** — 4
1. Duration per time model (Vollzeit / Teilzeit) (IU).
2. Weekly study time per model, if IU states it (IU).
3. Exam form: online, when (IU).
4. Start dates (IU).

**Ist der Abschluss anerkannt? (recognition)** — 4, all external except one
1. The university is state-recognised (ext: Hochschulkompass / Wissenschaftsrat).
2. The programme is accredited, with date (ext: Akkreditierungsrat).
3. Distance study approved (ext: ZFU, hand-saved page, Q3).
4. ECTS points of the programme (IU, the number only; no claim about what ECTS mean elsewhere).

**Was kannst Du danach machen? (career)** — 5, all external
1. Typical occupations for this study subject (ext: BERUFENET).
2. Median pay in one named occupation, framed as the market median (ext: Entgeltatlas; Q2).
3. Demand: shortage status of that occupation (ext: BA Engpassanalyse).
4. Future-proof angle: share of tasks technology can already do, framed as "no forecast"
   (ext: IAB) or projected demand (ext: BIBB QuBe).
5. Next degree you can take (ext: BERUFENET / KMK).

**FAQ** — no own facts; answers reuse the facts above.
**Dein nächster Schritt** — no own facts.

Total: 28 core facts per programme in this list, up to 32 with the optional ones. Counted as one statement per field, a full programme reaches 27 (Bachelor) / 26 (Master), so the target is ~24–28 (the user, 2026-12-03).

## 5. Text for the style guide (Build pages merges it into docs/style_guide.md; Q1–Q4 decided)

### Facts that help a student decide (principle, the user 2026-12-03)
- Every claim on the page is one clear statement with one proven source.
- IU's own pages prove only IU's offer: price, duration, models, admission, content.
- Jobs, pay, demand, recognition and "future-proof" come only from official public sources
  (e.g. Bundesagentur für Arbeit, IAB, Destatis, Akkreditierungsrat), never from IU.
- Name the publisher and the date inside the sentence ("laut Bundesagentur für Arbeit, Stand
  2025"); no source list, no footnotes. Pay is always the market median of a named job.
- Show fewer, stronger facts. No fact, no sentence: a gap stays off the page.

## 6. Next steps (Phase B, after the user approves all Phase A docs)
1. Q1–Q5 are decided. The older footnote wording in docs/verification_rubric.md (lines 56–57)
   is brought in line with Q1 (Build pages owns that file).
2. Code: add `statement`, `source.publisher`, `source.data_as_of`, `source.licence`, `used_in`
   to the fact record; owner page per field in config; drop cross-page conflict search.
3. Approved hosts (Q4): new source rules for Entgeltatlas, Engpassanalyse, IAB, BIBB QuBe and Destatis (each with
   a planted-error test). The programme → occupation mapping (Q2) is a rule in code for any
   programme, never a per-programme look-up.

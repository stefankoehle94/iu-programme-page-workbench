# 2026-12-03 · Phase B: fact model in code (fact record, owner pages, career sources, fact count)

## Goal
Build docs/fact_model.md with the user's decisions Q1–Q5 (Phase B approved by the user,
relayed by Control: "Yes, start Phase B"). Tests first, one commit per part.

## What was built
- Part 1 `93108e2`: every accepted fact carries `statement`, `source {url, publisher, title,
  retrieved_at, data_as_of, licence, quote}`, `used_in` and `owner`.
  - `used_in` is read from config/build.yaml sections (Build's blueprint).
  - External statements name the publisher inside the sentence (Q1). "Stand" appears only if
    the page gives a date next to the quote.
  - Publishers and licences are listed per host in config/sources.yaml. An external host without
    an entry proves nothing.
  - The old flat keys stay, so the page builder keeps working.
- Part 2 `3fff21a`: `owner_pages` per field replaces `both_page_kinds`.
  - A page outside the list cannot prove the field.
  - Per field and study-model family, only the best owner page present is kept. The others are
    rejected with the reason.
  - Brief and user facts always stay.
  - The same rule runs on rebuilds and on carried-over old facts.
- Part 3 `5883e1c`: 5 new tier-2 hosts (Statistik der BA, IAB ×2, BIBB, Destatis) with
  publisher, licence and field. ZFU is hand-saved only (Q3).
  - New fields: `career_pay`, `career_demand`, `career_future`. Each is a statistic, so it needs
    a "Stand" date.
  - `career_link` (Q2): a job statistic must name a job that a live BERUFENET career_fields
    fact names (whole word). Pay must say "Median".
  - The fetch rules are disabled with a reason, because no per-job address is verified yet.
- Part 4 `2308466`: `fact_count` gives one statement per field with a live fact. The target
  `overview_budget {28, 32}` lives in config. The fact report shows the count, plus each fact's
  statement and publisher.
- Review fixes, all with tests:
  - the "Stand" date is read next to the quote;
  - no "Stand today" when the page gives no date;
  - carried-over facts pass the owner rule;
  - all-models facts compete in every model family;
  - whole-word job matching;
  - IU pages are not asked for job statistics;
  - the gap shows the disabled-rule reason.

## What the user decided / corrected
- Q1–Q5 (via Control). Nothing new in this session.

## Open issues
- A full programme reaches at most 27 statements (Bachelor) or 26 (Master), below the 28
  target. Options: count a derived total cost and add weekly study time, or lower the target.
  This is the user's call.
- Career pay, demand and future stay gaps until per-job addresses for Entgeltatlas, the
  Engpassanalyse and the IAB Job-Futuromat are verified. They are browser apps.
- `statement` v1 = the gated value (no LLM rewrite, so no spend). A better sentence is a later
  step.
- Conflicts within one owner role (e.g. two IU-wide pages) are still detected. Only non-owner
  pages are no longer compared.
- Build pages: field names were sent (statement, source, used_in, owner, three career fields).
  No reply yet. Build adds the career fields to its career section.

## Time
About 3 hours, including 4 code reviews and 8 full test runs (3248 tests green).

---

# Follow-up (same day): target 24–28, career sources per job

## The user's answers (relayed by Control)
- Career addresses: "Yes, find addresses". Verify them, respect robots.txt, add a path-level rule
  for web.arbeitsagentur.de, and enable only verified rules. No spend.
- Fact count: "Lower target to ~24–28".
- Statement: "No, value is enough". The writer makes the sentences.

## What was built
- `66e010f`: `overview_budget {24, 28}` in config, the doc and the tests. A new guard checks
  that a full programme can still reach the target.
- `9506c15`: career pay and future-proof facts per job, for any programme.
  - Verified by hand in a browser:
    - the BERUFENET study page links its job ("Psychologe/Psychologin, Hochschulberuf",
      `beruf/58770`);
    - the same id opens Entgeltatlas `entgeltatlas/beruf/58770` and the IAB Job-Futuromat
      `?job=58770`.
  - New discover kind `follow`: from the parent rule's page, take the job link, fill the
    address, then fetch with robots.txt, allowlist and rendering as usual.
  - `independent_paths`: only `/entgeltatlas/` on web.arbeitsagentur.de proves pay.
  - Each rule says where its page gives the data date:
    - Entgeltatlas: footer "Datenstand: Entgeltatlas 2025";
    - IAB: "auf Basis der technologischen Möglichkeiten im Jahr 2022". The page's
      "Stand: 31.12.2024" belongs to its job counts, so it is not used.
  - Values are read by rule (no LLM). The statement names the job; the IAB fact adds
    "keine Prognose".
  - `source_id` now keeps the URL query: `?job=A` and `?job=B` overwrote each other before.
- Live run (no LLM, 2026-12-03), all 5 programmes got both facts, e.g.:
  - Psychologie: median 5.336 €, 7% of tasks automatable;
  - BWL: 7.958 €, 50%;
  - Soziale Arbeit: 4.997 €, 9%.

## Open issues
- `career_demand` (Engpassanalyse) stays a gap. The tool looks jobs up by KldB code in an
  interactive filter, and no per-job text quote has been verified.
- The pay sentence names the "Berufsgattung" (e.g. "Berufe in der klinischen Psychologie – hoch
  komplexe Tätigkeiten"). It is long; the writer should shorten it without changing the number.

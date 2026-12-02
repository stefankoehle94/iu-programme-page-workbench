# 2026-12-02 · Phase 2h: variant page sections (modules, career roles) + promo price fix

## Goal
The 8 Psychologie variant pages came out about 97 % identical (Page builder's diagnosis). Each
variant's own course plan and career roles were never extracted: the LLM extractor proposed
`contents` on 2 of 8 variants, and the career roles were rejected as outside-world claims. The
fix is pipeline-level and must work for any programme, without programme names or hand-picked
lines (the user: "the goal … is to create the pipeline [so it] is scalable and can build and
improve and maintain pages automatically driven by Agents").

## What was built
- `pipeline/page_sections.py`: reads IU's own page markup by rule (config
  `page_sections` in config/fact_fields.yaml).
  - `#inhalte` course-plan accordions ("n. Semester", "Wahlpflichtmodule") → one `contents`
    fact per module row (quote "<title> <ects>", item = group, ects, elective).
  - `#karriere` accordion items → one `career_roles` fact each (value = heading = role title,
    quote = IU's description).
  - Pages with several plans (model pages, dual variants with 180/210 ECTS) are not read
    (`not_run`).
- New field `career_roles` (authority iu, label "Typische Tätigkeiten laut Studienschwerpunkt",
  framing iu_description). This is the user's rule "Allow, clearly framed". It is read by rule
  only (the LLM is not asked for it) and never counts as career_fields; BERUFENET alone proves
  those. The name was agreed with the Page builder.
- New gates:
  - the heading must be on the page word for word;
  - the gates read heading + quote;
  - job-market words (external_claim_words) are checked in the career_roles quote too;
  - older saved section facts get re-checked on merge, and are dropped if their quote has
    left the page.
- `section_coverage` reports per page: ok / missing (with reasons) / not_run / unread / absent.
  It is never "ok" with nothing kept. The report has a section for it.
- Price fix (a false pass found by the Page builder's check audit):
  - "Ab 249 Euro" on the Fernstudium model page was labelled regular, while every variant
    strikes 259 € and shows 249 € as the promo.
  - New rule `promo_elsewhere_problems`: an amount that a page above or below (hub ↔ model ↔
    variant, same model family) shows as the current price next to a struck one is a promo
    everywhere. Only a single price block counts, never wide containers. Sibling variants are
    not compared.
- Fixes from the code review and the fact-audit round:
  - rule rows come before LLM rows, so their fact ids win;
  - the fact id includes the module group;
  - coverage counts only live facts;
  - the decision step's trim reads heading + quote (it had replaced role titles with their
    description);
  - course rows are exempt from the 8-character quote minimum ("Recht 5");
  - the extractor is chosen by page kind.

## Result (offline re-run of all 5 programmes from saved pages)
- Modules kept per programme:
  - Psychologie 592
  - BWL 529
  - Gesundheitsmanagement 255
  - Wirtschaftspsychologie 225
  - Soziale Arbeit 203
- Roles kept: 24 / 15 / 12 / 9 / 9.
- Each Psychologie specialisation now has its own compulsory modules (e.g. Kinder: "Lernumwelten
  für Kinder und Jugendliche", "Seminar: Kinderschutz"; Kriminal: "Forensische Psychologie") and
  its own 3 roles.
- "Ab 249 Euro" is now rejected: "promo amount elsewhere … 259 € struck through".
- Tests: full suite green (see commit), with planted errors and switch-off proofs for every new
  check.

## What the user decided / corrected
- The reframing: build pipeline mechanisms, not per-page fixes.
- Focus intro: skip it. It is marketing; the writer builds the intro from modules and roles.
- Price bug: "Yes, fix it".
- Career roles: "Allow, clearly framed" (via the Page builder / Control, confirmed here).

## Open issues (for the user / other owners)
- BWL "Führung" variant: all 3 role texts hit marketing phrases ("optimal", "beste"), so the
  coverage shows "missing". The rule worked as written.
- `unread` career blocks on study-model pages (cards, not accordions). Not read yet; flagged.
- Product questions from the fact-auditor:
  - BWL role texts with "Karriereaussichten" teasers and a "Wettbewerb" market sentence: should
    they count as job-market wording?
  - modules marked "Österreich*" on German BWL pages, whose footnote is not carried.
- Not this change: four older LLM `contents` prose facts whose value says more than the quote,
  and stale trim reasons.
- The worktree's data/ was refreshed from main's data (read only) so the cache keys matched.
  data/ is not committed.

## Time
About 3 hours, including the reviews and 4 offline re-runs.

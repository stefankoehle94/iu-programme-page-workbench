# The case in seven slides

<!-- Shown at the top of the Workbench's How it works screen, one slide at a time
     (app/main.py case_answer_box, app/how_view.py case_slides). Slides are split at "## ".
     Each slide: a title, at most 4 top-level bullets (sub-bullets allowed), and optionally a
     line "graphic: <key>" (keys: app/how_view.py GRAPHICS).
     The whole block can be switched off: config/settings.yaml how_it_works.case_block.
     RULE: invent nothing. Every top-level bullet ends with a label: [built] (in code or config
     today), [being built], [planned] (a committed plan file, named), or [given] (the user's own
     statement for this case). The screen hides the labels and the file paths in parentheses;
     tests/test_how_it_works_v2.py checks the labels, that every file named exists and that every
     interest and stage in config/personalisation.yaml is named here. Future things are worded
     plainly in the text ("planned:", "next:"). -->

## What was asked and the solution
- What was asked: programme detail pages (text and images) for five bachelor programmes, built from
  the public iu.de pages; make the journey personal; show how the work was done. [given]
- The solution, a proposed approach based on the data available now: several AI helpers, each with
  one job, working together in one system (a multi-agent Python pipeline). It uses writing rules
  (style guides), word lists (glossaries), IU's principles, rules for being found in Google (SEO
  rules) and clear automatic checks to produce pages that can go out quickly. [built]
  (docs/style_guide.md, docs/glossary.yaml, docs/seo_rules.md, docs/principles.md)
- Then the pages are tracked: page live, data comes in, performance is watched, maybe A/B tests
  (two versions shown to different visitors, to see which works better). Planned: the tracker and
  the tests. [planned]
  (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)

## How the pages are made
graphic: how
- Several AI helpers (agents), each with one job. [built] (app/loop_view.py, config/models.yaml)
- Four kinds of checks, most important first: [built] (config/build.yaml, config/check_why.yaml)
  - Must-pass rules (hard gates): nothing invented, informal "Du", no pressure, prices labelled.
    Why: trust; a misleading page costs more than it earns. [given]
  - Facts: every sentence fully backed, a final read-through by a new AI (fresh check). Why: more
    qualified sign-ups. [given]
  - Style guide: tone, plain words, one next step. Why: more people take the next step. [given]
  - Being found in Google (SEO): keywords, title, search-result text. Why: not the main driver today, but
    optimised for it allows a higher ROI yield. [given]
- Each check is proven first with a deliberately wrong page (planted error). Any programme or page
  type is a setting (config); today only the overview exists. [built] (pipeline/build/evals.py,
  config/programmes.yaml, config/page_types.yaml)

## Principles
- IU's five principles, from the case brief (reworded): [given] (docs/principles.md)
  1. No fact is invented: every claim on a page traces to a source.
  2. Prospects are addressed in German, informally (Du), in plain words.
  3. Every page has one clear next step.
  4. Personalisation helps the visitor decide; it never pressures or misleads.
  5. Only public data is used; no real personal data.
- Added: rules for being found in Google (SEO rules). [built] (docs/seo_rules.md)
- Added: a style guide (writing rules) and a glossary (a word list). [built] (docs/style_guide.md, docs/glossary.yaml)
- Added: a missing fact is a gap (left empty), never filled in. [built] (docs/principles.md)

## Assumptions
There is no traffic data yet; seeing it is important for clear decisions. Based on what is known,
these are the assumptions.
- People deciding what to study search the programme or the field, or ask an AI chat, not "IU".
  The page must answer those questions very well. [given]
- One overview page per programme. iu.de is the main source; outside facts need an official
  source; a missing fact is a gap (left empty). [given] Enforced in code. [built]
  (docs/fact_model.md, docs/principles.md)
- The AI helpers decide and write down why (log), and the user handles only exceptions; ordinary
  code (plain Python) works for any programme. [given] Logged and tested. [built]
  (pipeline/decisions.py, tests/test_programme_agnostic.py, config/programmes.yaml)
- Pages are saved as structured data (one JSON file per page, a simple data format), so a content
  system (CMS) that has no fixed website design (a headless CMS, e.g. Storyblok, Contentful) can
  take them in easily. [given]

## Who the page is for and their journey
graphic: journey
- People deciding what and where to study. They start with a question on Google, in an ad or an
  AI chat, not with "IU". [given] Every page answers the top facts ({top_facts}). [built]
  (config/settings.yaml)
- Their question sets the interest: opening line, first section, study-model order and tool
  change. The stage (how far they are in deciding) sets the second button. Facts and the main
  button never change. [built]
  (config/personalisation.yaml, pipeline/personalise/resolve.py)
  - Interests: {interests}. Stages: {stages}. [built] (config/personalisation.yaml)
- Every version is checked before release. The test server shows each visitor the version for
  the link they came from, once that version is switched on; otherwise the default page. A
  cookie banner with equal Ja and Nein; nothing is stored before „Ja". [built] (pipeline/personalise/view_checks.py, pipeline/serve/server.py,
  pipeline/personalise/live.py, templates/personalise.js)
- Planned: tracking, and tests where a personalised view must beat the default page. [planned]
  (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)

## Data and improving over time
graphic: data_loop
- Today: an update cycle (refresh loop), switched off by default, fetches old saved pages again
  and rebuilds only the programmes whose sources changed. A released page is never replaced
  silently. [built]
  (pipeline/refresh.py, config/refresh.yaml)
- Next: a keyword cycle (keyword loop) after go-live. Search data and page performance re-rank
  keywords; every change is written down (logged). Design only. [planned] (docs/keyword_loop.md)
- Next: a local tracker and A/B tests (two versions compared). Simulated visitors are labelled
  SIMULATED, and the user approves every winner. [planned]
  (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)
- There is no traffic data yet; nothing in the code collects any today. [given]

## Success metrics
- Real pages live, and sign-ups of better quality, not just more brochure clicks. [given]
- Most traffic is paid today (paid search ads, SEM). Being found in Google without paying (SEO)
  matters at scale, so people can find the pages: keywords come from a keyword service where
  no fact means no keyword. [given] [built]
  (pipeline/keywords/service.py)
- Checks that exist today: SEO health (the SEO checks and the Lighthouse check, Google's tool for
  page speed and quality) and checks on every personalised view. [built] (config/lighthouse.yaml, pipeline/personalise/view_checks.py)
- Other page types: only the programme overview exists. Study model, comparison and landing page
  were cut in the reset of 2026-12-02 and may return. [built]
  (config/page_types.yaml, docs/reset_checklist.md)

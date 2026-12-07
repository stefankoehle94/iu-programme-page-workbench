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
  the public iu.de pages; make the journey personal; show how we worked. [given]
- The solution, a proposed approach based on the data we have now: a multi-agent Python pipeline.
  It uses style guides, glossaries, IU's principles, SEO rules and clear checks to produce pages
  that can go out quickly. [built]
  (docs/style_guide.md, docs/glossary.yaml, docs/seo_rules.md, docs/principles.md)
- Then the pages are tracked: page live, data comes in, performance is watched, maybe A/B tests.
  Planned: the tracker and the tests. [planned]
  (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)

## How we do it
graphic: how
- Several agents, each with one job. [built] (app/loop_view.py, config/models.yaml)
- Four kinds of checks, in priority order: [built] (config/build.yaml, config/check_why.yaml)
  - Hard gates: nothing invented, Du and no pressure, prices labelled. Why: trust and the brand;
    a misleading page costs more than it earns. [given]
  - Facts: partly backed sentences, a fresh final check. Why: it answers what a decider needs, so
    more qualified sign-ups. [given]
  - Style guide: tone, plain words, one next step. Why: more people take the next step. [given]
  - SEO: keywords, title and meta. Why: not the main driver today, but optimised for it allows a
    higher ROI yield. [given]
- Every check is proven by a planted error before it counts. [built] (pipeline/build/evals.py)
- Any programme and any page type is config; today only the overview exists. [built]
  (config/programmes.yaml, config/page_types.yaml)

## Principles
- IU's five principles, from the case brief: [given]
  1. We never invent a fact. Every claim on a page can be traced to a source.
  2. We speak to prospects in German, informally (Du), in plain words.
  3. Every page has one clear next step.
  4. Personalisation helps the visitor decide. It never pressures or misleads.
  5. Use only public data. No real personal data.
- What we add: SEO rules. [built] (docs/seo_rules.md)
- What we add: a style guide and a glossary. [built] (docs/style_guide.md, docs/glossary.yaml)
- What we add: a missing fact is a gap, never filled in. [built] (docs/principles.md)

## Assumptions
We don't have the data yet; seeing it is important for clear decisions. Based on what we know,
these are our assumptions.
- People deciding what to study search the programme or the field, or ask an AI chat, not "IU".
  The page must answer those questions very well. [given]
- One overview page per programme. iu.de is the main source; outside facts need an official
  source; a missing fact is a gap. [given] Enforced in code. [built]
  (docs/fact_model.md, docs/principles.md)
- Agents decide and log why, the user handles exceptions; plain Python scales to any programme.
  [given] Logged and tested. [built]
  (pipeline/decisions.py, tests/test_programme_agnostic.py, config/programmes.yaml)
- Pages are structured data (one JSON file per page), so a headless CMS (e.g. Storyblok,
  Contentful) can take them in easily. [given]

## Who the page is for and their journey
graphic: journey
- People deciding what and where to study. They start with a question on Google, in an ad or an
  AI chat, not with "IU". [given] Every page answers the top facts ({top_facts}). [built]
  (config/settings.yaml)
- The question sets the interest: hook, first section, study-model order and tool change. The
  stage sets the second button and only moves up. Facts and the main button never change. [built]
  (config/personalisation.yaml, pipeline/personalise/resolve.py)
  - Interests: {interests}. Stages: {stages}. [built] (config/personalisation.yaml)
- Every view is checked before release, and the local server serves the view for the visitor's
  link (?intent, ad keyword via the keyword map). An interest is served only once it is listed
  live; until then visitors get the default page. A consent bar (Ja/Nein equal; nothing stored
  before „Ja"). [built] (pipeline/personalise/view_checks.py, pipeline/serve/server.py,
  pipeline/personalise/live.py, templates/personalise.js)
- Planned: tracking, and tests where a personalised view must beat the default page. [planned]
  (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)

## Data and improving over time
graphic: data_loop
- Today: a refresh loop (off by default) re-fetches old saved pages and rebuilds only the
  programmes whose sources changed. A released page is never replaced silently. [built]
  (pipeline/refresh.py, config/refresh.yaml)
- Next: a keyword loop after go-live. Search data and page performance re-rank keywords; every
  change is logged. Design only. [planned] (docs/keyword_loop.md)
- Next: a local tracker and A/B tests. Simulated visitors are labelled SIMULATED, and the user
  approves every winner. [planned]
  (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)
- There is no traffic data yet; nothing in the code collects any today. [given]

## Success metrics
- Real pages live, and sign-ups of better quality, not just more brochure clicks. [given]
- Most traffic is paid (SEM) today. SEO matters when we scale, so people can find the pages:
  keywords come from a keyword service where no fact means no keyword. [given] [built]
  (pipeline/keywords/service.py)
- Checks that exist today: SEO health (the SEO checks and the Lighthouse check) and checks on every
  personalised view. [built] (config/lighthouse.yaml, pipeline/personalise/view_checks.py)
- Other page types: only the programme overview exists. Study model, comparison and landing page
  were cut in the reset of 2026-12-02 and may return. [built]
  (config/page_types.yaml, docs/reset_checklist.md)

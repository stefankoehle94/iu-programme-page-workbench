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


## Problem, strategy and value
graphic: big_loop
**Strategy: stop producing single pages, run a system that builds trustworthy, personalised and
convincing programme pages.**
- Problem: creating, maintaining and testing pages takes a long time. Marketing can get stuck in
  review cycles, with too many pages to maintain. [given]
- Solution: AI helpers (agents) research, write and check every page in fixed steps; a person
  is needed only for the request, for exceptions and for going live. Content creators design the
  system and its content rules, not single content pieces. [built] (pipeline/create.py,
  pipeline/build/fix_loop.py, pipeline/build/stop_card.py, config/page_types.yaml)
- Value aimed for: quicker tests, immediate results and less upkeep per page, so more sign-ups
  of better quality (outcome). [given]
  - Success measures (not measured yet): time from request to live page, review rounds per page,
    sign-up rate. [given]
- Today: a prototype for 5 IU bachelor programmes from public iu.de content. Next: visitor data
  and A/B tests. [planned] (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)

## The build-and-check loop
graphic: build_loop
**Every page goes through the same write-and-check cycle until it passes or asks a person.**
- Facts first: research saves the iu.de pages, and an AI reads out each fact with a word-for-word
  quote (extractor). [built] (pipeline/facts.py, pipeline/fact_decide.py)
- One AI writes the page (writer); automatic checks and a second AI reviewer (judge) test it; a
  third AI fixes only what failed (reviser). A safety check undoes any fix that breaks something
  else (regression guard). Up to {max_rounds} rounds. [built] (pipeline/build/fix_loop.py,
  config/settings.yaml)
  - Code settles what it can without inventing (a question no fact answers stays a gap); a person
    resolves or accepts the rest, never a fact error. [built] (pipeline/build/loop.py,
    pipeline/build/issues.py, config/settings.yaml)
- Before release, a new AI reviewer reads the whole page once more (fresh check). [built]
  (pipeline/build/agents.py)
- Tests on the system itself (evals): every check must catch a deliberately wrong page (planted
  error), and a change to the AI instructions must pass fixed test pages before it is used.
  [built] (pipeline/build/evals.py, pipeline/build/prompt_gate.py)

## What gets checked, and why it pays off
**Four kinds of checks, most important first.**
- Must-pass rules (hard gates): nothing invented, informal "Du", no pressure, prices labelled.
  Why: trust; a misleading page costs more than it earns. [given]
  - Tone only blocks real breaks (Sie to the reader, pressure, an unsupported claim); other style
    points are notes, and a programme name is never changed. [built] (config/build.yaml
    tone_voice, pipeline/build/tone_kinds.py) Readability target 50. [given] (the user, 2026-12-07)
- Facts: every sentence backed, a final read-through. Why: more qualified sign-ups. Style guide:
  plain words, one clear next step. Why: more people take that step. [given]
- Being found in Google (SEO): keywords, title, search-result text. Why: not the main driver
  today, but a higher ROI yield once optimised. [given] Keywords come with real monthly Google
  search volumes and a search intent (looking for information, comparing, ready to apply); only
  keywords a fact can back are used, e.g. „soziale arbeit studieren ohne abitur" (390 searches a
  month). [built] (pipeline/keywords/service.py, pipeline/keywords/dataforseo.py)
- Every check is first tested on a deliberately wrong page, so it is proven to catch errors.
  [built] (pipeline/build/evals.py)

## Principles
**Five rules from IU, three added.**
- IU's five principles, from the case brief (reworded): [given] (docs/principles.md)
  1. No fact is invented: every claim on a page traces to a source.
  2. Prospects are addressed in German, informally (Du), in plain words.
  3. Every page has one clear next step.
  4. Personalisation helps the visitor decide; it never pressures or misleads.
  5. Only public data is used; no real personal data.
- Added: rules for being found in Google (SEO rules). [built] (docs/seo_rules.md)
- Added: a style guide (writing rules) and a glossary (a word list). [built] (docs/style_guide.md, docs/glossary.yaml)
- Added: a missing fact stays empty (a gap), never guessed. [built] (docs/principles.md)

## Assumptions
**No traffic data yet, so these are the working assumptions.**
- People search for a subject or ask an AI chat, not for "IU". The page must answer their
  questions best. [given]
- One overview page per programme; iu.de is the main source; outside facts need an official
  source. [given] Enforced in code. [built] (docs/fact_model.md, docs/principles.md)
- AI decides and records why; a person handles exceptions. It works for any programme. [given]
  Logged and tested. [built] (pipeline/decisions.py, tests/test_programme_agnostic.py,
  config/programmes.yaml)
- Pages are stored as structured data (one data file per page), so a content system (CMS, e.g.
  Storyblok or Contentful) can take them in. [given]

## The visitor's journey
graphic: journey
**The same page adapts to the visitor's question and stage.**
- Where the visitor comes from sets the starting stage: a Google search starts at exploring, an
  AI chat or a cost search at comparing, an email or a search for IU at deciding. The stage only
  moves forward. [built] (config/personalisation.yaml)
- The question sets the focus: an ad keyword or link such as „ohne Abitur" brings admission
  first and changes the opening line, the study-model order and the tool. [built]
  (config/personalisation.yaml, pipeline/personalise/place.py)
  - Focus options (interests): {interests}. Stages: {stages}. [built] (config/personalisation.yaml)
- The stage sets the second button: brochure, then advisor, then none. Facts and the main button
  „Studienplatz sichern" never change. Every version is checked, and the cookie banner gives Ja
  and Nein equal weight. [built] (pipeline/personalise/resolve.py, pipeline/personalise/view_checks.py,
  templates/personalise.js)
- Planned: tracking, and tests where a personalised version must beat the default page.
  [planned] (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D)

## Data, improvement and success
graphic: data_loop
**Live, measure, improve.**
- Today: when a source changes (e.g. a new price on iu.de) or a dated fact expires, the page is
  rebuilt from the updated facts, checked again and waits for approval. Search volumes are
  re-checked after 30 days, with a spending cap. [built] (pipeline/refresh.py, config/refresh.yaml)
- Next: A/B tests created automatically, tracking, and decisions based on real use; a person
  approves every winner. [planned] (docs/superpowers/plans/2026-12-06-personalisation.md, Part D)
- Success: more sign-ups of better quality. Paid search (SEM) brings traffic today; being found
  in Google (SEO) and in AI answers (GEO) matters at scale and should be improved. [given]

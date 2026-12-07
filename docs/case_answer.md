# The case and our answer

<!-- Shown at the top of the Workbench's How it works screen (app/main.py how_it_works_screen).
     v2 2026-12-06 (the user: "Give me a first version, then we can update").
     Edit freely: the screen shows this file as it is. Sections are split at "## ".
     The whole block can be switched off: config/settings.yaml how_it_works.case_block.
     RULE: invent nothing. Every claim says which it is: built (in code or config today),
     being built (personalisation), planned (a committed plan file, named) or given (the user's
     own statement for this case). A claim with none of these does not belong here.
     tests/test_how_it_works_v2.py checks that every file named below exists and that every
     interest and stage in config/personalisation.yaml is named in this file. -->

## The question
IU asked: build a pipeline that produces programme detail pages (text and images) for five bachelor
programmes (Soziale Arbeit, Psychologie, Betriebswirtschaftslehre, Gesundheitsmanagement,
Wirtschaftspsychologie), using the public iu.de pages as the source. Show the journey,
personalisation, a readme and how you worked. IU looks at how we think and work: "a plain page from a
pipeline you trust beats a beautiful page you cannot explain."

## Our answer in one line
A local Python workbench where agents research, fact-check, write and check programme pages. The
user defines the page, answers the exceptions the agents cannot settle, and marks a version live.
**[built]**

Every claim on a page traces to a source, and every check is proven by a planted error before it
counts. **[built]** (docs/principles.md, pipeline/build/evals.py)

Labels used on this screen: **[built]** in code or config today; **[being built]** personalisation:
serving, the consent bar and the view checks are built, the tracker and experiments are in a plan; **[planned]** in a committed plan file, named; **[given]**
the user's own statement for this case.

## How we do it
- Plain Python, no LangGraph. **[built]** We tried LangGraph on the build loop (2026-12-03): it added
  nothing the named loop steps did not already give, so we stayed with Python
  (transcripts/2026-12-03_loop-steps.md, LEARNINGS.md). The user restated this decision for this screen
  (2026-12-06). **[given]**
- Multi-agent. **[built]** Each agent has one job; the table "Agents running" below shows, from
  code and config, what each does, why it exists, which evals check it and what happens when it fails.
- Code checks run first and the judge reads only the sentences that changed. **[built]**
  (pipeline/build/fix_loop.py) Which model each agent uses is in config/models.yaml and shown in
  the table.

## Who the pages are for
People deciding whether to study a programme at IU. Before they apply, they need five answers:
1. Can I get in? (admission, without Abitur, NC)
2. Can I afford it? (price per study model, funding)
3. Can I manage it alongside my life? (time models, duration, flexibility)
4. Is it recognised? (state recognition, accreditation, professional title)
5. Where does it lead? (careers, next degree)

Every page is built around these five questions. **[built]** (config/settings.yaml top_facts, the
"Top facts on the page" check)

Where a visitor is in the journey changes the page. **[being built]**
- Part A is merged. **[built]** config/personalisation.yaml defines the interests (default,
  no_abitur, working_professional, career_changer, first_degree, cost) and the stages (exploring,
  comparing, deciding). The writer writes one hook per interest, and the hook check
  (hook_framing) runs on every one. A variation moves one section up, reorders the study-model cards
  and offers a different tool; it never removes a section or a fact. The main button stays
  "Studienplatz sichern" and only the second button changes by stage; the exception is the CTA-swap
  test arm, where the brochure becomes the main button (pipeline/personalise/resolve.py). The
  experiments that would use it are **[planned]** (docs/superpowers/plans/2026-12-06-personalisation.md,
  Part D). An interest whose facts are
  missing is skipped and recorded with its reason. One view is chosen from the visitor's signals
  (pipeline/personalise/).
- The How it works screen explains personalisation (signals, interest and stage, the user journey, what never changes, what is stored) from the spec. **[built]** (app/main.py personalisation_how, app/loop_view.py, config/personalisation.yaml)
- Serving the right view per visitor **[built]**: the local server reads the link, ad keyword and
  referrer category and serves one view; a personalised interest is served only when it is listed
  live, else the default page (pipeline/serve/server.py, pipeline/personalise/place.py,
  pipeline/personalise/live.py). The consent bar and the in-visit stage changes run in the page
  script **[built]** (templates/personalise.js). Every reachable view is checked
  **[built]** (pipeline/personalise/view_checks.py).
- Not built yet **[planned]**: the tracker, the experiments and the user approving winners
  (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D); the Studienplatz form
  fields as stored data.

## How it connects to data and improves over time
- Sources are public iu.de pages plus independent sources; a new source host is used only after it
  passes fixed evals. **[built]** (pipeline/source_evals.py)
- Refresh loop, off by default. **[built]** It re-fetches saved pages older than a set age, rebuilds
  only the programmes whose sources changed or whose time-limited facts expired, and never replaces
  a released page silently: a changed result waits for the user. Keyword volumes past their set age
  are refreshed only with approval and a spend cap (pipeline/refresh.py, config/refresh.yaml).
- Keyword loop after go-live: search-console data and page performance re-rank keywords and propose
  drops; every change is a logged decision. **[planned]** (docs/keyword_loop.md, "design only")
- Local tracker, experiments, and the user approving winners. **[planned]** The tracker is local, simulated
  visitors are labelled SIMULATED, and the user approves every winner while visitors are simulated (docs/superpowers/plans/2026-12-06-personalisation.md, Parts C and D).
- There is no traffic data yet. **[given]** Nothing in the code collects any today: the tracker is
  planned.

## What success means
- Real pages live, and sign-ups of better quality, not just more brochure clicks. **[given]**
- No traffic data yet, so we build a general system that improves pages once data comes in. **[given]**
  The improving part is **[planned]**: tracker, experiments and keyword loop above
  (plan Parts C and D, docs/keyword_loop.md).
- Checks that exist today:
  - SEO health. **[built]** The SEO checks in the list below and the Lighthouse check
    (config/build.yaml, config/lighthouse.yaml).
  - Personalisation by journey stage, wording and information. **[built]** The hook of every
    interest is checked for framing, and every reachable view is checked as its own page
    (pipeline/personalise/view_checks.py).
- Most traffic is paid (SEM) today. **[given]** SEO matters when we scale, so people can find us
  organically: keywords come from a keyword service where no fact means no keyword **[built]**
  (docs/keyword_loop.md). A landing page type for paid traffic exists only as an
  earlier design (docs/HANDOVER_UPDATE_01.md section 2.2, sea_landing), cut with the reset.
- Built for programme pages now. **[built]** One page type, the programme overview, is defined in
  config/page_types.yaml with its sections, goal and next step as config. Other page types
  (study model, comparison, landing page) and page layers were cut in the reset of 2026-12-02 and
  may return (docs/reset_checklist.md); docs/HANDOVER_UPDATE_01.md sections 2.2 and 2.3 describe
  them as an earlier design. Today a study model shows as a card that links to its iu.de page.
  **[built]**

## IU's five principles, and where the code enforces them
1. Never invent a fact → every sentence cites fact ids; a number not in the facts fails a hard gate;
   facts need a verbatim quote from a saved source. **[built]**
2. German, Du, plain words → hard tone gates (Du, no pressure) plus a readability score with a target.
   **[built]**
3. One clear next step → a code check counts exactly one primary call to action. **[built]**
4. Personalisation never pressures or misleads → the no-pressure gate runs on every text, and every
   personalised hook must pass the framing check (no number, claim or promise). The main button
   stays "Studienplatz sichern" outside the CTA-swap test arm, and a variation never removes a
   section. **[built]** The hook framing check and the checks on each resolved view are in code
   (pipeline/personalise/view_checks.py); the page script writes nothing to the browser before the
   visitor says Ja (templates/personalise.js). The tracker is **[planned]** (docs/superpowers/plans/2026-12-06-personalisation.md, Part C).
5. Public data only → sources are public web pages; robots.txt is respected; no personal data is
   stored. **[built]**

## Assumptions
- **People deciding what to study do not search for "IU".** They search the programme or the field,
  or ask an AI chat, and IU is one result among others. Why: the page must answer those field
  questions very well and capture them. **[given]** What exists: the FAQ is built from the questions
  people ask **[built]** (pipeline/build/faq.py), and a visitor who comes from an AI assistant starts
  at the comparing stage, and an ad or search link can carry the interest **[built]**
  (config/personalisation.yaml, pipeline/personalise/place.py, pipeline/serve/server.py). Depending on the question they
  asked, personalisation kicks in from the entry rules (channel, link) and the ad-keyword rule. **[built]** (same files) If wrong: the
  default view still answers the five questions.
- **One overview page per programme.** Why: the brief asks for programme detail pages; one page that
  shows every study model keeps facts in one place. If wrong: study-model pages may return
  (docs/reset_checklist.md).
- **iu.de is the main source; outside facts need an official source.** Why: IU's pages prove IU's own
  offer; claims about the outside world (careers, funding) need an independent official source.
  If wrong: more facts become gaps instead of text.
- **A missing fact is a gap, never filled in.** Why: principle 1. If a gap matters, the user gets one
  card asking for it; answers become brief facts.
- **Agents decide, the user handles exceptions.** Why: the goal is a pipeline that scales to any
  programme without hand fixes. Every agent decision is logged with its reason and can be overruled.
- **Plain Python that scales to any programme.** Why: programmes are data in config/programmes.yaml,
  not names in code (tests/test_programme_agnostic.py).

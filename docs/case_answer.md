# The case and our answer

<!-- Shown at the top of the Workbench's How it works screen (app/main.py how_it_works_screen).
     First draft 2026-12-06 (the user: "create it for now and later we can refine it").
     Edit freely: the screen shows this file as it is. Sections are split at "## ". -->

## The question
IU asked: build a pipeline that produces programme detail pages (text and images) for five bachelor
programmes (Soziale Arbeit, Psychologie, Betriebswirtschaftslehre, Gesundheitsmanagement,
Wirtschaftspsychologie), using the public iu.de pages as the source. Show the journey,
personalisation, a readme and how you worked. IU looks at how we think and work: "a plain page from a
pipeline you trust beats a beautiful page you cannot explain."

## Our answer in one line
A local Workbench where agents research, fact-check, write and check every programme page, and the
user only defines the page, answers real exceptions and marks a version live. Every claim on a page
traces to a source, and every check is proven by a planted error before it counts.

## Who the pages are for
People deciding whether to study a programme at IU. Before they apply, they need five answers:
1. Can I get in? (admission, without Abitur, NC)
2. Can I afford it? (price per study model, funding)
3. Can I manage it alongside my life? (time models, duration, flexibility)
4. Is it recognised? (state recognition, accreditation, professional title)
5. Where does it lead? (careers, next degree)

Every page is built around these five questions.

## What success means
- Real world (as owner): more qualified sign-ups that turn into enrolments, not just more brochure clicks.
- In the case (no traffic data): proxies we control, scored the same way for old and new pages:
  the five questions answered and how early; 100 % of claims with a valid source and 0 unsupported
  claims; exactly one primary next step; plain German with Du; the same facts everywhere; SEO health.

## IU's five principles, and where the code enforces them
1. Never invent a fact → every sentence cites fact ids; a number not in the facts fails a hard gate;
   facts need a verbatim quote from a saved source.
2. German, Du, plain words → hard tone gates (Du, no pressure) plus a readability score with a target.
3. One clear next step → a code check counts exactly one primary call to action.
4. Personalisation never pressures or misleads → the no-pressure gate runs on every text; personalisation
   is not built yet (see assumptions).
5. Public data only → sources are public web pages; robots.txt is respected; no personal data is stored.

## Assumptions
- **One overview page per programme.** Why: the brief asks for programme detail pages; one merged page
  that shows every study model keeps facts in one place. If wrong: the page tree already mirrors iu.de,
  so model pages can be added as children.
- **iu.de is the main source; outside facts need an official source.** Why: IU's pages prove IU's own
  offer; claims about the outside world (careers, funding) need an independent official source. If wrong:
  more facts become gaps instead of text.
- **A missing fact is a gap, never filled in.** Why: principle 1. If a gap matters, the user gets one card
  asking for it; answers become brief facts.
- **Snapshots are fresh enough for 24 hours (pages) and 30 days (keyword volumes).** Why: prices and
  promotions change often; keyword volumes don't. If wrong: shorten the window in config.
- **Publish is local.** Why: no CMS is connected. "Publish" only marks the live version on this machine;
  it is built so a CMS (e.g. Storyblok) could be added later.
- **Personalisation, A/B tests and tracking are designed but not built.** Why: cut on 2026-12-02 to make the
  core pipeline trustworthy first; the design is a separate session. If wrong: they are the next build step.
- **Agents decide, the user handles exceptions.** Why: the goal is a pipeline that scales to any programme
  without hand fixes. Every agent decision is logged with its reason and can be overruled.
- **Writer and reviser run on Sonnet, the judge and fresh check on Opus.** Why: a different, stronger model
  checks the writing it did not produce; writing is the high-volume, cheaper part.
- **Up to 10 rounds per page.** Why: the user asked for less human intervention; rounds are cheap because
  only changed sections are rewritten and judged, and the loop stops early on repeated failures.

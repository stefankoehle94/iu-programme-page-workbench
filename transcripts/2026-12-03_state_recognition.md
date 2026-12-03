# 2026-12-03 · state_recognition research (after the first real soziale-arbeit run)

## Goal
The first real run left the top fact state_recognition a gap. The user (via Control) asked: "why is
the agent not resolving it with a good research?" Resolve it by research within the fact rule, and
log every choice.

## What was tried (and why it failed before)
- Hochschulkompass: down for maintenance. It answers 503 "Wartungsarbeiten" to every client; it is
  not blocking robots.
- landesrecht.thueringen.de (the Thuringian law portal): robots.txt allows only named search
  engines, so the pipeline may not fetch it.
- The KMK admission page was listed as "checked" for state_recognition only because www.kmk.org
  is listed for both fields. A false trail; fixed in `f03a868`. A page now counts only for its
  own rule's fields.
- Found: Wissenschaftsrat Drs. 8813-21 (PDF, January 2021, CC BY-SA): "Die IUBH Internationale
  Hochschule (IUBH) ist seit 1999 staatlich anerkannt, seit 2009 unbefristet."
- Found: the Bundesportal (verwaltung.bund.de), Thuringia entry under ThürSozAnerkG. A Bachelor
  in Soziale Arbeit from a state or state-recognised university in Thuringia is recognised as
  "staatlich anerkannte/r Sozialarbeiter/-in". Last updated 15 Oct 2013.

## The user's decisions (in Control's question card, relayed by Control, 2026-12-03)
- "Approve both": www.wissenschaftsrat.de may prove state_recognition, and pypdf is added as a
  dependency.
- "Approve": the new host verwaltung.bund.de, for a separate external field
  `professional_recognition`, shown only for programmes the entry names.

## What was built (`d64c299`)
- Fetch reads PDFs with pypdf:
  - one sentence per paragraph;
  - line-end hyphens joined and footnote markers dropped;
  - the original kept as source.pdf.
- Rule `wissenschaftsrat_institution` (topic, the same for every programme):
  - date "Stand 22 Januar 2021", taken from "Stellungnahme am … verabschiedet".
- Rule `bundesportal_sozialberufe_th` (topic):
  - `join_next: 2` reads the list of titles;
  - `needs_programme_name` keeps the fact only when the official text names the programme;
  - date "15. Oktober 2013".
- Shared official pages (for_programme None) are now read by rule too, with no LLM.
- Live run: soziale-arbeit gets both facts; psychologie gets state_recognition only.

## Open issues
- The Wissenschaftsrat statement is from 2021. Its next reaccreditation is planned for about
  April 2027 (WR work programme). The facts refresh picks up a new statement only if its address
  is added to the rule.
- The professional_recognition value is long (the legal wording). The writer should shorten it
  without changing its meaning.
- Build pages must add professional_recognition to the recognition section.

## Time
About 1.5 hours, including research, the approval round-trip, 2 live runs and 3 full test runs.

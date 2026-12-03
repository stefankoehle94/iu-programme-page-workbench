# 2026-12-03 · FAQ question research

## Goal
The user, via Control ("Yes, start it"): "FAQs → there are some missing research the existing
ones and scrape forums to understand what are questions ppl have also about lifestyle … this
should also be something that's continuously updating based on users feedback". Sources the user
picked: IU's own FAQ pages, plus forums whose robots.txt allows us. No Google People-also-ask
(no spend) and no fixed lifestyle list.

## Research (logged choices)
Forums, checked against robots.txt with the pipeline's own bot name:
- Reddit: robots.txt says "Disallow: /". Not used.
- studis-online: its forum (/Fragen-Brett/) is disallowed. Not used.
- gutefrage: disallowed, and it names AI crawlers. Not used.
- fernstudi.net (/hilfe question board): allowed. Approved by the user as a QUESTION-ONLY host
  (Control's question card, "Approve (Recommended)"). Its board lists the newest questions for
  all subjects; 3 pages are read via `?limitstart=`.

## What was built
- `pipeline/questions.py` collects questions from:
  - FAQPage JSON-LD and question headings on the programme's own and IU-wide pages;
  - forum titles.
  Only question, URL and date are kept, never an answer. Page prompts ("Du hast noch Fragen?")
  are skipped.
- `config/question_topics.yaml` sets topics by rule (the user's list plus lifestyle) and the
  fact fields per question. German compounds count; whole-word matches are used where needed.
- A forum question is kept only if it:
  - names the programme, or is a general study question on a life or study-organisation topic;
  - names no other provider (also "FernUni", "Fernhochschule", short codes like "HFH");
  - names no other subject and no other IU programme.
  Each question gets `scope` programme or general.
- Facts are matched from live facts, then one research() call per run. A question still without
  a fact becomes a gap with its reason.
- Gate: a `question_only_hosts` page never proves a fact. Covered by a planted test with a
  switch-off proof, and the page is never given to an extractor.
- Build pages' hooks:
  - `research_questions(slug)`;
  - their id formula ("q_" + sha256[:12]);
  - questions the user adds (kind "user") are kept and filled in;
  - `first_seen` is kept;
  - `data/questions/<slug>.changes.jsonl` gets "by: research" lines.
  The forum is fetched again after 30 days.
- CLI: `python -m pipeline.run questions --programme <slug> [--no-research]`.

## Live checks (scratch folder only, nothing written to data/)
- IU FAQ, soziale-arbeit: 28 questions, 23 answerable from existing facts.
- fernstudi.net: 8–10 questions per programme, e.g. "Kann ich ein Fernstudium pausieren …?",
  "IU-Fernstudium: Welche Webcam empfiehlt sich für die Online-Prüfung?",
  "Soziale Arbeit im Fernstudium mit 47: Lohnt sich das …?".

## Open issues
- "Continuously updating": the forum refreshes every 30 days and user questions come from the
  Workbench chat (Build's side). Which questions the page picks (popularity, feedback) is Build's
  ranking.
- The forum board is not per subject, so a programme mostly gets general study-life questions
  from it.

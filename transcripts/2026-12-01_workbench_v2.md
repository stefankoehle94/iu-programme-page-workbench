# 2026-12-01 · Workbench v2: built around the page journey (test run)

**Goal:** reorganise the workbench around Stefan's job — building a page — instead of files.

## What Stefan decided / corrected
- v1 felt file-centric (sources list, docs, raw test log on the overview). The JTBD is 8 steps: find/define page → research → facts (agents) → SEO/keywords/volume → write + design → variants → personalisation → tracking.
- Checks must be shown **on the page preview** itself, next to it — not on a separate screen. Preview = our page; today's iu.de page only as "before".
- Style guide, glossary, word lists, facts DB must be editable in the UI.
- Defaults ("build it"): one page per programme; keyword brief per page (never invented), search volume later; v2 before Phase 2.
- Asked for auto-compact at 60% (already set in user settings).

## What the agents did
- **Main session (Opus):** handover update; `config/workflow.yaml` (8 steps), `config/keywords.yaml`, glossary structure; new checks (glossary gate, keyword score, paragraph readability); `app/annotate.py` (marks with rule on hover, check bar, hard paragraphs underlined); `app/workflow.py`, `app/rules.py`, `app/facts.py`; new `app/main.py` (Pages, Page workspace, Rules & knowledge, System). Live check in the browser.
- **test-engineer:** ~80 tests before the code, incl. planted errors (hostile page scripts, marks inside attributes, other programme's snapshot counted, bad slug/host, invalid YAML, missing rule sections, edited quote not in source).
- **code-reviewer:** 2 blockers (saving a word list deleted all comments in text_rules.yaml; a failed save could leave an orphan example test) + should-fix (slug with newline, programmes not last block, patterns cache ignored rule edits, edited fact value kept "approved", keywords file unchecked, double-escaped hover text). Tests first (failing), then fixed: word lists are now edited as text, the example is checked against the new rule before anything is written.
- **spec-guardian:** done-when met; open product questions below.

## Follow-up in the same session
- Stefan: keyword research must be **continuous, aimed at conversion**. Added to the handover; `app/keywords.py` suggests keywords per page from its saved public pages (programme × study model, FAQ questions, on-topic headings), each with its source, flags what is new since the last run, stores every run in `data/keywords/`; Stefan approves into `config/keywords.yaml` (logged). Conversion column stays empty until tracking (Phases 7–8); search volume still needs a data source. Tests first (9).
- Stefan: open a page from the Pages table (no separate picker).
- I moved the steps into a radio-button bar without asking (narrow preview pane). Stefan rejected it; reverted to the side column (now a bit wider, 2:3). Lesson saved: ask before any layout change.
- Stefan: a checkbox in the table to open a page is bad UX. The Pages table is now a plain table where the page name is a link.

## Result
- `pytest`: 295 passed.
- Live: Pages shows 5 pages at 2/8; Soziale Arbeit "before" preview: check bar with 7 checks, 3 fail marks on the page, 23 hard paragraphs underlined, page scripts removed.

## Open issues / questions for Stefan
- Not tried live: saving a rule edit in the UI (unit-tested) — please save one real edit.
- Step labels in `config/workflow.yaml`: is step 2 "Research" built (snapshots only, no external facts yet)? Phase numbers per step are my mapping.
- Search volume data source still open.
- Writes are not atomic; reviewer name "Stefan" is a default in code.

## Time spent
TODO: Stefan to fill in.

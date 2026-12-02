# 2026-12-02 · Part 1 Workbench: Overview, page tree, request chat, 6th programme (IU · 1–3)

## Goal
Part 1 plan, approved by the user via Control ("Yes, approve"; here "Yes, start" / "Go: build Part 1 steps 3–6"):
create, find and manage any page confidently. No programme is hard-coded or pre-listed.

## What was built
- **Step 4, Overview** (`app/pages_index.py`, `app/overview.py` pages_html, `app/patterns.py` proof):
  - a pages table across programmes with filters (programme, type, status, search) and "Show all"; by default only relevant pages;
  - open items attached to the page they name;
  - "Waits for you" decided in place (Approve / Reject / Comment with a reason; "Close as known gap" for a missing fact);
  - every pattern opens its proof.
- **Step 5, Page workspace** (`app/page_checks.py`; mock `docs/mockups/page_tree_workspace_v1.html`, approved: "Yes, failed first"):
  - the page tree as left navigation; a programme node shows an aggregate only;
  - per-page check rows (failed → not run → score notes → passed) with why, evidence, auto-fix history and what happens next; Lighthouse is a row on every page;
  - buttons say exactly what they do; one-page rebuild and re-check are "not available yet" (Page builder).
- **Step 6, Request chat** (`app/request_agent.py`, Sonnet via `config/models.yaml` request_agent):
  - new or improve; finds a page by URL or search; values only from `config/page_types.yaml` inputs; never facts; summary plus an explicit Save;
  - an improve wish is saved as a brief `instructions:` entry (`app/briefs.py add_instruction`) and logged as the user's decision;
  - saving a new page waits for the Page builder's registry.
- **Step 3**: `tests/test_sixth_programme.py` renders every screen for a made-up programme through `WORKBENCH_ROOT`.

## What the user / reviews corrected
- The user: "go back to the drawing board": the v3 page mock was dropped; Control regrouped into Part 1.
- Code reviews (4 rounds) found real issues, each fixed with a planted test, among them:
  - page links lost their page id;
  - stale pages hidden;
  - a reason carried over to another card;
  - "Approve" on a missing fact;
  - score notes shown as "fail";
  - pasted URLs never matched;
  - number and price words passing as wishes.

## Open issues
- The page registry (Page builder): switch pages_index over; enable "Save this new page" and new programmes from the chat.
- One-page rebuild / re-check commands (Page builder).
- A brief with only `instructions:` makes the run print "BRIEF REFUSED" (pipeline/brief_source.py; harmless, misleading).

## Time spent
About 3 hours.

# 2026-12-01 · Workbench v1 (moved earlier) (test run)

**Goal:** a plain local UI so Stefan can follow the pipeline and review it, from now on, instead of waiting for Phase 9.

## What Stefan decided / corrected
- Build the UI earlier, with review + Run buttons in v1 (handover §10 "Workbench v1" added before Phase 2; Phase 9 completes it).
- Added: a **full page preview** of every snapshot, with check hits highlighted.

## What the agents did
- **Main session (Opus):** plan; `app/data.py` (files only, no Streamlit), `app/main.py` (screens: Overview, Sources & preview, Checks, Review decisions, Gaps, Docs); `hits` field on text checks for highlighting; ran it in the browser pane.
- **spec-guardian:** plan check (reorder needs Stefan's OK, one decisions file, fetch must ask before overwriting, gaps screen, no invented test-result file); done-check: met.
- **test-engineer:** ~45 tests before the code (data layer, hits, smoke test per screen) incl. planted errors (edited snapshot, path traversal, scripts/onclick in preview, marks inside attributes, invalid review input, run kind with "/").
- **code-reviewer:** 1 blocker (preview still allowed `javascript:` links, iframes, forms, meta refresh) + should-fix (decision not tied to snapshot version, one bad file crashed a screen, overlapping runs, checks re-ran every click). Tests first (12 failing), then fixed.
- Live check in the browser: 28 snapshots listed; Soziale Arbeit hub preview with iu.de styles and "absolut krisensicher" highlighted; reject without reason refused, nothing written; "Run tests" → 180 passed and saved. Not tried live: saving a real decision (to keep Stefan's review log clean; covered by tests).
- Turned off Streamlit's usage statistics (`.streamlit/config.toml`) so nothing is sent out.

## Result
- `pytest`: 192 passed.
- Start: `.venv/bin/streamlit run app/main.py`

## Open issues
- Preview loads styles/images from the live iu.de site (not offline); a phrase split across two HTML tags is not highlighted.
- Run history keeps only the latest run per kind.
- Reviewer name and review classes are in code, not config.
- Checks cache refreshes when a snapshot changes, not when `config/text_rules.yaml` changes (restart the app after editing rules).

## Time spent
TODO: Stefan to fill in.

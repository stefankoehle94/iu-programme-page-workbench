# 2026-12-02 · Freshness loop ("Pages daily, volumes monthly")

**Goal:** saved pages and keyword volumes get re-checked; only what changed is rebuilt. Task from Control, built in the Phase 7 session.

## What Stefan decided
- "Pages daily, volumes monthly" (via Control).
- Change before coding: "The page should not change every 24h by default." → `auto_refresh: false` by default, switchable globally or per programme; a one-off check always works; a released page is never replaced silently (new version waits, `ready_to_publish`).
- Control decided: the `valid_until` hook for time-limited facts (written by IU · 2 Fact checking); `stale_data` exception kind added by IU · 1–3.

## What was built
- `pipeline/refresh.py`: `run_refresh`, `last_checked`, `promote_version`, CLI `python -m pipeline.refresh [--programme <slug>] [--force]`.
- `config/refresh.yaml`: `auto_refresh`, `programmes.<slug>.auto_refresh`, `pages_max_age_hours: 24`, `volumes_max_age_days: 30`, `volume_refresh`, `volume_retry_days: 7`.
- `make refresh`, `docs/refresh.md` with a launchd template (not installed).
- It calls the existing `pipeline.run fetch` and `pipeline.run create`; no other code was edited.

## What the agents did
- **test-engineer:** wrote 41 tests and 5 planted files before any code; the tests failed on the missing module first. The spec change (off by default, keep the released page) was folded in before coding.
- **Deliberate breaks:** 5 guards broken; one (a page rebuild adding a paid volume call without approval) was not caught → test added.
- **code-reviewer:** 8 findings, all fixed with a test each. Main ones:
  - the live page lived only in memory during the rebuild, and the build deletes it first → on-disk backup plus restore in `finally`; `report.json` is kept with it;
  - a change was forgotten if the rebuild failed or the programme was off → `pending` per programme until a rebuild succeeds;
  - a fetch crash stamped every source as checked → now stamps only if the fetch ran through; a one-off check stamps only its own sources;
  - the spend cap is per programme, not per run → named so in config and docs (open for the user to confirm);
  - a failed paid attempt would repeat daily → 7-day wait; the volume exception is logged once while open;
  - `promote_version` now archives the old page and validates names.
- **Real run:** `make refresh` with the default (off) fetched and rebuilt nothing and logged "skip: auto_refresh off" for all 5 programmes; the demo log lines were removed again.

## Results
- `pytest`: 2,214 passed, 5 failed. All 5 failures wait for `stale_data` in `EXCEPTION_KINDS`; with it added locally, all 52 refresh tests pass.

## Open issues
- `stale_data` exception kind (IU · 1–3). Until then a fallback logs `stale_data_pending`.
- `valid_until` on time-limited facts (IU · 2).
- Spend cap per programme vs. per run: the user to confirm.
- Scheduler install needs the user's OK (Control asks).
- With auto_refresh off, each scheduled run still logs one "skip" per programme per day.

## Time spent
About 1.5 hours.

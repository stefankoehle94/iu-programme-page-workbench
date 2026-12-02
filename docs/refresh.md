# Freshness loop (Stefan 2026-12-02: "Pages daily, volumes monthly")

Saved pages and keyword volumes get old. The freshness loop re-checks them and rebuilds only what changed.

## Off by default
A finished page should not change on its own. `auto_refresh` in `config/refresh.yaml` is `false`.
- Switch on for all programmes: `auto_refresh: true`.
- Switch on (or off) for one programme: `programmes: {<slug>: {auto_refresh: true}}`. The per-programme value wins.
- The Workbench reads and writes these same keys.
- Switched off, a scheduled run does nothing for that programme; the run file (`data/runs/refresh_<time>.json`, `skipped_off`) notes "auto_refresh off". The decision log stays quiet: it only gets real checks, rebuilds and exceptions.
- A one-off check always works: `python -m pipeline.refresh --programme <slug>` (fetches now, even if checked recently).

## What one run does (programmes switched on)
1. **Pages (24 h):** if any saved source was last checked more than `pages_max_age_hours` ago, run `python -m pipeline.run fetch` once. Its `CHANGED` lines say which pages differ; `FAILED` pages keep their old "last checked".
2. **Rebuild only what changed:** a changed programme page → that programme; a changed IU-wide or independent page → every programme that is switched on; a fact whose `valid_until` date has passed → that programme. Rebuild = `python -m pipeline.run create --programme <slug>`. Unchanged programmes cost nothing.
3. **Keyword volumes (30 days):** volumes older than `volumes_max_age_days` are refreshed only if `volume_refresh.approved: true` and `approve_usd` is set (the existing paid path with its budget caps). `approve_usd` is the cap **per programme** in one run; after a paid attempt the loop waits `volume_retry_days` (7) before trying again for that programme. Otherwise the loop logs an exception "volumes older than 30 days" (`stale_data`) and spends nothing. A page rebuild never adds a paid volume call on its own.
4. **A change is never forgotten:** fetch reports a change only once, so changed sources are kept per programme in the state file (`pending`) until a rebuild succeeds; this also holds for programmes that are switched off. A failed rebuild logs `step_failed` and is retried next run. Sources are stamped "checked" only if the fetch ran through, and a one-off check stamps only that programme's and the IU-wide sources.
5. **The released page stays:** if a rebuild gives a different `default.html` or `page.json`, the new files go to `data/pages/<slug>/versions/<UTC time>/` and the current page (with its `report.json`) is put back unchanged. Before the build, the live page is copied to `versions/.live-<time>/` on disk, so even a crash in the middle cannot lose it. A `ready_to_publish` exception asks the user to publish. `promote_version(slug, version)` in `pipeline/refresh.py` swaps it in (the old page is archived under `versions/<time>-replaced/`) and logs `who: user, action: publish`. A first build (no page yet) stays in place.

## Where it is logged
- Decision log `data/decisions/<slug>.jsonl`, step `research`, subject `refresh:<slug>`: `skip`, `rebuild`, `exception` (`ready_to_publish`, `stale_data`), `publish`. Evidence holds the changed sources, expired facts, old volumes and the thresholds used.
- One file per run: `data/runs/refresh_<UTC time>.json`.
- Last checked per programme: `data/refresh/last_checked.json`; read it with `last_checked(slug)` in `pipeline/refresh.py`.

## Scheduling (not installed automatically)
Run by hand: `make refresh`. To run it daily on macOS, the user can install this launchd job. Installing it needs the user's OK.

1. Save as `~/Library/LaunchAgents/de.iu-workbench.refresh.plist` and replace `/PATH/TO/REPO`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>de.iu-workbench.refresh</string>
  <key>WorkingDirectory</key><string>/PATH/TO/REPO</string>
  <key>ProgramArguments</key>
  <array><string>/usr/bin/make</string><string>refresh</string></array>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>/PATH/TO/REPO/data/runs/refresh_launchd.log</string>
  <key>StandardErrorPath</key><string>/PATH/TO/REPO/data/runs/refresh_launchd.log</string>
</dict>
</plist>
```

2. Load it: `launchctl load ~/Library/LaunchAgents/de.iu-workbench.refresh.plist`. Stop it: `launchctl unload` with the same path.

Rebuilds call Claude Code (`create`), so the Mac must be on and logged in to Claude Code at that time. With `auto_refresh` off everywhere, the job runs but does nothing.

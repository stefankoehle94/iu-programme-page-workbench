# Lighthouse on every page (user request 2026-12-02)

Lighthouse (Google's page checker) rates every built page for **performance, accessibility, best practices and SEO**, on **mobile and desktop**, plus three speed numbers: LCP (largest content shown), CLS (layout shift) and TBT (blocking time). It runs only on this computer.

## Run it
- Once: `make setup` installs Lighthouse from `package.json` (pinned 13.6.0, `npm ci`, nothing global). It uses Playwright's Chromium (or `$CHROME_PATH`).
- All pages plus today's iu.de pages: `make lighthouse`.
- One programme: `python -m pipeline.lighthouse --programme <slug>` (add `--before` for its iu.de pages).
- About 20 seconds per page and form factor.

## What it checks
- Every `data/pages/<slug>/**/default.html` (not `versions/`), served by the local server at `/audit/<slug>/<path>/` **exactly as built**: no case-study banner, no tracker, no `noindex`. Our test pages carry `noindex` on purpose; left in, it would fail Lighthouse's SEO "is-crawlable" audit on every page.
- Result next to the page: `lighthouse.json` with `results.mobile` / `results.desktop`: `scores`, `metrics` (`lcp_ms`, `cls`, `tbt_ms`) and `failing` audits, each with a plain-words line and `fixable` (true when we can fix it in our own HTML: alt text, meta description, contrast, link text, heading order, image sizes, …).

## The check
`pipeline/checks/lighthouse.py` → `check_lighthouse(load_result(page_dir), cfg)`, a normal check result (pass / fail / not run).
- Thresholds in `config/lighthouse.yaml` (start: performance 0.9, accessibility 0.95, best practices 0.9, SEO 0.95, LCP ≤ 2500 ms, CLS ≤ 0.1, TBT ≤ 200 ms), for every form factor.
- No result, or a run that failed, means **not run**, never a pass.
- Issues name the form factor, the category or metric, its value and the threshold, then up to 5 failing audits in plain words (fixable first).
- `check_kind: score` for now (reports, does not block). Wiring into the build and the self-fix loop: Page builder.

## How to read the numbers: lab estimate, not real readings
Everything here is measured **on this computer** ("lab estimate, local"). That is fine for some numbers and skewed for others:
- **Fair to compare:** SEO, accessibility, best practices, **page weight** (`weight_kb`) and **number of requests** (`requests`). They depend only on the page itself, not on where it is served.
- **Skewed:** the performance score, LCP and TBT. Our page is served locally with everything in one file; the iu.de copy has its scripts (tracking, chat, consent) removed. Both look faster than they would live. For mobile, Lighthouse simulates a slow 4G phone for both, which narrows the gap but does not remove it.
- **In a real setup** the page is hosted, and these become **actual readings**: Lighthouse on the live URL, plus field data from real visitors (Core Web Vitals, e.g. from the Chrome UX Report or the site's own real-user monitoring).
Every result file carries this explanation under `measurement` (from `config/lighthouse.yaml`), so the Workbench and the compare table can show it next to the numbers.

## Before vs new
Today's iu.de hub and study-model pages are checked the same way from their **saved snapshots, served locally with scripts removed** (the user's choice: no live iu.de audits). Results: `data/baseline/lighthouse/<source id>.json`, labelled **"snapshot, scripts removed"**. Without IU's scripts (tracking, chat, consent) the old page looks faster than it really is; every comparison must show that label.

## Limits
- Locally there is no favicon; the server answers `/favicon.ico` with an empty response so audits don't log an error a real host wouldn't have.
- Performance numbers depend on how busy the computer is; scores move by a few points between runs. `make reproduce` therefore ignores the numbers in `lighthouse.json`.
- Lighthouse simulates a mid-range phone on a slow network for "mobile"; desktop uses Lighthouse's desktop preset.

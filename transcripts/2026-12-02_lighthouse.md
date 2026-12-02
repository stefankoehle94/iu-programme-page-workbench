# 2026-12-02 · Lighthouse on every page

**Goal (user):** "add lighthouse to the checks to support the SEO and performance checks, run it on every page locally". Task from Control, built in the serving session.

## What the user decided
- Before vs new: audit the **saved iu.de snapshot locally, scripts removed**, no live iu.de audits.
- "Make it clear, but explain that in a real scenario it would be actual readings" → every result carries a `measurement` note (lab estimate, local; which numbers compare fairly; what a hosted setup would measure). Page weight and request count added as hosting-independent numbers.

## Agreed with other sessions
- **Page builder:** `check_kind: score` (machine-load dependent, doesn't block); hook = one tree-level step after `build_tree`, not per round; it calls `audit_built_page(root, slug, rel)` and `check_lighthouse(load_result(page_dir), cfg)`; only `fixable: true` audits go to the reviser; image/CSS/size audits are `fixable: false` with the owner named (image pipeline, design system, page template).
- **IU · 1–3:** shape fits the Workbench check bar; "snapshot, scripts removed" and the lab note shown next to the numbers.

## What was built
- `package.json` / `package-lock.json`: `lighthouse` 13.6.0 pinned (dev dependency, `npm ci` in `make setup`), runs with Playwright's Chromium.
- Local server: `/audit/<slug>/<path>/` (page exactly as built: no banner, tracker or noindex), `/audit-snapshot/<source id>/` (iu.de copy, scripts removed), `/favicon.ico` → 204.
- `pipeline/lighthouse.py` (runner, `make lighthouse`), `pipeline/checks/lighthouse.py` (check), `config/lighthouse.yaml` (thresholds, fixable audits, lab note, time budget), `docs/lighthouse.md`.
- `config/reproduce.yaml`: Lighthouse numbers ignored, errors still compared.

## What the agents did
- **test-engineer:** 57 tests and 5 fixture reports before any code; they failed on the missing module first.
- **Deliberate breaks:** 15 guards broken one at a time (missing file passes, errored run ignored, threshold ignored, versions/dot folders served, noindex on audit route, stale result, batch abort, no time budget, vacuous pass, symlink served, …); each made a test fail.
- **code-reviewer:** no traversal or false pass found; 6 smaller findings, all fixed: a result from an older page version still passed (now page fingerprint → "not run: stale"); a hung run could leave Chrome running (process group kill) and had no overall budget (45 min); one exception aborted the batch; `make lighthouse` exited 0 on failures; empty config lists gave a vacuous pass; reproduce ignored errors too.
- **Real runs** on 15 built pages and 15 iu.de copies (results in the transcript's Results section).

## Results
- `pytest`: 3,752 passed.
- Final run: 14 of 15 built pages meet every threshold; Soziale Arbeit top page mobile performance 0.88 (< 0.9).
- Page weight (fair to compare): our Psychologie top page 367 KB in 8 requests; the iu.de copy 8.2 MB in 26 requests, even with its scripts removed.
- iu.de copies: SEO 0.63 on every study-model page, because iu.de's own pages carry `noindex`; best practices 0.92; mobile performance 0.60–0.90 (scripts removed, so better than real).

## Open issues
- Page builder wires the tree-level step and the reviser input; IU · 1–3 builds the display.
- Performance numbers are lab estimates on this computer; real readings need a hosted page plus field data.

## Time spent
About 2.5 hours.

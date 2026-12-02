# Keyword service: how it works, volume data, the loop after go-live

Status: DRAFT 2026-12-02 (keyword session). Code: `pipeline/keywords/`. Rules: `docs/seo_rules.md`.

## What one run does (step 4 of the Workbench)

1. **Candidates** from `config/keyword_templates.yaml` (search phrase patterns per topic and
   search intent) plus the FAQ questions IU's own programme pages already ask (snapshots).
2. **Backing:** a candidate counts only if the facts it needs exist with an allowed status
   (`config/build.yaml` `allowed_statuses`). No fact → no keyword. It is logged as a `gap`.
3. **Volume** through a provider. Today: `NoVolumeProvider` (`volume: null`,
   `volume_source: "none"`). The code refuses any number from the "none" provider.
4. **Pick** (no human approval): 1 primary (title), the best keyword per section (secondary),
   then long-tail keywords incl. FAQ questions. Ranking: search intent first (transactional >
   commercial > informational/navigational), then how many facts back it, then volume once a
   provider is connected.
5. **Log** every pick and gap in `data/decisions/<slug>.jsonl` (`pipeline/decisions.py`,
   step `seo`, who `pipeline`), with the reason and the evidence (fact ids, score, volume).
6. **Write** `data/keywords/<slug>.json` (shape agreed with the page builder). It is validated
   before writing; a bad file is never written.

Run: `.venv/bin/python -m pipeline.keywords <slug>`

Log actions (step `seo`): `pick`, `gap` (no usable fact), `skip` (backed but below the limits),
`drop` (picked before, no longer a candidate). The log is written only after the file passed its
check, so log and file never disagree. A rerun with unchanged inputs writes nothing new.

Note: `data/keywords/<slug>_<timestamp>.json` files are runs of the older Workbench suggester
(`app/keywords.py`, list of rows). The service output is `data/keywords/<slug>.json` only.
`config/keywords.yaml` (manual brief) is not read by the service.

Known gaps in the templates (logged per run): `bafoeg_eligible` (no fact states BAföG
eligibility; a "BAföG check" tool is not one), `berufsbegleitend` in `study_models` (the IU page
says "Berufsbegleitend", but no fact was extracted for it).

## GAP: no search-volume source connected

Without real volume data the ranking uses intent and fact backing only. Options for the user
to choose (prices as found on 2026-12-02, check before buying):

| Option | What it gives | Cost | Setup |
|---|---|---|---|
| Google Ads API, Keyword Planner (`GenerateKeywordHistoricalMetrics`) | Google's own monthly volume ranges for Germany, up to 10,000 keywords per call | Free API; needs a Google Ads account. Exact volumes may need an account with ad spend, otherwise ranges (not verified) | Google Cloud project with Basic access (application form, brand verification), OAuth. Days to weeks for approval |
| DataForSEO, Google Ads search volume | Same Google Ads data via a paid API, any location incl. Germany | Pay as you go: about $0.06 per task (up to 1,000 keywords, 1–3 h) or $0.09 live; free sandbox | Account + login/password in `.env`. Hours |
| SISTRIX | German market tool with its own volume data | Subscription from about €119/month; keyword volume calls cost no API credits | Account + API key in `.env`. Hours |

Recommendation (for the user to decide): DataForSEO for this case study (cheapest, quickest, pay per use); Keyword Planner
if IU already runs Google Ads. Plugging one in = one new class with `name` and `lookup()`.

Sources: https://developers.google.com/google-ads/api/docs/keyword-planning/generate-historical-metrics,
https://developers.google.com/google-ads/api/docs/access-levels, https://dataforseo.com/pricing/keywords-data/google-ads,
https://www.sistrix.com/pricing, https://www.sistrix.com/api/

## DataForSEO (chosen 2026-12-02, account holds $1)

- Endpoint: DataForSEO Labs keyword overview, live (Germany 2276, German), one request per run
  with all keywords. Price estimate $0.012 + $0.00012 per keyword (config/keyword_volume.yaml).
- Only fact-backed keywords are looked up (primary candidates first, at most 20).
- Hard caps: $0.50 in total, $0.05 per call; a call that would pass a cap is not sent (logged).
  Spending is recorded before the call ("pending, assumed charged"), then corrected with the real
  cost from the response. A real cost above 1.5x the estimate blocks further calls until the
  price in the config is fixed.
- Ledger and cache live in the main checkout (git-ignored), shared by all worktrees. Cached
  answers (incl. "no data") are reused for 30 days, so a re-run costs $0.
- `--volume dry-run` shows the keywords, the estimate and the budget left, and calls nothing.
  `--volume live --approve-usd <amount>` runs only if the estimate is within the approved amount.
- Credentials: DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD from .env (this checkout, else the main one).

## The loop after go-live (design only; scheduling is Phase 10)

Each scheduled run (proposal: weekly) does the normal run above, plus:

- **Inputs added:** page performance per keyword/entry intent from Phase 7 tracking
  (CTA rate per entry intent), later Google Search Console (queries, impressions, clicks,
  position per page). New or changed facts since the last run.
- **New suggestions:** queries from Search Console that reach the page but are not in the
  keyword file become candidates (still need fact backing).
- **Re-rank:** conversion signal joins the score. A keyword whose entry intent converts
  above the page average moves up; one with traffic but CTA rate far below average is
  proposed for removal (decision `action: drop`, with the numbers as evidence).
- **Changes are decisions:** every add/drop/re-rank is a logged decision (step `seo`).
  The page builder rebuilds the page when the keyword file changes.
- **Exceptions to the user only** (proposal, for the user to confirm): a primary keyword change, or a high-intent keyword that
  stays a gap because a fact is missing (asks the facts step / the user for the fact).

Input shape expected from Phase 7 (to agree with that session):
`data/tracking/<slug>/keyword_performance.json` →
`[{"keyword" or "entry_intent": str, "visits": int, "cta_clicks": int, "period": "YYYY-MM-DD/YYYY-MM-DD"}]`.

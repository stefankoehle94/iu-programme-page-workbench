# 2026-12-04 Source evals (Control task, the user's decision)

**Goal:** the user: "I dont want to approve much, build in a list of evals that approve it". A new
source host is approved as tier 2 when it passes six fixed evals; the user sees the result and
can overrule.

**Built**
- `config/source_evals.yaml` (words only) + `pipeline/source_evals.py`: evals publisher, kind,
  trust_chain, no_user_content, technical, fit; `evaluate_host` (pure), `run_host_evals`
  (fetch_all, host allowed for that call only, snapshots in data/source_evals), `record`
  (data/sources/host_evals.json + one decision per eval, slug `_sources`, who pipeline),
  `with_approved_hosts` / `sources_config`, `results`, `overrule`, `refresh` / `refresh_all`,
  `evaluate_new_host` (the one entry point).
- Wired the merged config into run.py `_load("sources.yaml")`, research, discover, facts,
  fact_decide, questions. CLI `python -m pipeline.run source-evals`.
- Tests: approve kmk, BA, Wissenschaftsrat, fbts-ev.de; reject gutefrage, studis-online,
  fernstudi (forum), studycheck (rating), a private university, a blog; one planted error
  per eval; end to end through the fact gate; conftest keeps tests off repo data.

**Engineering calls (logged in the plan):** IU's own pages don't vouch for outside hosts;
licence default "Zitat mit Quellenangabe"; a reject marker beats a public word; an approved
host proves only what its fit eval showed; re-run when the Impressum text changes.

**Open:** Build's term research and `pipeline/build/*` still read config/sources.yaml directly;
they should call `sources_config()` and `evaluate_new_host` (Build's files).

**Add-on (Control, the user: "track the checks somewhere so they can be reviewed and maybe
edited"):** every eval's rule data and a one-line plain description now live in
config/source_evals.yaml (evals list with id + description, required items, allowed/blocked
kinds, vouching tiers, https, field fit words). Results per host in data/sources/host_evals.json
(per-eval pass/fail + snippet + date, decision, overrule). Tests prove editing the yaml changes
the result (blocked kind added, required item added, eval switched off).

**Code review (10 findings, all fixed with planted tests):** overrule kept on re-run; overrule
never adds an IU field; host spelling variants of a forum stay forums; a redirect to another
host is not used; kind read from the Impressum only (not the page title); generic study words
no longer make an e.V. "in the field"; more commercial forms; "staatlich anerkannte Hochschule"
= private; fit needs a field word; malformed results file ignored; a fit-only failure keeps the
earlier evidence; a lost Impressum is re-evaluated.

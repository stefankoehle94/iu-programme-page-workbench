# Reproducible runs (Phase 10, 2026-12-02)

One command builds every page; a second run gives the same result.

```bash
make setup          # once: venv, packages, browser
make create-all     # Create page for every programme in config/programmes.yaml
make reproduce      # runs create-all twice in a temporary copy and compares
```

## What one run does, per programme

| Step | Command | Deterministic because |
|---|---|---|
| Research | `pipeline.run fetch --programme <slug> --reuse` | An intact saved snapshot is reused; only missing or broken pages are downloaded. `create --refresh` downloads everything; a page that changed is listed as `CHANGED … (needs update)`. |
| Facts | `pipeline.run facts --programme <slug>` | Every model answer is stored in `data/cache/llm/` (key = model + prompt + input + answer format). The same request gets the stored answer. Gates and decisions are code. |
| Images | `pipeline.images.select --programme <slug>` | Rule-based selection (Design system). Until that command exists, the run uses the image sets already in the repository and logs that as a decision. |
| Keywords | `pipeline.keywords <slug>` | Default: cached search volumes only, no paid call. A paid call only with `create --volume live --approve-usd N`; over the cap = `budget_cap` exception. |
| Write | `pipeline.run build --programme <slug>` | Writer, judge and reviser answers come from the same cache; checks are code. |
| Release | read from `data/pages/<slug>/report.json` | Fixed rule: all hard checks pass and score ≥ `target_score`. |

One programme stopping (exception) or crashing does not stop the others. Each run writes a
summary to `data/runs/create-all_<time>.json`.

## The check

`python -m pipeline.reproduce` compares the files in `config/reproduce.yaml` (facts, keywords,
pages, reports, decision log) after run 1 and run 2. Only run times and ids derived from them
may differ. `fetched_at` is checked on purpose: it changes only if a page was downloaded again.
A new decision-log line in run 2 counts as a difference. Exit 0 = reproducible, 1 = differences
(each file named with the first differing field), 2 = not run (a run crashed, or no watched
file exists: comparing nothing is never a pass).

**Limit of the cache:** a request that is exactly the same gets exactly the same answer, also
when a retry would have helped. Errors and answers without the required format are never
stored, so only a well-formed but wrong answer sticks. To ask again, delete that file in
`data/cache/llm/` (or the whole folder for a full fresh run). `create --refresh` re-downloads
pages; it does not clear the model cache. The extractor also keeps its own older cache in
`data/facts/raw/` (same idea, one level up).

What git holds so a fresh clone reproduces: snapshots, the model-answer cache
(`data/cache/llm/`), facts, keyword files with their volumes. Not in git: the raw paid
search-volume responses (`data/keywords/volume_cache/`) and the spend ledger.

## What still needs a person

1. **Publish:** a released page waits for the user's OK (`ready_to_publish`).
2. **Exceptions:** a top fact is missing; a conflict the rules can't settle; a check still fails
   after `max_rounds`; a step failed; a paid volume call over the cap.
3. **Paid search volume:** only with the user's approval flag and cap.
4. **A new programme:** someone defines it (name, degree, IU page), in `config/programmes.yaml`
   or in the Workbench.
5. **Hand-saved pages:** any page in `config/sources.yaml` `hand_saved_pages` (sites the
   pipeline may not request) must be saved by a person, then `pipeline.run import-source`.
6. **A Claude Code login** when a model answer is not in the cache yet (new programme, changed
   prompt or source). With a full cache, no login is needed.

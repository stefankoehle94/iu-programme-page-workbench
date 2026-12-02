# 2026-12-02 · Step 4: keyword service (pipeline part)

**Goal:** per programme page, find keywords by topic and search intent (incl. high-intent long
tail), backed only by usable facts, with search volume through a pluggable provider (none
connected: gap), picked by the pipeline with logged reasons; output the keyword map the page
builder reads. Start with Soziale Arbeit.

**Built**
- `docs/seo_rules.md`: SEO + AI-answer (AIEO) content rules with Google sources; most are house
  rules because Google says AI features need no extra optimisation. FAQ rich results ended
  2026-05-07; FAQ section kept for visitors and AI answers.
- `pipeline/keywords/`: candidates (templates + FAQ questions from own snapshots), fact backing
  (`is_usable_fact` = one switch), `NoVolumeProvider` + `apply_volumes` (refuses invented
  numbers), pick (1 primary, best per section, long tail), `run_keywords` (plans decisions,
  checks the file, then logs and writes), `validate_keyword_file`. CLI `python -m pipeline.keywords <slug>`.
- `config/keyword_templates.yaml` (DRAFT): 28 German search patterns with intent, target, needs.
- `docs/keyword_loop.md`: how a run works, 3 volume source options (Keyword Planner,
  DataForSEO, SISTRIX), design of the loop after go-live (Phase 10).
- Output: `data/keywords/soziale-arbeit.json` (12 keywords), decisions in
  `data/decisions/soziale-arbeit.jsonl` (pick 12, gap 24, drop 2).

**Corrected along the way**
- Stefan redefined the task mid-planning (intents, volume, conversion long tail, continuous loop);
  Control relayed the file contract and the FAQ approval.
- Real run found: missing topic in config; a "how long" FAQ backed by an exam fact (hints now
  name the answering field); "teilzeit" looked at the wrong field.
- Code review: "neben dem Beruf" and "BAföG" keywords were promises no fact makes → now gaps;
  log was written before the file check → now check first; backed-but-unpicked now logged as
  `skip`; hints match word starts; FAQ wording fixed; rerun keeps `decided_at`.

**Open**
- No volume data source (user to choose). Only 4 of 15 fact fields usable for Soziale Arbeit →
  cost, admission, duration, recognition keywords are gaps until facts are accepted.
- Handover §10 lines 359–360 and the `config/keywords.yaml` header still describe manual
  approval; old `app/keywords.py` flow and the app's keyword score read `config/keywords.yaml`.
  Not my files: sent to Control.
- Phase 7 input shape for the loop to agree; only one programme run so far.

**Tests:** 735 passed (64 in `tests/test_keywords_service.py`, most planted errors).
**Time:** about 2.5 hours.

## Later the same day: DataForSEO volumes and user overrules

- Facts re-run on main's auto-decided facts: 16 keywords, keyword gaps 24 → 2 (berufsbegleitend, BAföG eligibility).
- DataForSEO provider (Stefan chose it; $1 on the account): one call per run, only fact-backed
  keywords, caps $0.50 total / $0.05 per call, cost counted before the call, cache 30 days,
  dry run first, live needs --approve-usd. First live call approved by Stefan in this window:
  real cost $0.0132 (estimate $0.0144); "soziale arbeit studieren" 18,100/month.
- Free default run now uses saved volumes (cache only); it had overwritten paid volumes with null.
- User overrules (drop / keep_as_primary / keep_as_secondary) from the step 4 screen are binding
  on every re-run; a kept keyword without a fact becomes an unresolved_conflict exception.
- Corrected by code review: paying twice on a bad API value, per-worktree spend record, two
  "keep as primary" overrules crashing every run, false drop lines, free run crashing on a broken ledger.
- Tests: 1015 passed. Time: about 3 more hours.

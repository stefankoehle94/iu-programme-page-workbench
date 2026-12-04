# 2026-12-04 Core evals for facts: E3, E4, E5, E9 (Control task; the user approved "All core evals")

**Goal:** fewer human interventions (docs/reviews/2026-12-04_eval-coverage.md).

**Built**
- E3 conflict rules (`fact_decide._settle`, config `conflict_rules`): same_page_newer →
  model_specific → page_order → tier_order → newer_date. Only same tier, same day, real
  contradiction reaches the user. A general fact that loses to a model fact is kept for the
  other models (`superseded_for`). 9 labelled cases + switch-off proofs.
- E5 snapshot quality (`pipeline/snapshot_quality.py`, config/snapshot_quality.yaml): error
  page, cookie wall, too short, no main content → once more with the browser → still bad: not
  saved, earlier snapshot kept, failure logged. Main fetch passes the config; other callers
  opt in. All saved real pages and real fixtures pass (no false rejects).
- E9 change significance (`pipeline/change_significance.py`, config/refresh.yaml): fetch keeps
  previous_text.txt; refresh skips cosmetic changes (dates, times, years, tracking ids),
  rebuilds on a lost fact quote or other text; each call logged (`change:<sid>`).
- E4 extractor evals (`pipeline/extractor_evals.py`, labels for Soziale Arbeit Fernstudium and
  Psychologie hub): precision/recall; `python -m pipeline.run extractor-evals` records the
  real run; the suite fails when prompts/extractor.md changes without a fresh run or the run is
  below config (0.8 / 0.8).

**Corrected on the way:** the first real run scored 0.47 / 0.64. The cause was my labels, not
the extractor: it split duration and price per time model (36/48/72 Monate; 351/308/235 €),
all true page facts. Labels now hold one label per time model; thresholds unchanged. Result:
1.0 / 1.0 (two pages only: a small sample).

**Open:** discover and Build's term research call fetch_all without `quality=`; Build's
callers can opt in.

# 2026-12-02 · Phase 2f: Master admission field (fields per degree)

## Goal
Phase 5's offline Master test stopped every Master page: admission_abitur (a Bachelor rule) is a top fact and is always a gap for a Master. The user chose option A: fields per degree.

## What was built (branch `claude/fact-sources-browser`)
- `config/fact_fields.yaml`: new field `admission_first_degree` ("Zulassung mit erstem Hochschulabschluss", authority iu, high risk, Master only, stands in for admission_abitur); admission_abitur and admission_ohne_abitur are Bachelor only (`degrees`); `degree_levels` {bachelor: B., master: M.}. An unknown degree (MBA, Diplom, LL.M., M.Eng.) gets every field.
- `pipeline/facts.py`: degree_level, fields_for_degree, top_facts_for (a top fact that does not apply is replaced by the field that stands in for it). The facts run uses them for extraction, gaps, decisions and top-fact exceptions. The summary shows "n/a" for fields that do not apply. An old fact for a field that no longer applies is dropped as "does not apply to this programme's degree".
- The "Master mentioned on a Bachelor page" warning uses the same degree levels.
- "Complete" now means: every field that applies to the programme's degree is a fact or a listed gap.

## Tests
`pytest`: 3102 passed. Planted: a Master without a first-degree fact gets that gap + a top-fact exception and no Abitur gap; a Bachelor never gets a first-degree gap; MBA falls back to all fields; an old Abitur fact on a Master is dropped with a clear reason. Each new rule switched off once: its test failed.

## Needs other owners (sent to Control)
- Page builder: pipeline/build/loop.py ~442 must read the top facts per degree; config/build.yaml admission section must list admission_first_degree and pipeline/build/inputs.py page_gaps must skip fields that do not apply. Until then Master pages still stop.
- Handover (IU · 1–3): "complete" wording.
- Keywords: config/keyword_templates.yaml ties Abitur keywords to admission_abitur; a Master would get unmet needs.

## Open issues
- LL.M. / M.Eng. do not match "M." and fall back to all fields; add prefixes when such a programme appears.

## Time spent
About 1 hour.

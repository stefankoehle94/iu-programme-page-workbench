# Decision log format (2026-12-02)

The pipeline decides by itself and writes down why. The user only gets exceptions and the final publish, and can overrule any decision afterwards. Every step that decides something (facts, keywords, page and variant release, A/B winner) writes to the same log.

- **File:** `data/decisions/<programme slug>.jsonl`, one JSON object per line, append only. Never edit or delete lines; correct a decision by appending an overrule.
- **Code:** `pipeline/decisions.py`. Use `append_decision(...)` to write (it validates and refuses bad entries) and `load_decisions(...)` to read. `latest(...)` gives the decision that counts now per subject. `open_exceptions(...)` gives what waits for the user.

## Fields

| field | required | meaning |
|---|---|---|
| `id` | auto | `d_` + 12 hex characters |
| `at` | auto | UTC time, `YYYY-MM-DDTHH:MM:SSZ` |
| `slug` | yes | programme, e.g. `soziale-arbeit` |
| `step` | yes | one of `define research facts seo write variants interact tracking` (the 8 Workbench steps) |
| `subject` | yes | what was decided: fact id, keyword, page or variant id, experiment id |
| `action` | yes | the verb, e.g. `accept`, `reject`, `gap`, `trim`, `pick`, `release`, `hold`, `winner`, `exception`, `resolve`; A/B (2026-12-02): `keep`, `would_promote`, `promote`, `restore` (who = user, overrules a `promote`) |
| `reason` | yes | one or two plain sentences that a non-engineer understands. Never empty. |
| `evidence` | yes | a dict of the data behind the decision (quote found, tier, scores, sample sizes, p-value…) |
| `who` | yes | `pipeline` (agent or coded rule) or `user` (overrule or exception answer). No personal names. |
| `overrules` | no | id of the earlier decision this one replaces or resolves (must exist) |
| `exception_kind` | for `action: exception` | one of the kinds below |

## Exception kinds (what waits for the user)

| kind | when |
|---|---|
| `hard_fail_3x` | a hard check still fails after `max_rounds` writer/reviser rounds |
| `top_fact_gap` | a fact in `top_facts` has no verified value |
| `unresolved_conflict` | sources disagree and the rules can't pick one |
| `ready_to_publish` | the page (or a refreshed version) passed everything and waits for the publish OK |
| `step_failed` | a Create-page step crashed or returned an error |
| `not_built` | a step the run needs is not built yet |
| `release_blocked` | the build could not release the page (e.g. score below target, a required check not run) |
| `budget_cap` | a paid search-volume call would go over the approved budget |
| `spend_approval` | a paid search-volume call is estimated and waits for the user's approval in the Workbench (amount, keywords) |
| `missing_facts` | top facts an IU source could state are still missing after research: ONE card asks the user for each; answers become brief facts, empty ones accepted gaps (2026-12-04). It does not stop the run: Write goes on and the card is an issue on the page (2026-12-07) |
| `stale_data` | search volumes older than 30 days without approval to refresh, or a fetch that keeps failing |

**User answers to a missing top fact** (Workbench, 2026-12-02), all `who: user`, `step: facts`:
- `resolve` with `overrules` = the gap's id: the user accepts the gap (the page builder then releases without it). A `release_blocked` with the same cause gets its own `resolve` with `evidence.same_cause_as`.
- `add_source` with `evidence.exception_id`, `source`, `url`: the user saved the proof page by hand; a Create run follows. The gap closes only if that source proves the fact.
- `wait` with `evidence.exception_id`: "check again later". The exception stays open; the card shows since when.

## Rules

1. **One line per decision.** For each subject, the latest non-exception line counts (`latest`).
2. **An exception stays open** until a later line names it in `overrules` (usually `action: resolve`, `who: user`).
3. **Thresholds** (release score, retries, A/B rule, top facts) live in `config/settings.yaml`. Copy the values you used into `evidence`, so a decision can be understood later even if the settings change.
4. **No personal data** in any field.

## Example

```json
{"at":"2026-12-02T10:00:00Z","slug":"soziale-arbeit","step":"facts","subject":"f_src_iu-de_bachelor_soziale-arbeit_price_Fernstudium-Vollzeit_1a2b3c","action":"accept","reason":"Quote found word for word on the programme's own official page; numbers match.","evidence":{"quote_found":true,"tier":1,"page_kind":"programme","numbers_missing":[]},"who":"pipeline","id":"d_0f3a9c2b1e7d"}
{"at":"2026-12-02T10:00:01Z","slug":"soziale-arbeit","step":"facts","subject":"next_degree","action":"exception","exception_kind":"top_fact_gap","reason":"No verified fact for 'next degree'.","evidence":{"field":"next_degree","sources_checked":17},"who":"pipeline","id":"d_7c1e..."}
```

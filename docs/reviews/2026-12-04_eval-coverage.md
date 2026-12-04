# Evals across the journey: coverage, gaps, proposals (2026-12-04)

Goal (the user): fewer human approvals and interventions. An "eval" here = a coded check or a labelled
test set that decides automatically, logs why, and only sends the user what no rule can decide.
Logged interventions so far (data/decisions): hard_fail_3x 4 · step_failed 3 · spend_approval 2 ·
top_fact_gap 1 · unresolved_conflict 1; plus Publish, missing-facts answers, rule proposals.

## Coverage today
| Step | Evals / checks today | Where the user still steps in |
|---|---|---|
| Define (chat) | brief value must be the user's words; English-only reply | name + degree (needed); missing-facts card |
| Research | step gate (hub or brief); source evals (building); hub discovery by name+degree | none (step_failed fixed) |
| Facts | quote word-for-word, shape gates, tiers, equivalent values auto-resolved, conflict_preferences | **unresolved_conflict**; missing IU top facts |
| Images | images_logged, image_alt | none, but a wrong picture isn't caught |
| Keywords | cache first, relevance by fact backing | **spend_approval** for every uncached call |
| Write loop | ~35 gates + judge (labelled judge evals, cache "not run"), sticky judging, term research, 6 rounds | **hard_fail_3x / stop card** when a check stays open |
| Release | fresh Opus check, release-worthy rule | Publish (stays the user's click, by decision) |
| Improve chat | wishes → rebuild; facts → research | **rule proposals** wait for approval |
| Refresh | 24 h pages, 30 d volumes | **stale_data** cards |
| Performance | Lighthouse check exists | **not run** (no Lighthouse installed) |

## Gaps and proposed evals (ranked by interventions saved)
| # | Eval to add | Where | Saves | Owner |
|---|---|---|---|---|
| E1 | **Loop regression evals**: a fixed set of planted failing pages (tone, readability, keywords, fact_once, SEO) that the writer/reviser must fix within the round cap; runs automatically when a prompt or rule changes, before any real build. A prompt change that makes a set fail is rolled back with the reason | Write loop | hard_fail_3x (top cause) | Build |
| E2 | **Judge eval auto-run**: the labelled judge set runs live on every judge-prompt change (subscription login, no spend); a drop below the pass rate blocks the prompt change | Write loop | wrong findings that trap the loop | Build |
| E3 | **Conflict resolution evals**: decide by rule before asking: same fact in other words (exists) → newer snapshot of the same page wins → model-specific beats general for that model → tier order. Labelled conflict cases test it. Only same tier, same date, real contradiction reaches the user | Facts | unresolved_conflict | Facts |
| E4 | **Extractor evals**: labelled facts for 2 programmes (precision/recall); runs on extractor-prompt change | Facts | missing/wrong facts → missing-facts cards, gaps | Facts |
| E5 | **Snapshot quality eval**: a saved page that is a cookie wall, error page or too short is refetched with the browser fallback automatically before it counts | Research | step_failed, empty facts | Facts |
| E6 | **Image fit eval**: picture belongs to this programme/model (source page + IU alt text match the slot topic); a mismatch takes the next candidate or leaves the slot empty | Images | wrong pictures (the BWL stop) | Build |
| E7 | **Rule-proposal replay eval**: an "every page" rule from the improve chat is replayed on 2 programmes' saved pages; if all checks stay green or improve and no fact rule breaks → applied automatically, logged, one-click revert. Otherwise it waits | Improve chat | rule-proposal approvals | Build + Workbench |
| E8 | **Spend auto-approval policy**: an uncached keyword-volume call is approved automatically when it costs ≤ a per-call cap and stays within a monthly cap and every keyword passes the relevance eval (programme name or field term in it, fact backs it). Over the cap → card | Keywords | spend_approval | Build |
| E9 | **Change-significance eval (refresh)**: a changed source is diffed; cosmetic changes (layout, dates in footer) → no rebuild; a changed fact value → rebuild automatically; stale volumes refresh under E8's caps | Refresh | stale_data | Facts |
| E10 | **Lighthouse auto-run** on the local server after each build (needs the `lighthouse` npm package: a new dependency) | Performance | "not run" check, manual check | Workbench |
| E11 | **Request-chat evals**: labelled chat turns → expected draft/reply language; runs on chat-prompt change | Define | mixed-language / unhelpful replies | Workbench |

Kept human on purpose: Publish (local), answers to truly missing IU facts, Overrule links, spend above the cap, new software dependencies.

## Decisions needed from the user
1. Which evals to add (E1–E11).
2. E7: may an "every page" rule apply itself when the replay eval passes?
3. E8: per-call and monthly spend caps for auto-approval (account holds $1; config/keyword_volume.yaml).
4. E10: install the Lighthouse npm package (dependency).

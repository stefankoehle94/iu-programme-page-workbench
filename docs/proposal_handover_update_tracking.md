# Proposal: Handover update — tracking, A/B tests, learning loop, automation

Status: **APPROVED by Stefan 2026-12-01, merged into HANDOVER_ClaudeCode.md (§6, §8, §10, §12).**
Date: 2026-12-01

## Decided by Stefan (2026-12-01)
- The case-study test pages get **full, real tracking** (not simulated).
- Tracking learnings are **fed back into user-flow optimisation**.
- **Stefan approves every winning change** before it goes live (no automatic bandit).
- End state: **nearly fully automated** and **reproducible by anyone**.

## Proposed defaults (not yet confirmed)
1. **Hosting:** free static host (e.g. Cloudflare Pages), deployed by one command. Pages are `noindex` and show a banner "Fallstudie – nicht die offizielle IU-Seite".
2. **Tracking:** PostHog EU, cookieless, no personal data, no cookie banner needed. Events: page view, scroll depth, deciding-question section reached, CTA click, entry intent.
3. **Comparison:** our copy of today's iu.de page (control) vs. new page; later variants vs. default.
4. **CTAs:** tracked as real clicks, lead to a "Danke – das ist eine Fallstudie" page. No form collects names or emails.
5. **Visitors:** Stefan decides (shared link, small ad budget, …). No visitors = tracking works, results stay empty.

## Learning loop (new)
1. **Measure** per page and per intent.
2. **Learn:** weekly report names weak spots.
3. **Propose:** agent suggests a new flow (order, hero, CTA) from already-verified blocks only → `variants/*.yaml`. Never new facts.
4. **Check:** all gates re-run (one CTA, same core facts, no pressure words).
5. **Test:** A/B vs. current winner. Minimum sample size fixed before the test starts.
6. **Approve:** Stefan approves or rejects the winner in the workbench.
7. **Log:** every change with its data, decision and result (`data/experiments/`).

Guardrail: the loop may never learn pressure tactics, even if they get more clicks. Gates block them.

## Changed phase list
| # | Phase | Change |
|---|---|---|
| 0 | Setup | done |
| 1 | Sources | unchanged (open: tier for iu.de, IU-wide pages?) |
| 2 | Facts | unchanged |
| 3 | Checks | unchanged |
| 4 | First page | unchanged |
| 5 | All five + compare | unchanged |
| 6 | Personalisation | unchanged |
| 7 | **Deploy + tracking** | NEW: host, banner, noindex, PostHog events, thank-you page, control page |
| 8 | **A/B tests + learning loop** | NEW: experiment config, sample size, weekly report, flow proposals, approval, change log |
| 9 | Workbench UI | was 7; adds approval queue for winning changes and the experiment log |
| 10 | **Automation + reproducibility** | NEW: scheduled re-fetch → source hash changes → `needs_update` → regenerate → gates → queue. Docker + one command (`make all`). Tests run automatically on every change (CI) |
| 11 | Images, README, presentation | was 8 |

## What can run in parallel
- Next to Phase 1: text-only checks from Phase 3 (Du/Sie, one CTA, pressure words, readability, SEO basics).
- After Phase 3: Phase 7 tracking setup can start on a dummy page, next to Phases 4–6.
- Everything else depends on the phase before it.

## Open questions for Stefan
1. Confirm the 5 proposed defaults above?
2. Phase 1: may `www.iu.de` go into tier 1 now?
3. Phase 1: snapshot IU-wide pages too (admission without Abitur, trial month, prices, recognition, FAQ)?
4. Where do visitors come from?
5. Handover §6 says "not run in the case": OK to replace that with the above?

## Amendment (Stefan, 2026-12-01)
For the case: no PostHog, no hosting. Pages run locally, tracking is our own simple tracker (`data/tracking/events.jsonl`), visitors are simulated (assumptions in `config/simulation.yaml`, fixed seed, always labelled "simulated"). Real hosting/tracking is a later swap. Merged into HANDOVER §6.1, §8, §10 (Phases 7–8), §12.

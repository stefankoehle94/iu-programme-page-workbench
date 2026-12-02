# Experiment plan (Handover §6.2, §6.3; Phase 8)

> **Every result so far comes from simulated visitors** (`config/simulation.yaml`). It shows that
> the loop works. It proves nothing about real visitors.

## How a test runs
1. **Fix before the start.** The experiment and the winner rule live in `config/experiments.yaml`.
   `python -m pipeline.experiments run <id>` checks them (hypothesis, two arms, split, primary
   metric, guardrails, baseline, smallest effect worth finding, seed), computes the **minimum
   visitors per arm** and freezes everything into `data/experiments/<id>/plan.json` with a hash.
   A missing metric or guardrail stops the start. A changed config after the freeze stops the run;
   a changed test needs a new id.
2. **Run once.** Simulated visitors go through the same event check as real ones, with their own
   `run_id`. A test that already has a result is never run again (no re-rolling the seed until
   it wins).
3. **Decide by the fixed rule.** Two-sided two-proportion z-test (pooled). The challenger wins only
   if: every arm has at least the minimum visitors, p < alpha, its primary metric is better, and
   no guardrail is worse by more than the tolerance. Otherwise the current page stays ("hold").
   Below the minimum sample: no decision ("not run"). No automatic bandit.
4. **Log.** The decision goes to `data/decisions/<slug>.jsonl` (`step: tracking`, `who: pipeline`)
   with every threshold and number. The experiment log `data/experiments/log.jsonl` records the
   freeze, the result and each flow proposal with its gate results.
5. **Report.** `data/experiments/<id>/report.md` is written automatically. Its first line says
   SIMULATED when the data is simulated.
6. **Propose.** The report names the weakest entry intent. The pipeline proposes a flow for it
   from verified blocks only (see stand-in below), re-runs the gates (same core facts, facts
   allowed, numbers, Du, one CTA, no pressure words) and, if all pass, the proposal waits for the
   user as a `ready_to_publish` exception. A proposal that fails a gate is logged and dropped.
   Click data never chooses wording, so the loop cannot learn pressure tactics.

## Auto-promote winners (the user, 2026-12-02)
A clear winner goes live by itself, with no Publish click; the user can overrule afterwards. Normal new versions still wait for Publish. Switch: `auto_promote` in `config/experiments.yaml`.
- **Only a clear winner:** decision `winner` under the frozen rule. `hold` and `not_run` never promote and write nothing.
- **Real visitors only (option A, the user):** a winner from simulated visitors is logged `would_promote` ("SIMULATED …") and waits for the user as `ready_to_publish`. In the case study nothing goes live, because there are no real visitors yet.
- **Checked again on the current page and facts**, otherwise it waits for the user (`hold` with the failed checks): frozen plan unchanged (hash), default page is the one that was tested (hash), page `auto_released`, no blocking open exception, stored section order still fits, and all 6 proposal gates pass.
- **What goes live:** a flow variant gets status `live` (with `previous_status`, `promoted_by`) in `variants/<slug>.yaml`; no server reads that file yet. If our default page wins (Test 1) it already is the live page: logged as `keep`, nothing changes.
- **Overrule:** `python -m pipeline.experiments overrule <decision-id> --slug <slug> --reason "…"` restores the previous status and logs `restore` (who = user, overrules the promote decision). That test never promotes that variant again.
- Also checked: the result must say explicitly whether its visitors were simulated (missing = "not run"), and the tested variant's section order is fingerprinted at test time (`variant_unchanged`). A variant set live by hand is not touched. After an overrule the variant waits for the user again.
- Known limit: today every test runs on simulated visitors, so the "goes live" path is exercised by tests only. When real tracking arrives, the explicit `simulated: false` is the guard.
- New decision verbs: `keep`, `would_promote`, `promote`, `restore`.

## Winner rule (DRAFT values, approved by Stefan with the Phase 8 plan, 2026-12-02)
| value | | why |
|---|---|---|
| alpha | 0.05 | common default for a two-sided test |
| power | 0.80 | common default; sets the minimum sample together with baseline and effect |
| guardrail tolerance | 0.02 (absolute) | a guardrail may get worse by at most 2 points |
| minimum visitors per arm | computed per test | from baseline + smallest effect, frozen in plan.json |

## Test 1: new default page vs today's page (Handover §6.3 test 1)
- Arms: `control` (cleaned copy of today's iu.de hub) = current; `default` (our page) = challenger. 50/50, all traffic.
- Primary metric: **CTA clicks per page view** (proxy, see decisions below).
- Guardrails measured: bounce (left without scrolling 25 %), read to end (scrolled 100 %).
- Guardrails **not measured**: advisor load, unsubscribe/complaint rate, qualified sign-ups. These are gaps, never a pass.
- Baseline 3 %, smallest effect +3 points: **planning assumptions** (docs/assumptions.md) until IU gives real numbers.
- Duration: **gap**. It comes from IU's real traffic.

## Test 2+ (not run in Phase 8)
Each intent variant vs the default **within its own traffic** (e.g. only `ohne-abitur` visitors), never a 5-way split.

## DRAFT decisions (2026-12-02; Stefan can overrule)
1. **Stand-in for Phase 6.** Phase 6 variants are not on main. A flow proposal therefore only
   moves one existing section of the default page directly under the hero. Text, facts, tables,
   hero, title and the one CTA stay identical (gate `same_core_facts`). Written to
   `variants/<slug>.yaml` marked `stand_in: true`. *Why:* the handover allows flows only from
   verified blocks; reordering verified sections is the smallest change that uses nothing new.
2. **Intent → section mapping** (`config/experiments.yaml` `flow_proposals.intent_sections`):
   ohne-abitur → admission, berufsbegleitend → time model, quereinstieg → career, budget → cost.
   *Why:* each intent's name is the question that visitor came with. A section with no verified
   content is never moved up (gaps stay hidden).
3. **CTA clicks per view as the primary metric.** *Why:* the handover's metric (qualified sign-up,
   lead → enrolment) needs IU's CRM; our tracker stores no personal data and cannot see it.
   The click rate is a labelled proxy; the missing metrics are listed as "not measured".

## Commands
- `python -m pipeline.experiments list`: configured tests and whether they ran.
- `python -m pipeline.experiments run <id>`: freeze, run once, decide, report, propose a flow.
- `python -m pipeline.experiments promote <id>`: auto-promote the test's winner if every check passes (also runs after `run`).
- `python -m pipeline.experiments overrule <decision-id> --slug <slug> --reason "…"`: the user takes a promotion back.
- `python -m pipeline.experiments propose <id>`: propose a flow again from a finished test (e.g. after the default page was rebuilt). Never asks the user twice for the same proposal.
- A proposal is **blocked** (logged, nothing new for the user) when the default page itself fails the gates or has an open exception (e.g. a top-fact gap; Control 2026-12-02: such a page is a valid test baseline, but no flow built on it moves towards release); it is **rejected** when the reordered page fails; it **waits for the user** only when every gate passes.

## Test 1 result (simulated, 2026-12-02)
Hold: today's page (control) stays. CTA rate 4.4 % (control, 815 views) vs 2.6 % (default, 833 views), p = 0.0504. Our page lost fewer visitors at once (bounce 13.3 % vs 22.8 %) and more read to the end (19.3 % vs 6.5 %). The numbers come from made-up visitor behaviour in `config/simulation.yaml`, where the control CTA sits near the top. Flow proposal: **blocked**, because the default page on main cites 7 fact ids that are no longer in the fact file (it was built from an older one).

## Flow proposal on the released page (simulated, 2026-12-02, provisional)
`flow-ohne-abitur`: the admission section moves to the top, directly after the hero block (hero + fact box; the template always draws the fact box there). All 6 gates pass; it waits for the user as `ready_to_publish`. Section band colours alternate by position, so they swap with the order; that is layout, not content. Provisional: the fact-checking merge will force a rebuild, then `propose` runs again.

**Which open exceptions block a proposal (engineering decision, 2026-12-02):** the starting page's `report.json` must say `auto_released`. A run exception (`pipeline.create.RUN_KINDS`) logged before that build is not counted: it belongs to a replaced build (the same rule `create.py` applies on its own runs). Every other open exception counts, however old. Ignored exceptions are listed in the decision's evidence.

## Known limits
- Guardrails compare the two rates directly, without a test of their own; a small change on a few hundred visitors can tip them by chance.
- With an uneven split the smaller arm still gets the minimum sample, so power is at least as planned; the bigger arm is simply larger.
- The simulator splits visitors at random. 10 % spare visits make a short arm unlikely (at 749 per arm the minimum sits about 3.7 standard deviations below the expected arm size); if it happens the test is "not run" and needs a new id.
- Run-once holds per test id. A new id for the same comparison is a new test and is logged as one; it cannot hide the old result.
- The "default" arm of Test 1 was a page with status `needs_human` (not released). A real Test 1 needs a released page.

## Real numbers
None yet. Fill in from real tracking (`read_events(path, simulated=False)`) once pages run with real visitors.

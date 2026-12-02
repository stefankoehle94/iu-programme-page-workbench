SIMULATED DATA – made-up visitors from config/simulation.yaml. Shows that the A/B loop works; proves nothing about real visitors.

# Experiment t1-soziale-arbeit-default-vs-control

- Page: `soziale-arbeit` · current: `control` · challenger: `default`
- Hypothesis: Our new default page gets more visitors to the next step than today's iu.de page, without more visitors leaving at once.
- Primary metric: `cta_rate` · guardrails: `bounce_rate`, `read_to_end_rate`
- Rule (fixed before the start): two-sided z-test, alpha 0.05, power 0.8, guardrail tolerance 0.02
- Minimum visitors per arm: 749 (frozen 2026-12-02T01:40:33Z, plan hash 6b756fb9b4f7)

## Decision: hold

Hold: control stays. Difference not clear enough: cta_rate 4.4% (control) vs 2.6% (default), p = 0.0504, not below alpha 0.05.

| arm | views | CTA clicks | CTA rate | bounce | read to end |
|---|---:|---:|---:|---:|---:|
| control | 815 | 36 | 4.4% | 22.8% | 6.5% |
| default | 833 | 22 | 2.6% | 13.3% | 19.3% |

## By entry intent (challenger arm)

| intent | views | CTA rate |
|---|---:|---:|
| berufsbegleitend | 160 | 3.1% |
| none | 342 | 2.9% |
| ohne-abitur | 165 | 1.8% |
| quereinstieg | 166 | 2.4% |

## Weakest spot

Entry intent 'ohne-abitur' has the lowest CTA rate (1.8% of 165 views). Its own question is answered in section 'admission', which is not near the top, so the proposal moves it directly under the hero.

## Not measured

- advisor_load: our tracking cannot see it (gap, not a pass)
- unsubscribe_complaint_rate: our tracking cannot see it (gap, not a pass)
- qualified_signup_rate: our tracking cannot see it (gap, not a pass)

## Flow proposal

Status: **blocked**. Blocked: the page has open exceptions: release_blocked (run:write) (the user resolves them first). No flow is proposed until then; afterwards run `python -m pipeline.experiments propose t1-soziale-arbeit-default-vs-control`.

| gate | result | issues |
|---|---|---|
| same_core_facts | pass | – |
| facts_allowed | pass | – |
| numbers_in_facts | pass | – |
| du | pass | – |
| one_primary_cta | pass | – |
| no_pressure | pass | – |

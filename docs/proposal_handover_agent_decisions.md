# Proposed handover edits: agent decisions, exceptions only (2026-12-02)

Status: **proposal, not applied.** It applies Stefan's decisions of 2026-12-02 ("its not stefan its the user", "the pipeline should make their own informed decisions… the review should only be about exceptions and publishing"). Each block shows **Now** → **Proposed**. Thresholds move to `config/settings.yaml` (last section).

---

## 1. Top quote (§1, "What IU evaluates"): add a decision note under it

**Now:** the brief's line "How you think and work, not visual polish. A plain page from a pipeline you trust beats a beautiful page you cannot explain."

**Proposed:** keep the quote, add below:
> **Decision (Stefan, 2026-12-02):** our pages use IU's own design language (see `docs/design_system.md`). Looking like a real IU page is part of trust, so "plain page" is not our target. Polish never replaces proof: every claim stays traceable to a quote.

## 2. §3.5 Human in the loop → "Agent decisions, user exceptions"

**Now:** "The human does not approve everything. Auto-accept when… Goes to the review queue: conflicts, low judge confidence, new or unknown sources, high-risk facts, every final page, plus a random 1-in-20 audit sample."

**Proposed (replaces the first two paragraphs):**
> ### 3.5 Agent decisions, the user handles exceptions
> The pipeline decides by itself and writes down why. Every decision goes into the **decision log** (`data/decisions/<slug>.jsonl`, format in `docs/decision_log.md`), with a plain-words reason and its evidence. The user can overrule any decision afterwards; the overrule is logged too.
> - **Facts:** accepted when the quote is found word for word on the cited page, the tier and page kind are allowed, and the numbers match. Conflict: the higher tier wins, then the programme's own page over an IU-wide page. If nothing wins, the field becomes a **gap**. Never a guess. Wording that adds to the quote is trimmed to the quote or rejected.
> - **Keywords:** picked from our sources plus search volume, each with a reason.
> - **Page and variants:** released when all hard checks pass and the score is at least `release_score`.
> - **A/B winner:** picked by the fixed rule in §6.2, with the evidence logged.
>
> **The user is asked only for exceptions and the final publish:**
> 1. a hard check still fails after `max_rounds` attempts;
> 2. a **top fact** (`top_facts`) is a gap;
> 3. a conflict that the rules can't resolve;
> 4. **publishing** a released page.
>
> A random 1-in-20 sample of accepted facts is re-checked by the fact-auditor agent (not by a human); a disagreement becomes an exception.

The rule-improvement loop (steps 1–5) stays. Step 4 changes from "Stefan approves each change" to "**the user** approves each rule change" (rules are the system's own settings, so this is not a per-page review).

## 2b. §3.2 Sources: what an IU page can prove (Stefan, 2026-12-02)

**Now:** tier 1 = iu.de and other official sources, "allowed for any programme fact".

**Proposed (add under the tier table):**
> **IU pages prove only IU's own offer:** price, duration, study models, admission rules, start dates and exams. **Claims about the outside world** (state recognition, accreditation, career fields, BAföG, job titles, salaries) need an **independent official source** (e.g. Akkreditierungsrat, KMK, ZFU, Bundesagentur für Arbeit, BAföG.de). Without one, the claim is a **gap** and stays off the page. Built by "IU · 2 Fact checking".

And in §3.5 facts bullet: "accepted when … the source is allowed **for this kind of claim** (IU's own offer: IU page; outside-world claim: independent official source)".

## 2c. Proof stays off the page (reverses page-builder decision 3, 2026-12-02)

**Proposed (§4 page blueprint / §8):** the page shows **no "Quellen" section**. Every claim's proof (quote, source, decision) stays in the build report and the Workbench. The page stays a normal IU page; traceability lives in the pipeline.

## 2d. Checks never pass without their input (Stefan, 2026-12-02)

**Proposed (§3.4 or §5 checks):** a check with missing input (no keyword map, no facts, empty glossary or word list) is **"not run: <what is missing>"**, shown grey, never green. A page with a not-run check that is required for release is an exception, never a release. Every check shows on hover what it checked, the numbers and its input.

## 3. §6 intro and §6.2 Learning loop

**Now (intro):** "Stefan approves every winning change." · **Now (6.2 title):** "Learning loop (Stefan approves each winner)" · **Now (step 6):** "Approve: Stefan approves or rejects the winner in the workbench. No automatic bandit."

**Proposed:**
- Intro: "Winners are picked by a fixed statistical rule and logged with their evidence; the user can overrule and decides on publishing."
- 6.2 title: "Learning loop (rule picks the winner, the user publishes)"
- Step 6: "**Decide:** the winner is the variant whose primary metric beats the current winner in a two-sided two-proportion z-test at `ab.alpha`, after at least `ab.min_visitors_per_arm` visitors per arm, with no guardrail worse by more than `ab.guardrail_tolerance`. Otherwise the current winner stays. No automatic bandit. The decision and its numbers go into the decision log."
- 6.3 point 4: "No automatic bandit; the winner rule is fixed before the test starts (decided 2026-12-02)."

## 4. "Done when" lines that name a human gate (§10)

| Phase | Now | Proposed |
|---|---|---|
| Header §10 | "stop and show the human at each Done when" | unchanged: this is about building the project, not about the product |
| Workbench v1 | "Stefan can open the app…" | "The user can open the app…" |
| Workbench v2 | "…edit the rule files and facts with logged reasons." | "The user can pick a page, see where it stands in the 8 steps, see every pipeline decision with its reason, overrule it, answer exceptions, and edit the rule files and facts in place **with logged changes**." |
| 2 Facts | "…and Stefan has reviewed the review queue." | "Complete = every field in `config/fact_fields.yaml` is an accepted fact or a logged gap; every decision is in the decision log; top-fact gaps and unresolved conflicts are open exceptions." |
| 7 Learning loop | "…waits for Stefan's approval." | "…one proposed flow change has passed the gates and been decided by the winner rule, with the evidence in the decision log." |
| 8 Workbench loop | "create → review → reject with comment → fix → approve" | "create → pipeline decides → the user overrules one decision with a reason → the pipeline re-runs → the user publishes" |

## 5. §8 Tech choices: one new row

| Area | Choice | Why |
|---|---|---|
| Decisions | `pipeline/decisions.py` → `data/decisions/<slug>.jsonl` (append-only; who = pipeline \| user) | One place to see what was decided and why; overrules never erase history |

Plus add `pipeline/llm.py`, `pipeline/decisions.py` and `pipeline/build/` to the repository layout.

## 6. Names in the product

In the diagram, Workbench labels, prompts and docs: "Stefan" → "the user". Past decisions in the handover keep "(Stefan, date)" as their record. Log entries stay as they are.

## 7. `config/settings.yaml`: new block (DRAFT values)

```yaml
decisions:
  release_score: 80            # page/variant released at or above this, all hard checks passing
  max_rounds: 3                # hard check still failing after this many rounds -> exception
  # top_facts: already a top-level key (Control contract), not repeated here
  audit_every: 20              # 1 in N accepted facts re-checked by the fact-auditor agent
ab:
  alpha: 0.05                  # two-sided two-proportion z-test
  min_visitors_per_arm: 1000   # DRAFT; real value from IU baseline traffic
  guardrail_tolerance: 0.10    # a guardrail may get at most 10 % worse (relative)
```

`target_score` and `max_rounds` already exist at the top of the file. Proposal: keep a single source, so `decisions.release_score` replaces `target_score` and the page builder reads it from there.

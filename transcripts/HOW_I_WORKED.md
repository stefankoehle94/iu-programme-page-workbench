# How I worked

One page on the way this was built: 7 days (2026-12-01 to 2026-12-07), about 570 commits, all
written by AI agents in Claude Code that I steered, reviewed and corrected. The session logs
in this folder are the detail; this page is the map.

## Roles

**Me:** product owner. I set the brief (`HANDOVER_ClaudeCode.md`), approved every plan
before code was written, made the product decisions, and looked at the result after every step
in the Workbench. All decisions are dated in `docs/decision_log.md` and the logs.

**Control session (Claude Opus):** orchestrated only. It wrote briefs for the other sessions,
checked their proof, merged finished branches into `main` and relayed my approvals. It wrote no
code.

**Executor sessions, one per pipeline stage, run in parallel:** facts, keywords, page build
and checks, Workbench, serving and Lighthouse, A/B and learning, personalisation, plus a
Simplify session (code clean-up) and a Feedback session (my small text and UI fixes at the
end). Each one worked on its own git branch in its own copy of the repository. Executors
planned and reviewed on Opus and wrote code on Sonnet.

**Helper agents** (`.claude/agents/`), called inside a session:

| Agent | Job |
|---|---|
| spec-guardian | checks a plan against the brief before I see it, and checks a phase before it is called done |
| test-engineer | writes the tests and planted errors *before* a check is built |
| code-reviewer | reviews every change before it is committed |
| fact-auditor | checks every extracted fact against its saved source |
| page-reviewer | reviews each generated page (Du, plain German, one main button, no pressure) |

## The rhythm of one step

1. I give the goal. The session brainstorms open questions and writes a plan (max 7 bullets).
   spec-guardian usually checks it first.
2. **I approve or correct the plan.** Nothing is built before that.
3. test-engineer writes tests and planted errors first. A check only counts once a planted
   error makes it fail.
4. Sonnet writes the code. code-reviewer reviews it, and each finding is fixed with a test
   that fails first.
5. Full test suite, then a browser check of the real screen.
6. **I review the result** in the Workbench and give feedback. The session writes its log here.

## How I steered (examples from the logs)

- **Scope and rules:** the pipeline must work for any programme, not just Soziale Arbeit, so a
  programme name in the code fails a test (`2026-12-01_phase0.md`). IU pages may only prove IU's
  own offer: 57 facts became 38 and outside claims became gaps (`2026-12-02_phase2b_factcheck.md`).
- **Cost:** model per agent (writer Sonnet, judge Opus). Model calls go through my Claude Code
  subscription. Every paid keyword call needs my approval and a cap.
- **Course correction:** on 2026-12-02 the system had grown too big while the pages stayed weak.
  I stopped it, cut the scope to one overview page per programme, and had all produced data
  wiped. Pages may only come from a pipeline run, never from chat
  (`2026-12-02_reset_facts.md`, tag `before-reset-2026-12-02`).
- **Way of working:** when steps felt slow I asked where the time went. Sessions got their own
  branches, tests ran in parallel (12 → 3.5 min), and small feedback went straight through
  (`2026-12-06_simplify.md`, `2026-12-07_personalisation-C.md`).
- **Product details:** the visitor never picks an interest; only the link decides
  (`2026-12-06_personalisation-B.md`). The main button is always „Studienplatz sichern"
  (`docs/superpowers/specs/2026-12-06-personalisation-design.md`, decision 3).
- **Hand-in freeze (2026-12-07):** no more changes to pages or checks once all five were green.

## What the logs contain

Every log has the same parts: goal, what was built, review findings, **what I decided or
corrected**, open issues. The logs are written by the sessions themselves and not edited
afterwards. Where something failed (a first real run blocked by an old CLI, a test suite with
failures waiting on another branch), the log says so.

Index of all logs: `README.md` in this folder.

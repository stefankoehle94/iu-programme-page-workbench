# IU Programme Page Workbench

HANDOVER_ClaudeCode.md is the source of truth. Read it before any work.
The original brief is IU-Programme-Page-Challenge.pdf (local only; not in the public repo).

## Rules
- One phase at a time (Handover §10). A phase ends at its "Done when". Stop there and show me.
- Never invent a fact for the pages. A missing fact is a gap: write it down as a gap.
- Checks before features. A check counts only after a planted error makes it fail.
- If the handover is unclear or contradicts itself, ask me. Don't guess.
- Model per pipeline agent lives in config/models.yaml. Writer/reviser = Sonnet, judge = Opus (decided 2026-12-01).

## Code hygiene (audit 2026-12-05, approved by the user; enforced by tests/test_hygiene.py)
- Behaviour unchanged = `pytest tests/test_golden.py` green. Golden files change only via `python -m tests.golden.snapshot --reason "…"` (logged in GOLDEN_UPDATE.md).
- When a feature is cut, remove its code and tests in the same change, or mark it `# kept for <doc §>`. New vulture hits fail unless listed in tests/vulture_allowlist.py with a reason.
- Coverage floor in config/coverage.yaml: total ≥ 85 % over the listed areas (per-module floors and drop limits dropped 2026-12-06, simplify job). New code comes with error-path tests.
- Every way a step can end (model error, timeout, bad JSON, fetch fail, crash, kill) ends in a retry/fallback or a card with a working action. A planted-error test is required for each new check, not for every end path.
- Tests check behaviour, never the wording of prompts or docs (prompts/*.md and the rule docs are model inputs). Diagrams are generated from code when shown, never stored in docs/.
- Dev loop: `.venv/bin/python -m tests.affected` runs only the tests a change can reach; the full suite runs once before merge, in parallel: `pytest -q -n 8` (12 min → 3.5 min).
- Security: YAML through `pipeline.util` (libyaml safe loader) or `yaml.safe_load` only; no `shell=True`/`os.system`; hashes not for security marked `usedforsecurity=False`; every file path from a slug/id goes through the slug/segment check; fetch only http(s) on allowed hosts, re-checked after redirects, no private IPs; dynamic text in `st.html`/markup is escaped (`# html-safe: why` on checked lines); secrets only in `.env`, never logged.
- Tests never read live `data/` or user-written registry files: fixtures or a tmp root (tests/live_data_allowlist.txt lists the remaining owners' exceptions).
- Dev tools (requirements-dev.txt): pytest-cov, vulture, bandit, pip-audit, pytest-xdist. Never imported by the pipeline.

## Feedback mode (the user, 2026-12-07: speed for the testing phase)
- Small feedback (text, wording, small layout or UI fixes on a screen the user already approved) needs no plan and no wait for an OK. The feedback session makes the change, runs `tests.affected` plus `tests/test_hygiene.py`, takes a quick browser look, and shows the user. The user reviews the result, not a plan.
- New features, new checks, pipeline logic and data changes keep the full process: plan → OK → code → review → full suite.
- When unsure whether something is small: do it, show it, say so.
- The feedback session merges to main itself (fast-forward only, after its tests pass) and tells Control in one line. Control spot-checks; it doesn't rerun a suite on a tree that was already tested.

## After each phase
1. Run `pytest` and show me the result.
2. Log the session in `transcripts/YYYY-MM-DD_phaseN.md`: goal, what was built, what I corrected, open issues, time spent.
3. Add 2–3 lines to LEARNINGS.md under the right heading.

## Helpers (.claude/agents/)
Delegate when the description fits:
- spec-guardian: before you show me a plan, and before you call a phase done.
- test-engineer: before building any check (tests and planted errors first).
- code-reviewer: after each code change, before committing.
- fact-auditor: after facts are extracted or changed (Phase 2+).
- page-reviewer: after a page or variant is generated (Phase 4+).
Helpers review. They never replace the pipeline's own coded checks.

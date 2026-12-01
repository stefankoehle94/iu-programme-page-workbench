# IU Programme Page Workbench

HANDOVER_ClaudeCode.md is the source of truth. Read it before any work.
The original brief is IU-Programme-Page-Challenge.pdf.

## Rules
- One phase at a time (Handover §10). A phase ends at its "Done when". Stop there and show me.
- Never invent a fact for the pages. A missing fact is a gap: write it down as a gap.
- Checks before features. A check counts only after a planted error makes it fail.
- If the handover is unclear or contradicts itself, ask me. Don't guess.
- Model per pipeline agent lives in config/models.yaml. Writer/reviser = Sonnet, judge = Opus (decided 2026-12-01).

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

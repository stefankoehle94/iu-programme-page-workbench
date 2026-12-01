# Learnings: test run

## What worked
- Tests written before the config (test-engineer) failed for the right reason first, then passed; the planted error proved the guard.
- spec-guardian caught scope creep in the plan before anything was built.

## What went wrong
- i-have-adhd always-on and the global CLAUDE.md were set up mid-session, so they never loaded in this session.
- The handover changed mid-session (programme-agnostic rule); the plan had to be adjusted.

## Change for the real run
- Finish setup (plugins, flags, global CLAUDE.md), then start a new session before Phase 0.
- Freeze the handover before Phase 0 starts.

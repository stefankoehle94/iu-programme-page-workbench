# Learnings: test run

## What worked
- Workbench v2: asking for the owner's job-to-be-done (8 steps) gave a better UI than building from the file structure. Ask for the JTBD before the first screen.
- Workbench v1: building the UI early made the pipeline visible; the live preview showed a highlight bug (duplicate hits) that no test had caught.
- Phase 3a: running new checks on real iu.de snapshots right away found a false alarm the planted tests missed. Real pages belong in the known-good set.
- Phase 1: probing one real page before planning found two big things early (menu links to other programmes, FAQ answers already in the HTML).
- Tests written before the config (test-engineer) failed for the right reason first, then passed; the planted error proved the guard.
- spec-guardian caught scope creep in the plan before anything was built.

## What went wrong
- Workbench v2: I changed the layout on my own because my preview pane was narrow; Stefan rejected it. Layout is a product decision: ask first.
- Workbench v1 was organised around files, not the user's job; Stefan had to redirect. Saving YAML via a dump silently deleted comments; edit config as text when humans also edit it.
- Workbench v1: "remove scripts" looked safe but missed javascript: links, iframes and forms; only code review caught it. Security cleaning needs a planted test per attack route.
- Phase 3a: the parallel side session never started (repository not trusted in Claude Desktop). Trust the repo before planning parallel sessions.
- Phase 1: my first findings note overclaimed ("confirmed" where only a phrase was found); spec-guardian caught it. Write "phrase present" until the claim itself is checked.
- Phase 1: the fetch saved pages from any host; only code review caught it. Safety rules need their own planted tests, not just the helpers.
- i-have-adhd always-on and the global CLAUDE.md were set up mid-session, so they never loaded in this session.
- The handover changed mid-session (programme-agnostic rule); the plan had to be adjusted.

## Change for the real run
- Finish setup (plugins, flags, global CLAUDE.md), then start a new session before Phase 0.
- Freeze the handover before Phase 0 starts.

# 2026-12-07 Personalisation Part C (serve, consent) + Workbench journey map and How it works (branch claude/personalisation-serve)

**Goal:** make personalisation work end to end so the user can test creating pages: serve the right view, consent bar, a journey map with a toggle per variant and its conditions, and How it works. Sonnet coded, Opus (and Sonnet for small re-reviews) reviewed.

**User decisions in this stretch:** speed-up (full suite once per part, one review per task, map before C3–C5); journey map mockup approved; How it works section; "Mark live (local test only)" link.

**Built**
- C1 server resolves the view per request (place → live gate → resolve → render), canonical link on any query URL, random stored lead token, crash → static default page.
- C1b ad keyword (`keyword`/`utm_term`) → keyword map → topic → interest via `ad_keyword_interest`.
- C2 consent bar (Ja/Nein equal, nothing stored before „Ja"), in-visit stage moves, one-time return-visit redirect; C2b moves read from `stage_rules.moves_up` (no stage names in JS).
- E1 journey map: stages × interests, cells link to each version, conditions box, test-arm chips, preview = exactly the served HTML, page-wide fails/not-run in their own line. E1b "Mark live (local test only)" per interest (logged as the user's decision). E2 link tester using the server's own signal path. E4 How it works „4 · Personalisation" (only what is built; planned parts marked).
- Shared `effective_view` + parity test: server, tester and preview agree.
- Full suite: 5221 passed (-n 8, 2:36) at c917ffc after merging main.
- Browser check (demo root in scratchpad, injected cost hook): Mark live → `?intent=cost&stage=comparing` serves the cost hook; opening the cost section switches the second button to Studienberatung; nothing stored before „Ja"; map shows ✓ per view with a page-wide not-run line.

**The user corrected:** nothing in the code; asked why it was slow → speed-up.

**Open**
- Not built yet (agreed after the test): C3 tracker, C3b server profile, C4 Studienplatz form, C5 privacy_local; Part D experiments and winner approval.
- Questions for the user: „Teilzeit"/„neben dem Beruf" ad rows; shorter consent text on mobile; retention text vs privacy link; sliding 30-day profile expiry.
- Deferred minors listed in the shared notes (personalisation-partC-2026-12-07.md).

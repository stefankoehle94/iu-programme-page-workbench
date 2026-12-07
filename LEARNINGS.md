# Learnings: test run

## What worked
- Overview basics F1 (2026-12-04): reading facts from page STRUCTURE (headings, card bounds, image alts) instead of the LLM gave exact lists (24 cities, 3 roles) on two programmes with one rule set; a second programme's real page in the fixtures proved no subject-specific code.
- A suite-wide conftest that strips API keys makes "no paid call in tests" a guarantee, not a habit.
- Part 1 (2026-12-02): rendering every screen against a made-up programme in a temporary data folder (WORKBENCH_ROOT) caught paths that only worked for the real programmes.
- Workbench v2: asking for the owner's job-to-be-done (8 steps) gave a better UI than building from the file structure. Ask for the JTBD before the first screen.
- Workbench v1: building the UI early made the pipeline visible; the live preview showed a highlight bug (duplicate hits) that no test had caught.
- Phase 3a: running new checks on real iu.de snapshots right away found a false alarm the planted tests missed. Real pages belong in the known-good set.
- Phase 1: probing one real page before planning found two big things early (menu links to other programmes, FAQ answers already in the HTML).
- Tests written before the config (test-engineer) failed for the right reason first, then passed; the planted error proved the guard.
- spec-guardian caught scope creep in the plan before anything was built.
- Phase 2: a fact-auditor pass on the real output found 2 gate bugs that unit tests missed (line breaks before punctuation, model-less facts on model pages). Audit real output, not only plants.
- Phase 4: the code-reviewer found 4 ways an unbacked claim could pass every check (title/meta unchecked, judge skipping a sentence, wrong-type verdicts). Treat anything the judge did not explicitly clear as a fail.
- Phase 7: breaking each guard on purpose (7 mutations) proved the tests can fail even though test-engineer wrote them after the code existed.
- Phase 7: clicking through the real page in a browser found a dark-mode bug on the thank-you page that no test could see.
- Phase 7: a browser-enforced rule (Content-Security-Policy) found a leak my HTML filter missed (imagesrcset). For privacy, add a second guard the browser enforces.

- Step 4 keywords: running on the real config and facts right after the tests passed found 3 bugs the fixture tests missed (missing topic, a question backed by the wrong fact, wrong field).
- Phase 8: running the new loop on the real page right away showed the default page was built from an older fact file; the proposal gates caught it. Gate the starting page too, so a stale base is "blocked", not blamed on the change.
- Phase 8: deliberate breaks (6 mutations) plus code review found that "same core facts" ignored headings and sentence placement. A "nothing new" gate must compare everything a reader sees.

- Phase 2b: switching each gate off and re-running its tests (mutation check) proved every planted error in minutes; do it for every new check.
- Phase 2b: the real re-run found 3 bugs the plants missed (prices quoted without amounts, "im Dualen Studium" inflection, "staatliche Anerkennung" in a practice fact). Run real data before calling a gate done.

- Phase 2c: the real run caught two traps no plan listed: an official page about three universities, and a "für fünf Jahre" accreditation from 2021. Run real sources before trusting a new source type.
- Refresh loop: tests written before any code failed for the right reason; the product change (off by default) came in before coding and cost only a test update.
- Source discovery by rule (search / topic / disabled) gave comparable results for all 5 programmes from a clean state in one command; a gap now names the rule that could not find a source.
- Exception cards: one card per cause (fold "not released" into the gap that causes it) and plain-words context (what was checked, what happens if nobody acts) turned a log line into a decision the user can make.
- Auto-promote: code review found that a missing `simulated` flag counted as real visitors. A guard that lets something go live must accept only an explicit "yes, real", never a missing value.
- Phase 5: one comparison module scores the old iu.de snapshot and the new page with the same code; a measure the old page can't support shows "not measurable", never 0.
- Lighthouse: the audit of today's iu.de copies found a real SEO problem (noindex on every study-model page) on the first run. Run new checks on the real "before" pages early.

- Variant content: reading IU's own page markup by rule (section ids, accordion items) beat the LLM extractor for lists. It ran unchanged on 5 programmes and gave every specialisation its own modules and roles.

- Reset (2026-12-02): 600 correct module facts per programme were still wrong for the goal. Before reading more of a page, ask which section of the target page uses the fact; set a per-field limit (overview_max) from that.

- Phase A (2026-12-03): writing rules with a source and a good/bad example per rule made the guideline rows quotable for the reviser; keep the row texts the config looks up (`guidelines: contains`) stable.

- 2026-12-03 Phase B: an additive record (new keys, old keys kept) let the fact model change without breaking the page builder. One code review per part found 3–4 real bugs each time, all before merge.
- Read a per-field blueprint (used_in) from the page builder's own config instead of copying it, so the two can't drift.
- Phase B Workbench: one commit id per part plus a code review per part caught a nested-expander crash, an invented-value path into the brief and a vacuous test before they shipped.

- 2026-12-03: one stable id (the BERUFENET job id) opened three official tools (BERUFENET, Entgeltatlas, Job-Futuromat). Following a link the official source itself shows beat any name search, and it doubles as the proof that the source names the job.

- Cutting a long loop into named steps (write, checks, decide, revise, keep_best) made it
  drawable and testable; the framework (LangGraph) added nothing the steps didn't already give.
  A test that runs the loop and checks its moves against the diagram keeps the picture true.

- 2026-12-04 Source evals: approving hosts by fixed evals (Impressum, kind, trust chain, clean page, robots, quote) replaces per-host user approvals; each eval has its own planted failure, so a broken eval shows up alone.
- Pure core + thin fetch runner made the evals testable without network; the runner allows the candidate host for its own fetch only and saves outside data/sources.

- 2026-12-04 Core evals (E3/E4/E5/E9): every eval reads its rules from config and has a switch-off test, so a rule removed in yaml visibly changes the outcome.
- Extractor evals: a low first score came from too-narrow labels (one label for three time models), not the model. Label each true page fact separately before judging the extractor.

- 2026-12-05 Audit: vulture must scan app/ and tests/ too, or Workbench-only functions look orphaned. Switching a hash to sha256 would have changed every fact id; usedforsecurity=False fixes the warning with identical ids.

## What went wrong
- Overview basics F1 (2026-12-04): the first extractor read the city list, the virtual campus and role texts from the whole block, not the quote: the last role absorbed the footer and "virtual campus" was claimed outside its quote. A reviewer found it; bound every reading to its own card/quote and plant that case.
- Moving one section shifted every sentence id (s2→s4 …) in ~30 tests. Fixtures that key on
  position break on any reorder; key test data on the section, not the index (Phase B, 2026-12-03).
- A doc's check count (13) was arithmetic on a miscount; count from config in a test instead.
- Part 1 (2026-12-02): the Workbench kept growing screens while the pages stayed poor; the user stopped it ("back to the drawing board"). Check each new screen against the goal (agents build and maintain pages) before drawing it.
- A browser check after each step found what tests missed: the chat asked for a new-page goal on an improve request, and the tree listed an add link under every page.
- Workbench v2: I changed the layout on my own because my preview pane was narrow; Stefan rejected it. Layout is a product decision: ask first.
- Workbench v1 was organised around files, not the user's job; Stefan had to redirect. Saving YAML via a dump silently deleted comments; edit config as text when humans also edit it.
- Workbench v1: "remove scripts" looked safe but missed javascript: links, iframes and forms; only code review caught it. Security cleaning needs a planted test per attack route.
- Phase 3a: the parallel side session never started (repository not trusted in Claude Desktop). Trust the repo before planning parallel sessions.
- Phase 1: my first findings note overclaimed ("confirmed" where only a phrase was found); spec-guardian caught it. Write "phrase present" until the claim itself is checked.
- Phase 1: the fetch saved pages from any host; only code review caught it. Safety rules need their own planted tests, not just the helpers.
- i-have-adhd always-on and the global CLAUDE.md were set up mid-session, so they never loaded in this session.
- The handover changed mid-session (programme-agnostic rule); the plan had to be adjusted.
- Phase 2: the first run flagged 114 of 135 facts as conflicts. Comparing raw text is too crude; compare what can contradict (numbers) and route wording differences to a human.
- A running Streamlit without watchdog keeps old helper modules: "has no attribute" errors after edits. Watchdog is now in requirements.
- Phase 4: the build was done before a real page could run: 1 usable fact, and the Claude Code CLI was too old for the configured model. Check the real inputs and the tools before planning a "Done when".
- Phase 7: code and tests were written in parallel, so the tests never failed first. Start the test-engineer before the code, or mutate the code afterwards.
- Phase 7: a privacy fix (strip all inline styles) broke the control page layout; only the browser recheck showed it. Re-open the page after every security fix.

- Step 4 keywords: matching a fact by a related word ("BAföG", "Teilzeit") let keywords promise more than the fact says; code review caught it. A keyword's backing must state the promise itself.
- Step 4 keywords: the plan changed three times before coding (task redefined, file contract, FAQ approval). Agree the consumer's file shape before planning.
- Step 4 keywords: my own check run (free mode) overwrote volumes we had paid for. Any mode that writes the shared output must keep data it did not fetch itself.
- Phase 8: the A/B "Done when" depended on a page another session owns; its staleness only showed at the end. Check that upstream outputs are current (input hashes) before planning a phase on them.

- Phase 2b: two sessions built the same decision step in parallel (fact_decide vs log_decisions) because ownership moved mid-task. Move ownership before work starts, not during.
- Phase 2b: the first fact rule let IU's own pages prove claims about the outside world; Stefan had to point it out. Ask "who is the authority for this claim?" per field up front.
- Refresh loop: a guard hidden behind an earlier failing assertion (missing exception kind) looked tested but wasn't; break guards one at a time with the blocker removed.
- Refresh loop: "keep the old page" only in memory is not keeping it; the build deletes files first. Back up to disk before any step that overwrites user-facing output.
- A prefix match ("title starts with the name") would have picked another programme's page; compare the whole title head. And a robots.txt timeout once cost a whole field: retry network errors, then fail closed.
- Logging an exception again with new evidence left the old copy open (6 open copies of one exception); a newer copy must close the older one.
- Official pages list things as lines, not sentences (BERUFENET "<Name> (weiterführend)"); an LLM told to quote whole sentences then picks a generic sentence. Read such lists by a rule in config, one fact per line.
- A request saved as "hold" before its exception kind existed never showed as a card, and "$0.01" hid a $0.0125 estimate. Check a new card against the live data, not only against the contract.
- Phase 5 comparison first counted every menu link on the old page as a next step but only marked CTAs on the new page (old 9 → new 1). The code review caught it; compare old and new with one rule, never "marker if present, else something else".
- The first real `create --all` found three things the fake-runner proof could not: a price gate too strict for a sentence with no amount, an H1 template that can't hold an abbreviated keyword ("bwl studieren"), and price facts rejected for 2 of 5 programmes. Run the real pipeline once early, on all programmes.
- A source that can disappear (a brief someone deletes or breaks) must take its snapshot with it; otherwise facts a person already approved live on, backed by a file nobody stands behind any more.
- A field list that is "the same for every programme" hid a Bachelor assumption (Abitur) that stopped every Master page; say per field which degrees it applies to, in config, with a safe fallback for unknown degrees.
- A "missing" fact can be a page the crawl never reached: BWL and Wirtschaftspsychologie prices sat one layer deeper. Before calling a fact missing, check which page layers were fetched.
- A new source kind must not reuse the key other readers rely on (`programme`): SEA baselines would have fed refresh and keywords. Give it its own key (`baseline_for`).
- Lighthouse: a saved result had no link to the page it was made on, so an outdated good score would still pass. Every stored check result needs a fingerprint of its input.

- A price check that reads only one page passed a promo amount ("Ab 249 Euro" on the model page while every variant strikes 259 €). Facts that repeat across layers need a cross-page check.
- The decision step's trim compared value vs quote only and turned role titles into their descriptions. A new evidence key (heading) must reach every step that reads the quote.

- Phase A: replacing a whole doc dropped an unapproved draft section; restored it. Edit docs section by section, never overwrite.

- 2026-12-03: listing a field for a whole host (web.arbeitsagentur.de) would also ask unrelated pages on that host (BERUFENET) for it. Host-level allowlists need a path rule when one host serves several tools.
- A test passed only through a KPI tile label ("0 held back"); removing the tiles exposed it. Assert on the element that carries the meaning, not on any text on the screen.
- Editing app files while the 4-minute suite ran broke 7 tests mid-run; write tests during a run, change code only after it.

- 2026-12-03: a fixture written from a browser look differed from the page the pipeline really renders (other sentence, other study link). Do one live run before calling a scraper rule done.

- 2026-12-03: a "checked" source in a gap reason must be checked FOR THAT FIELD. A host listed for two fields made an admission page look like a failed recognition search, which hid the real causes (site in maintenance, law portal blocking bots).

- A diagram of one part (the build loop) read as "the flow": the user missed research, facts,
  checks, A/B and personalisation. Show the whole pipeline and mark what is not built.

## Change for the real run
- Screens show only what really works (the user, 2026-12-03): no switch for a scheduler that doesn't exist, no form the agent can ask for in the chat.
- Committing from the shared folder raced with an executor still editing: the commit took a newer loop.py than the one tested and main stopped importing (12f9b7f). Commit from the tested worktree itself, and only file sets the executor calls stable.
- Run the tests on a clean checkout of the commit, not in the shared folder: a test passed there on uncommitted files and failed on the commit (dded0ba).
- Run one Control session plus executor sessions that report back. Give each executor its own files, and its own worktree for new stages. Five sessions in one folder mixed uncommitted work.
- 2026-12-02: phases now run in parallel (Phase 7 and keyword research next to Phase 2/4b). This replaces "one phase at a time". Decide it at the start, not mid-run.
- Finish setup (plugins, flags, global CLAUDE.md), then start a new session before Phase 0.
- Freeze the handover before Phase 0 starts.
- Decide field types up front: single value (price, ECTS) vs option list (admission routes, funding). Conflict logic differs per type.

## Code hygiene (audit 2026-12-05)
- Remove or mark code when a feature is cut. About 35 dead functions and constants in app/ (and the whole app/annotate.py) survived because their own tests kept calling them; a test of dead code is dead code too. tests/test_hygiene.py now fails on new vulture findings outside tests/vulture_allowlist.py.
- Planted broken data found two screen crashes that normal data never shows (a broken decision-log line, a rejected fact without "raw"). Every data file a screen reads now has a broken-file test (tests/test_never_stuck.py).
- A progress file that never gets "done" must not mean "running": the create run holds a pid lock, and the Workbench says "stopped" with Rebuild once that process is gone.
- Profile before cutting: 63 % of test time was the pure-Python YAML parser re-reading config/build.yaml. One shared libyaml safe loader halved the suite (8:53 → 4:54) with no behaviour change.
- Tests that pin prompt or doc wording make every change touch MD files. Test behaviour, and generate diagrams when they are shown.
- A test run in a clean worktree hides what the live checkout has: git-ignored local files (data/registry) need one redirect for the whole suite.
- To find hidden live reads, run the whole suite once with a copy of the real data/ folder and LIVE_DATA_REPORT set: it lists every reader at once.

## The check/fix loop (job 1, 2026-12-06)
- One reviser call per round on the flagged sections only is cheaper than a whole-page round, but a fake reviser that answers with a full page proves nothing there: planted cheats must sit inside a flagged section, or the merge ignores them (that is the point).
- A judge that is not asked cannot flip a verdict. Tests that planted "the judge finds something new in old text" had to give the fake judge a memory of what it saw before, since round 2 now sends only changed sentences.
- A hard gate failing in code keeps the judge out of the round (tests then see "not run" on no_unsupported). Plant a pressure word or a wrong number only when the test is not about the judge.

## Personalisation Part A (2026-12-06)
- Copies made "for later" go stale: the variants block copied the tool block, and the judge's fact scrub missed the copies. Every page-level clean-up must also run over the variants, and a golden "default view equals today's page" test catches the drift.
- Optional content must not gate the page: an extra hook alternative that kept failing blocked release until it was made soft (dropped with a reason). Decide per item whether it gates or drops before wiring it into the loop.
- Signals from a URL are untrusted: `?ch=known_lead` faked a lead until `ch` was whitelisted. Accept only listed values, and never echo raw values in reasons.

## Personalisation Part B (2026-12-06)
- Merging per-view results is where the bugs hid: one view's `input`, repeated issues and lenient not-run rules each broke a downstream consumer (tone split, hook dropping, release excuses). Merge findings, group issues, and keep "not run" strict for real views.
- A gate only counts if something acts on it: the first `no_layout_shift` was shown everywhere but blocked nothing. Ask "who reads this status?" before calling a gate done.
- A gate that overrides release status must save and restore the whole earlier decision, or a later pass can release a page blocked for another reason.

## Personalisation Part C + journey map (2026-12-07)
- A real browser run found what 5000 tests didn't: the map was all grey on a real page because page-wide not-run checks greyed every cell. Do one browser pass on realistic data before calling a UI done.
- Two coders in one working tree must commit by explicit path; otherwise one commit swallows the other's half-done edits.
- A gate the user can't satisfy yet (live list before Part D) makes an end-to-end test look broken; give a local, logged switch instead of telling them to edit files.

## Tone & voice and readability (2026-12-07)
- A check that fails on something the page may not change (a programme name in a code-owned heading, a word IU's own fact carries) can never pass: for each judge finding ask "can the reviser change this without breaking a higher check?" and make the answer a kind (blocking, note, ignored), not a retry.
- A stop card's recommendation must come from the same open item as its "Ways out": a template line ("Rebuild fixes it") written for the common case contradicted the card when the way out was "Edit the style rule".
- A target that failed every build (readability 60) was a config decision, not a loop bug: the out-of-reach numbers (ASL needed 6.7 at 60) said so; the fix was one config line the user approved.


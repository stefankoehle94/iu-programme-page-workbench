# Reset checklist (2026-12-02): the single list of what must be true

The user's decisions, in their words where possible. Every item ends with a test or a visible result.
Today's state before the reset is tagged `before-reset-2026-12-02`.

## Scope and data
1. Scope is **one overview (Übersicht) page per programme**. Delete everything else:
   - study model, variant and tree pages, and page switches;
   - SEA and the dynamic shape, cross-links between layers, near-duplicate checks;
   - A/B auto-promote, experiments and tracking code. They come back later from git.
2. **No page produced by us in chat.** Wipe: data/pages, data/registry, data/page_selection, data/compare, data/baseline, data/sources, data/facts, data/decisions, data/runs, refresh state.
   - Keep: the paid keyword volume cache and spend ledger, and data/cache/llm.
3. A page exists **only after "Create page" in the Workbench**. The first Create page fetches sources, extracts facts, does keywords, writes, checks.
4. Facts: **only what the overview needs**, about 30–40 per programme, not hundreds. No module lists, no variant facts.
   - Price, duration, ECTS and trial may come from one variant page per study model.
   - The fact rule stays: IU proves IU's offer; outside claims need an official source.
5. The 5 programmes in config/programmes.yaml are test inputs only. No programme name in code or defaults (guard test).

## Content: "A plain page from a pipeline you trust beats a beautiful page you cannot explain"
6. H1 carries the primary keyword as an **exact phrase** ("Soziale Arbeit studieren"). The degree goes in the eyebrow or subline, never between the keyword words.
7. **The reviser fixes what a guideline can fix**: readability (Flesch-Amstad target, docs/style_guide.md), keyword placement, framing. A fixable check never reaches the user unfixed.
8. Every section's content choice is **explained** in the rationale: which fact, keyword or guideline drove it.

## Checks
9. Checks are **grouped**: Facts & trust · Tone & voice · Readability · SEO & keywords · Structure & next step · Performance (Lighthouse).
10. **Tone & voice** is one style-guide-fit judge with a rubric and evidence per finding. Du/Sie and "no pressure" are rules inside it, not separate checks.
11. Keyword matching is robust: word forms, umlauts, "(B.A.)" or line breaks between words, the H1 counts.
12. Every **failed check** states three things: what the agents tried, why they couldn't fix it, and **one action for the user with its button** (e.g. "Upload the IU page that shows the price" / "Accept as gap").
13. A check without input is "not run", never a pass.

## Workbench
14. Overview: "Waits for you" on top, decided in place with plain buttons. One row per programme: its overview page, or "No page yet · Create page". Patterns show their proof. Nothing pre-listed.
15. Page view:
    - checks grouped as in 9, with failed rows first and their 3 lines (12);
    - a full-width preview with Before (iu.de) and side by side;
    - exact button labels with tooltips: Create page / Rebuild this page / Re-run checks on this page.
    - No duplicate chip bar.
16. Request chat: **a real conversation**, just the chat, full width.
    - It asks only what's needed: new programme = name + degree + iu.de link if any; improve = programme + change.
    - It ends with ONE confirmation in the chat: [Create page] / [Change something] / [Save and run again].
    - Code checks stay invisible unless they block something.
    - No SEA, variant or sub-page questions.
17. Plus everything the user told the Workbench session directly, listed by that session below.

## Done when
- With empty data/, the user clicks Create page for one programme in the Workbench and gets one overview page.
- Grouped checks, with every failure explained and actionable.
- Readability and keywords fixed by the agents.
- H1 with the exact keyword.
- About 30–40 facts.
- Tests green.

### From the Workbench session (user feedback given there directly)
- **Exception cards explain themselves and offer real options** (the user, on a gap card in the page workspace: "the issues surfaced are not fully clear need a bit more context and ideally some options to decide besides accepting the gap"):
  - each card says what is missing, where the agents looked and why it didn't work;
  - it offers every way out that exists (add a proof link, upload the IU page, wait for the source, accept as gap), not only "Accept gap".
  Test: a gap card renders its context lines and at least two actions.
- **A built page never shows "Create page"** (the user: "When the page is already created why is the create page button here, should it be a rerun?"). Once the page exists the button reads "Rebuild this page" and its tooltip says what is reused. Test: the button label for a built vs. an empty programme.
- **Finished work shows up on 8501 promptly** (the user: "the feedback I gave is not in progress yet?" / "no changes on 8501"). Each session merges current main into its branch, runs the full suite there, and reports one commit that main can fast-forward to; Control merges and restarts 8501 at once. Visible result: the change is on 8501 within one merge.

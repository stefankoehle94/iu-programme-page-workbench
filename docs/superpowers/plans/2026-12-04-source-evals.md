# Source evals: approve new hosts by a fixed list of evals

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A new source host is approved automatically (tier 2, with publisher) when it passes six fixed evals; the user only sees the result list and can overrule (the user 2026-12-04: "I dont want to approve much, build in a list of evals that approve it").

**Architecture:** `pipeline/source_evals.py` has a pure core `evaluate_host(...)` (no network: page, Impressum, referrer pages and fetch outcome go in, one pass/fail + evidence per eval comes out) and a runner `run_host_evals(...)` that fetches the page and its Impressum through `fetch_all` (host allowed only for that call, saved to its own folder, never `data/sources`). `record(...)` writes `data/sources/host_evals.json` and one decision per eval (slug `_sources`, step research, who pipeline). `with_approved_hosts(cfg)` / `sources_config()` merge approved hosts into the sources config, so every gate, discover and research see them. Words live in `config/source_evals.yaml`.

**Tech Stack:** Python 3.13, BeautifulSoup, httpx MockTransport in tests, YAML.

## Global Constraints
- Evals, all must pass: publisher, kind, trust_chain, no_user_content, technical, fit.
- Forums (question_only_hosts) are never approved, whatever the evals say.
- An approved host proves only what its fit eval showed: the field it was checked for (added to `independent_fields`), or terms (tier 2 + publisher only).
- No network in tests; fixtures under `tests/fixtures/source_evals/`.
- Never commit runtime data; tests never read `data/`.

## Decisions taken here (logged, engineering calls)
- Trust chain needs a referrer on a tier-2 host (an independent official source, incl. hosts approved by these evals). IU's own pages do not vouch for outside hosts.
- Licence for an eval-approved host: "Zitat mit Quellenangabe" (the safe default; a short quote with the publisher named).
- Kind: a reject marker (commercial form without public status, rating, forum, blog, news, lead-gen, private university) fails even when a public word is present too.
- Refresh: an approved or rejected host is re-evaluated when its Impressum text hash changes; otherwise its result stands.
- Overrule: `overrule(host, approve, reason)` logs who=user with `overrules=<decision id>`; the merged config follows the user's call.

## Review Focus
1. A forum that passes every other eval → still rejected (`test_forum_never_approved_even_if_evals_pass`).
2. A GmbH rating portal that mentions "Körperschaft des öffentlichen Rechts" in its text → rejected (`test_reject_marker_beats_public_word`).
3. Impressum missing or unreachable → publisher fails, never a pass (`test_no_impressum_fails_publisher`).
4. Referrer only on iu.de → trust_chain fails (`test_iu_page_does_not_vouch`).
5. Tests depend on repo data → conftest points approvals to a missing file (`test_suite_ignores_repo_approvals`).

### Task 1: core evals (+ fixtures, planted error per eval)
- [ ] Tests `tests/test_source_evals.py`: approve set (www.kmk.org, web.arbeitsagentur.de, www.wissenschaftsrat.de, fbts-ev.de); reject set (www.gutefrage.net, www.studis-online.de, www.fernstudi.net, www.studycheck.de, a private university, a blog); one planted failure per eval.
- [ ] Implement `evaluate_host`, `publisher_of`, `find_impressum_link`. PASS.

### Task 2: runner, record, merged config, refresh, overrule
- [ ] Tests: runner end to end with MockTransport (robots disallow → technical fails; http → fails), decisions per eval, merged config proves the field, refresh only on Impressum change, overrule.
- [ ] Implement. Wire `sources_config()` into run.py, research.py, discover.py, facts.py, fact_decide.py, questions.py. CLI `python -m pipeline.run source-evals`.
- [ ] Full suite; commit; report entry points (Build: term research; Workbench: result list).

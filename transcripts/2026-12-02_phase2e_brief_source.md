# 2026-12-02 · Phase 2e: programme brief as a source

## Goal
A new programme without an iu.de page (or with gaps on it) can be described by IU in a programme brief. The pipeline must quote it like a page, prove only IU's own offer with it, and never let it prove a claim about the outside world. Approved by the user ("Yes, build it").

## What was built (branch `claude/fact-sources-browser`)
- `pipeline/brief_source.py`: data/briefs/<slug>.yaml (written by the workbench form, app/briefs.py) becomes snapshot `src_brief-<slug>` (url brief://brief-<slug>, tier 1, hash, date = provided_at, provided_by as a role). One paragraph per sentence; field, model and provider are in the page, so any change gives a new hash.
- Facts by rule, no LLM: each sentence is one proposal (value = quote = the sentence); every gate runs (authority, marketing, model claim, promo price, valid_until, lead-in). Outside-world fields from a brief are rejected by the authority gate.
- Refused (no snapshot, old one removed): missing or non-role provided_by, missing date, wrong programme, no sentence, broken YAML or shape. A removed brief also removes its snapshot, so no decided fact survives on it.
- `config/sources.yaml` `brief_sources: {scheme: brief, tier: 1}`: briefs are allowed by config, not by special code. The fetcher never fetches a brief:// address.
- Brief-only programmes (hub_url "") fetch nothing and log no failure; `facts --programme X` / `--all` pick up the brief.
- Conflicts: brief and iu.de programme page have the same rank, so a disagreement is an exception for the user.

## Tests
`pytest`: 3005 passed. Planted errors: external field, missing provider/date, personal name, programme mismatch, marketing sentence, brief not allowlisted, stale snapshot, field/model/provider change, broken YAML, brief:// fetch, brief-only fetch. Each new check was switched off once; its plant failed. The sample brief exists only in test folders.

## What was corrected
- spec-guardian: briefs allowed via config (not code), gap list for a brief-only programme, quote check on brief facts. Handover §3.5/§3.6 are outdated (recognition is external; review queue replaced by auto-decide): Control passes this to IU · 1–3.
- Code review: stale snapshot kept decided facts alive; hash ignored field/model/provider; a broken brief crashed the run; brief:// not explicitly unfetchable.

## Open issues
- No real brief exists yet (none invented). The first real brief will show whether IU's wording passes the marketing and lead-in gates.
- images block is accepted but never used as proof (image handling is the images pipeline's job).

## Time spent
About 1.5 hours.

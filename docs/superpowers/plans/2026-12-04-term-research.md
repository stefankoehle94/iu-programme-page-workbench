# Term research during a build: plan (Build pages, 2026-12-04)

Task from Control, approved by the user 2026-12-04 ("Yes"). When the judge asks to explain a term
the glossary lacks, research a definition on approved hosts only. If one is found, verify it
word for word, add it, and let the reviser use it in the same build. Otherwise raise a
host-approval or gap item, and the reviser uses a plainer word.

## Engineering calls (mine, logged)

1. **What counts as "flagged".** A plain_words/jargon fix whose text asks to explain (terms.EXPLAIN),
   whose evidence has no glossary entry, and which is at most 4 words. A longer evidence is a
   phrase, not a term: it is not researched, and the reason is logged.
2. **Search on approved hosts.** No generic web search; only the fetch path:
   a. saved snapshots on tier-1/2 hosts (data/sources, data/glossary/sources): free, no request;
   b. the sitemaps listed in config/build.yaml `term_research.sitemaps`, each on an approved
      host. A page whose address contains every word of the term is a candidate (at most
      `max_pages` per term). Sitemaps and candidate pages go through `fetch_all`: allowlist,
      robots.txt, redirect checks, hash, date.
   Snapshots are saved to data/glossary/sources, never to data/sources, so fact extraction
   never reads them as IU-wide pages.
3. **Definition by rule, no model.** The quote is one sentence of the page text that names the
   term and defines it ("X ist/sind/bezeichnet/bedeutet …", "Unter X versteht man …"),
   40–300 characters long. A sentence that names the programme is skipped. The definition is
   that sentence, so it can't say more than its quote. An external host gets the
   "Laut <publisher>: " prefix from sources.yaml `publishers`. No new model and no spend.
4. **Verify** with `terms.verify_terms` against the saved snapshot text before adding.
5. **Where it's written.** data/glossary/researched.yaml, an entry with `added_by: research`,
   `checked: <date>`, url, quote, publisher and authority. config/terms.yaml stays the
   hand-checked file with its comments. The build loads both.
6. **Unapproved hosts.** Links on the scanned approved pages whose link text or nearby text
   names the term, pointing to a host that isn't tier 1/2, become approval items
   ("Approve <host> as a source?"). That host is never requested. If there is no such link,
   the item is a gap.
7. **Once per build, and not again until a source changes.** A per-build memo, plus
   data/glossary/research_log.json. A failed term keeps its fingerprint (the hashes of the
   approved saved snapshots and the term_research config) and is researched again only
   when that fingerprint changes.

## Wiring
- pipeline/build/term_research.py (new): find_definition, sitemap_candidates, link_hosts,
  Researcher.
- loop.py: the `research` callable is used before rewrite_explain_fixes. A found entry joins
  terms, facts_by_id, source_urls and agent_terms in the same build. The report and round
  get `term_research`.
- command.py: loads the researched glossary and builds the Researcher (real fetch).
- stop_card: `approvals` from term_research (unapproved host) and `gaps` (not found).
- rationale: one decision row per research result.

## Tests (no network): tests/test_term_research.py, planted cases
- A definition on an approved fixture page gives an entry: verified, written, and used by the
  reviser in the same build.
- A term found only behind a link to an unapproved host gives an approval item, no entry,
  and no request to that host.
- A term is not found: logged; a second build doesn't research it; a changed source does.
- A term is tried once per build.
- The fetch path: an unapproved host is never requested, a robots.txt disallow is not
  fetched, and snapshots carry a hash.
- A sentence with the programme name, or a non-definition sentence, is not a quote.

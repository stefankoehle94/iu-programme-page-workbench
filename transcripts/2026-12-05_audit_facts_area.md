# 2026-12-05 Code audit: fact-stage area (Control task, the user approved)

Area: fetch, research, discover, extract, facts, fact_decide, fact_record, source_evals,
refresh, questions, registry, brief_source, decisions, llm (+ browser, reproduce, hub_finder on
Control's request). Behaviour proof: tests/test_golden.py green without regenerating.

## Removed (unused, not named by a later phase)
- registry.RegistryBroken, registry.requests (+ unused only_on), registry.buildable, registry.sync
- facts.raw_id
- unused parameters variant_ids / audit_every of facts.review_reasons and facts.decide_status

## Kept (vulture flags them; callers outside pipeline/)
- decisions.load_decisions_safe, fact_decide.value_warnings, refresh.last_checked,
  refresh.promote_version: used by app/ (Workbench); registry.children: page tree, tests.

## Fixed
- bandit B324: decisions.py and facts.py sha1 -> usedforsecurity=False (ids unchanged).
- SSRF (fetch.refused, checked for the page and every redirect hop): only http(s); IP literals
  that are not global (loopback, private, link-local, metadata) and localhost are refused even if
  listed; answers above 20 MB refused (streamed); a huge robots.txt fails closed.
- Path traversal: decisions.safe_slug used wherever a slug becomes a file name (decisions,
  research, brief_source, questions, facts summary, refresh).
- llm.py: plain-text "not logged in" output now stops as ClaudeUnavailable (was a generic
  error); rate-limit text is retryable. Already fine: argument list, no shell, page text via
  stdin, account variables not passed on, nothing logged.
- Efficiency: the merged sources config was parsed per fact (fact_decide); now cached by file
  stamps. fact_decide._rules uses facts.load_rules (one loader).
- programme name removed from hub_finder's docstring (programme-name guard); test_config accepts
  an empty hub_url when the programme has a brief.

## Never stuck (tests/test_never_stuck_facts.py, 34 planted cases; renamed after Build added its own test_never_stuck.py)
fetch timeout, 429 retried, 403, robots refusal, redirect off the allowlist, redirect to a
private / non-http address, listed private IP, oversized answer, snapshot quality bad twice,
extractor bad JSON once/twice, busy model, conflict with no rule (card with the values), source
eval network error, claude missing / not logged in / timeout / rate limit, cache corruption,
broken decision log, unsafe slugs.

## Coverage
Area total 96% (lowest discover 91%); browser.py 27% -> 100%, reproduce.py 69% -> 97%
(tests/test_audit_error_paths_facts.py). pip-audit: no known vulnerabilities; bandit: no medium/high.

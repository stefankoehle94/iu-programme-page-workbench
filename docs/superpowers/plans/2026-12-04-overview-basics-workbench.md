# Overview page basics: Workbench tasks (W1, W2)

Parent plan: `docs/superpowers/plans/2026-12-04-overview-page-basics.md` (Shared contracts,
Session: Workbench). Spec §4.7. Tests first; each check gets a planted error.

## Calls made here (engineering; Control OK 2026-12-04)
- `pipeline/serve/` was deleted in the reset (e657b47). Rebuilt minimal: stdlib server bound to
  127.0.0.1 only (any other host raises), routes GET /p/<slug>/, GET /danke, POST /lead. No
  tracking (deferred). Never logs or stores the client address.
- CLI `python -m pipeline.run serve`; port from `config/settings.yaml` `leads.port` (8520).
- The Workbench preview (`app/data.py preview_html`) sets `<base href=iu.de>`; a relative form
  would post to iu.de. The preview already drops every `<form>` with the other active tags;
  `tests/test_preview_no_form.py` guards it (planted: taking `form` out of ACTIVE_TAGS fails).
  So the lead section shows without its form in the preview; the local server shows it whole.
- The form posts `application/x-www-form-urlencoded` to `/lead` with fields `programme`
  (hidden), `interest`, `first_name`, `last_name`, `email`, `phone`, `finder_answers`
  (optional JSON string). Success: 303 to `/danke`. Invalid: 400 page with the reason.
- The very same entry sent twice is stored once (any changed field = a new entry).
- POST /lead with an Origin other than the server's own is refused (403): no other web page can
  fill data/leads. Finder JSON is capped at 2 KB.
- The user 2026-12-04 ("Yes, add both"): page-view link "Open the page locally (test form)",
  shown only while 127.0.0.1:<leads.port> answers; "Start local page server" under System.

## Task W1a: lead store (`pipeline/serve/leads.py`, `tests/test_leads.py`)
- [x] Tests: `test_save_lead_writes_jsonl_with_mock_true`, `test_lead_rejects_empty_email`,
  `test_lead_rejects_bad_email_and_unknown_programme`, `test_lead_never_stores_ip` (extra keys
  incl. `ip`, `remote_addr` dropped), `test_same_lead_twice_is_stored_once`,
  `test_adapter_from_settings` (unknown adapter refused).
- [x] Implement `LeadRejected`, `save_lead(programme, entry, root=ROOT) -> dict`, adapter `mock`.

## Task W1b: server + thanks page (`pipeline/serve/server.py`, `pages.py`, `tests/test_serve.py`)
- [x] Tests: `test_server_binds_only_localhost` (planted host 0.0.0.0 raises),
  `test_post_lead_stores_and_redirects`, `test_post_lead_empty_email_is_400_and_stores_nothing`,
  `test_log_has_no_client_address`, `test_thanks_page_says_nothing_leaves`,
  `test_page_route_serves_built_page_only_for_known_slugs`, `test_cli_serve_registered`.
- [x] Implement.

## Task W1c: preview can't post (`tests/test_preview_no_form.py`)
- [x] Planted: a page with `<form action="/lead">` and `formaction` → preview has no `<form`,
  no `action=`, no `formaction`.

## Task W2: views (`app/leads_view.py`, `app/main.py` System, `app/page_checks.py`)
- [x] Tests (`tests/test_leads_view.py`): `test_leads_list_shows_mock_label`,
  `test_bad_lead_lines_are_skipped`, `test_new_checks_in_groups` (the 7 contract names get a
  plain label and a group even before config/build.yaml lists them).
- [x] Implement; full suite; one commit.

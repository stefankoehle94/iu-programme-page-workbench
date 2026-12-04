# Overview Page Basics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every overview page gets the content basics (hook, why / why IU / after, layer cards, interactive slot, one cost & time table, recognition, mock lead form, contact) and IU pictures, built by the pipeline from facts.

**Architecture:** Three builder sessions, each on its own branch from main (after Control merges `e4d579d`): Facts (fields), Build pages (structure, prompts, checks, render), Workbench (lead adapter, views). They meet only at the contracts below. Each session expands its section into TDD tasks in its own plan file before coding.

**Tech Stack:** Python 3.13, pytest, Streamlit (Workbench), stdlib HTTP server (`pipeline/serve/server.py`), `claude -p` models (config/models.yaml), YAML config.

**Spec:** `docs/superpowers/specs/2026-12-04-overview-page-basics-design.md` (approved by the user 2026-12-04; §10a = Control's calls).

## Global Constraints
- No invented fact, number, role, rating or promise; a block without facts is left out (spec §3 anti-goals).
- Facts with status `approved` or `auto_accepted` only; ratings/awards via exception path `proof_badge_from_iu` (fields `rating`, `award` only).
- No programme name in code or defaults (existing guard test).
- Primary CTA „Studienplatz sichern", secondary „Studienbroschüre anfordern"; Du; no hype; no source names in page text (`no_proof_on_page`).
- The lead form never sends data off the machine; entries carry `"mock": true`.
- Executors never run builds on `data/`; the user clicks Create page / Rebuild.
- Every new check has a planted error that makes it fail, plus a known-good case.
- Visual design: reuse the existing page CSS and IU tokens; no new design system.

## Review Focus
1. A programme with **one** study model (no dual): no 0 € chip, one card, finder shows no model question → `test_finder_single_model_has_no_model_question` (Build T4).
2. A programme with **no** professional_recognition fact: page passes `top_facts` → `test_top_facts_if_present_absent_is_pass` (Build T1).
3. A rating fact from a non-iu.de page tries `proof_badge_from_iu` → rejected → `test_proof_badge_requires_iu_source` (Facts T2).
4. Lead form submitted twice / with empty email → one entry, error shown, nothing stored for invalid → `test_lead_rejects_empty_email` (Workbench T1).
5. No IU picture matches a slot → slot empty, no broken `<img>` → `test_empty_image_slot_renders_nothing` (Build T5).

---

## Shared contracts (all sessions use these exact names)

**Facts fields** (in `data/facts/<slug>.json`, extracted for any programme):
`career_roles` (value: `{"role": str, "description": str}`), `locations` (value: list[str]; plus `virtual_campus: bool`), `trial_month`, `contact_channels` (value: list of `{"kind": "callback"|"phone"|"whatsapp"|"email"|"advice", "label": str}`), `brochure_contents` (value: list[str]), `rating` (value: `{"score": str, "scale": str, "label": str}`), `award` (value: `{"name": str, "year": str|None}`). Existing: `professional_recognition`, `study_start`, `weekly_hours`, `study_models`, `price`, `duration`, `funding`.

**Config:**
- `config/page_types.yaml` `overview.sections: [hero, why, why_iu, models, cost_time, admission, content, recognition, lead, faq, contact]`, `overview.interactive: finder` (allowed: `finder|calculator|boxes`).
- `config/settings.yaml` `top_facts_if_present: [professional_recognition]`.
- `config/build.yaml` `no_risk_stats_fields: [automation_risk]`; checks `fact_once, hook_framing, layer_cards, faq_answer_first, mock_honest, no_risk_stats, images_logged` added to `check_groups`.
- `config/settings.yaml` `leads: {adapter: mock, path: data/leads}`.

**page.json additions** (Build writes, Workbench reads):
`hero: {"hook": {"text": str}, "chips": [{"label": str, "value": str, "fact_ids": [str]}], "proof": [{"kind": "recognition"|"rating"|"award", "label": str, "fact_id": str}]}`,
`model_cards: [{"model": str, "href": str, "what": str, "who": str, "bullets": [str], "image": str|None, "fact_ids": [str]}]`,
`interactive: {"kind": "finder"|"calculator"|"boxes", "questions": [{"id": str, "text": str, "options": [{"label": str, "models": [str]}], "fact_ids": [str]}]}`,
`role_cards: [{"role": str, "text": str, "image": str|None, "fact_ids": [str]}]`, `lead: {"contents": [str], "fact_ids": [str]}`.

**Image slots** (`data/images/<slug>/manifest.json` `slot`): `hero`, `role:<n>`, `model:<study model>`, `why_iu`, `lead`.

**Lead endpoint:** `POST /lead` on `pipeline/serve/server.py` → `pipeline/serve/leads.py: save_lead(programme: str, entry: dict) -> dict` (returns the stored entry; raises `LeadRejected` on invalid). Stored as one line in `data/leads/<programme>.jsonl` with `{"at", "programme", "interest", "first_name", "last_name", "email", "phone", "finder_answers", "mock": true}`.

---

## Session: Facts (branch from main after the merge)

### Task F1: Extract the new fields for any programme
**Files:** `pipeline/extract.py`, `config/fact_fields.yaml` (or the existing field list), prompts under `prompts/`; Test: `tests/test_basics_fields.py`
- [ ] Failing tests on saved snapshots (fixtures copied from `data/sources/src_iu-de_bachelor_soziale-arbeit/`): `test_locations_from_faq_city_list` (24 cities + virtual campus), `test_contact_channels_from_footer`, `test_brochure_contents_from_box` (3 items), `test_career_roles_have_role_and_description`; a second fixture from another programme's iu.de page proves no Soziale-Arbeit-specific code.
- [ ] Implement; each fact keeps quote + source as today.
- [ ] Run `.venv/bin/python -m pytest -q tests/test_basics_fields.py`: PASS. Commit.

### Task F2: `proof_badge_from_iu` exception path
**Files:** `pipeline/fact_decide.py`, `config/source_rules.yaml`; Test: `tests/test_proof_badge.py`
- [ ] Tests: `test_rating_from_iu_page_auto_accepted`, `test_proof_badge_requires_iu_source` (non-iu.de → not accepted), `test_proof_badge_only_rating_and_award` (field `price` can't use it).
- [ ] Implement; the decision is logged with reason "proof badge as shown on iu.de (the user 2026-12-04)". Full suite green; report one commit.

## Session: Build pages

### Task B1: Config, section order, top facts if present
**Files:** `config/page_types.yaml`, `config/settings.yaml`, `pipeline/build/request.py`, `pipeline/build/gates.py`; Test: `tests/test_basics_structure.py`
- [ ] Tests: `test_overview_section_order`, `test_top_facts_if_present_absent_is_pass`, `test_top_facts_if_present_missing_fails` (fact exists, page omits it).
- [ ] Implement; remove the "Kurz und knapp" fact box. Commit.

### Task B2: Writer/reviser/judge prompts for the new sections
**Files:** `prompts/writer.md`, `prompts/reviser.md`, `prompts/judge.md`, `docs/style_guide.md` (rules R1, R2, R7, roles, why_iu), `docs/page_blueprint.md` (Part 3 = this structure); Test: fake-model scenario in `tests/test_build_loop.py`
- [ ] Scenario test: a fake writer output with all new sections passes; one with the IAB automation sentence fails `no_risk_stats`. Commit.

### Task B3: Checks R1, R2, R5, R7
**Files:** `pipeline/build/gates.py` (or `pipeline/checks/`); Test: `tests/test_basics_checks.py`
- [ ] Planted fails: `test_fact_once_ects_three_sections_fails`, `test_fact_once_chip_plus_sentence_other_section_passes` (spec §10a.5), `test_hook_with_digits_fails`, `test_hook_with_fact_id_fails`, `test_faq_yes_no_without_ja_nein_fails`, `test_no_risk_stats_fails`. Known-good for each. Commit.

### Task B4: Hero chips, proof strip, model cards, layer check, interactive slot
**Files:** `pipeline/build/render.py`, new `pipeline/build/blocks.py`; Test: `tests/test_basics_blocks.py`
- [ ] Tests: `test_chips_from_facts_only`, `test_zero_euro_chip_only_with_dual_fact`, `test_layer_cards_missing_card_fails`, `test_finder_single_model_has_no_model_question`, `test_interactive_kind_from_config` (finder/calculator/boxes each render; finder has no network call in its JS).
- [ ] Also: `test_cost_time_one_table_per_page`, `test_role_cards_from_career_roles`, `test_why_iu_bullets_cite_offer_facts`, `test_contact_block_only_with_contact_fact`.
- [ ] Implement `build_hero(facts) -> dict`, `build_model_cards(facts, model_links) -> list[dict]`, `build_interactive(kind, facts) -> dict`, `build_cost_time(facts) -> dict`, `build_role_cards(facts) -> list[dict]`, `build_contact(facts) -> dict|None`. Commit.

### Task B5: Pictures per slot, lead section markup, mock honesty
**Files:** `pipeline/images/select.py`, `pipeline/build/render.py`; Test: `tests/test_basics_images_lead.py`
- [ ] Tests: `test_role_and_model_slots_matched_by_section_and_alt`, `test_empty_image_slot_renders_nothing`, `test_images_logged_fails_without_log_entry`, `test_lead_form_posts_to_local_lead_endpoint`, `test_mock_honest_fails_on_sicher_uebertragen`.
- [ ] Implement. Full suite green; report one commit.

## Session: Workbench

### Task W1: Lead adapter + endpoint
**Files:** create `pipeline/serve/leads.py`, modify `pipeline/serve/server.py`, `pipeline/serve/pages.py` (thanks page wording: principle 5 now "nothing leaves the machine; test entries only"); Test: `tests/test_leads.py`
- [ ] Tests: `test_save_lead_writes_jsonl_with_mock_true`, `test_lead_rejects_empty_email`, `test_lead_never_stores_ip`, `test_adapter_from_settings`.
- [ ] Implement `save_lead(programme, entry) -> dict`, `LeadRejected`. Commit.

### Task W2: Workbench views
**Files:** `app/main.py`, `app/page_checks.py`; Test: `tests/test_leads_view.py`, existing check-group tests
- [ ] Tests: `test_leads_list_shows_mock_label`, `test_new_checks_in_groups` (the 7 names from the contracts appear in the page view's groups).
- [ ] Implement a "Leads (mock)" list under System; new checks in the page view. Full suite green; report one commit.

## Control
- [ ] Merge `e4d579d` (tested on scratch branch `control-tone`) before dispatch; restart 8501.
- [ ] Dispatch the three sessions with this plan + the spec; merge each reported commit after a green full suite; restart 8501.
- [ ] Then ask the user to Rebuild Soziale Arbeit and Create page for Psychologie; diagnose from report.json.
- [ ] After the merge: start the "Journey, tracking, A/B, personalisation" design session (the user's approved order).

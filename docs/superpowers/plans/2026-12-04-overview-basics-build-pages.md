# Overview Page Basics — Build pages session Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The overview page gets the §4 section set (hero hook + chips + proof strip, why, why at IU, model cards + interactive slot, one cost & time table, recognition, lead form, FAQ, contact), the R1/R2/R3/R5/R6/R7/R8 checks, and pictures per slot, all built from facts.

**Architecture:** Config names the sections and the interactive kind; `pipeline/build/blocks.py` builds the code-made blocks (chips, proof, cards, table, finder, contact, lead) from usable facts; `pipeline/build/basics_checks.py` holds the new gates, which `run_gates` appends; the template renders each block and nothing when a block is empty. The writer writes only prose (hook, why/why_iu sentences, section text); everything with a number comes from code.

**Tech Stack:** Python 3.13, pytest, Jinja2 template `templates/programme.html.j2`, `templates/page.css`, YAML config.

**Spec:** `docs/superpowers/specs/2026-12-04-overview-page-basics-design.md` (§4, §5, §7, §10a) and the shared plan `docs/superpowers/plans/2026-12-04-overview-page-basics.md` (Shared contracts; Session: Build pages B1–B5).

## Global Constraints
- Contract names exactly as in the shared plan: page.json `hero{hook{text},chips[{label,value,fact_ids}],proof[{kind,label,fact_id}]}`, `model_cards[{model,href,what,who,bullets,image,fact_ids}]`, `interactive{kind,questions[{id,text,options[{label,models}],fact_ids}]}`, `role_cards[{role,text,image,fact_ids}]`, `lead{contents,fact_ids}`; fact fields `career_roles`, `locations`, `trial_month`, `contact_channels`, `brochure_contents`, `rating`, `award`; image slots `hero`, `role:<n>`, `model:<study model>`, `why_iu`, `lead`; `POST /lead`.
- Config: `page_types.overview.sections: [hero, why, why_iu, models, cost_time, admission, content, recognition, lead, faq, contact]`, `page_types.overview.interactive: finder` (allowed `finder|calculator|boxes`), `settings.top_facts_if_present: [professional_recognition]`, `build.no_risk_stats_fields: [automation_risk]`.
- New check names: `fact_once, hook_framing, layer_cards, faq_answer_first, mock_honest, no_risk_stats, images_logged`, each in `check_groups` and the catalogue, each with a planted error and a known-good case.
- Usable facts only (`approved`, `auto_accepted`; `rating`/`award` arrive auto_accepted via Facts' `proof_badge_from_iu`). A block with no facts is left out — never filled.
- No programme names in code, config or prompts (guard test). No source names in page text. No new design system: reuse `templates/page.css` tokens.
- The page makes no network call except `POST /lead`. Tests never read the live `data/`; no builds on `data/`.

## Review Focus
1. One study model, no dual: no 0 € chip, one card, the finder has no question that doesn't split models → `test_finder_single_model_has_no_model_question` (Task 4).
2. No professional_recognition fact: `top_facts` passes → `test_top_facts_if_present_absent_is_pass` (Task 1).
3. No IU picture for a slot → nothing rendered, no `<img>` without src → `test_empty_image_slot_renders_nothing` (Task 5).
4. FAQ repeats a fact the body already says (FAQ is a different job) → `fact_once` ignores the faq section → `test_fact_once_ignores_faq` (Task 3).
5. Facts session hasn't landed: none of the new fields exist → page still builds; role cards, contact, proof badges, lead contents are absent, not invented → `test_blocks_absent_without_new_fields` (Task 4).

---

### Task 1: Section order, top facts if present, fact box gone

**Files:**
- Modify: `config/page_types.yaml` (overview.sections, interactive, deciding_questions), `config/build.yaml` (`sections`: new keys why, why_iu, cost_time, lead, contact replace cost, time_model, career, next_step; `cta.places: [hero, cost_time]`, `cta.secondary.places: [hero, lead]`; `fact_box` no longer rendered), `config/settings.yaml` (`top_facts_if_present`), `pipeline/build/loop.py` (top facts), `pipeline/build/render.py` (CTA_SECTION → `contact`; no fact box section), `pipeline/build/request.py`
- Test: `tests/test_basics_structure.py`; update the tests that pin the old keys

**Interfaces:**
- Produces: section keys above; `top_facts_check(top, top_if_present, usable_fields, all_fields) -> CheckResult` in `pipeline/build/loop.py` (gate name stays `top_facts`).

- [ ] **Step 1: Failing tests**: `test_overview_section_order` (page_types order == the contract list; build.yaml defines every key); `test_top_facts_if_present_absent_is_pass` (no professional_recognition fact anywhere → not a gap); `test_top_facts_if_present_missing_fails` (fact exists but isn't usable on the page → `top_facts` fails naming it); `test_no_fact_box_section_rendered` (no `data-section="fact_box"`, no „Kurz und knapp").
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_basics_structure.py` → FAIL.
- [ ] **Step 3: Implement.** `why` takes career fields (`career_roles, career_fields, next_degree, career_pay, career_demand`), `why_iu` offer fields (`nc, trial_month, study_start, locations, weekly_hours, learning_method`), `cost_time` (`price, duration, weekly_hours, study_start, funding`), `recognition` keeps `ects`; `lead`, `contact` have no writer fields. "Present" = the field is in the fact doc with any status.
- [ ] **Step 4: Run** the file plus the old-key tests → PASS.
- [ ] **Step 5: Commit** "Overview sections B1".

### Task 2: Prompts, style guide, blueprint

**Files:** `prompts/writer.md` (v12), `prompts/reviser.md` (v13), `prompts/judge.md` (v13), `pipeline/build/agents.py` (writer schema: optional `hook` string), `pipeline/build/loop.py` (`assemble` puts `hook` into `page["hero"]["hook"]`), `docs/style_guide.md` (R1, R2, R7, role cards, why_iu), `docs/page_blueprint.md` (Part 3 = this structure); Test: `tests/test_basics_prompts.py`

**Interfaces:**
- Consumes: Task 1 section keys. Produces: `page["hero"]["hook"] = {"text": str}` (no fact_ids key unless the writer gave some, which Task 3 fails).

- [ ] **Step 1: Failing tests**: `test_writer_schema_accepts_hook`; `test_scenario_all_new_sections_passes` (fake writer output with hook + sentences in why, why_iu, cost_time, recognition → auto_released); `test_scenario_iab_sentence_fails_no_risk_stats` (same plus a sentence citing an automation fact → round fails `no_risk_stats`); `test_prompts_name_r1_r2_r7` (writer names "each fact once", "hook", no automation numbers; judge names "natural" hook check and FAQ answer-first).
- [ ] **Step 2–4:** run → FAIL, implement, run → PASS (the scenario test passes after Task 3).
- [ ] **Step 5: Commit** with Task 3.

### Task 3: Checks R1, R2, R5, R7

**Files:** Create `pipeline/build/basics_checks.py`; modify `pipeline/build/gates.py` (`run_gates` appends them), `config/build.yaml` (catalogue rows, check_groups, `no_risk_stats_fields`, `no_risk_stats_words`, `hook_claim_words`, `faq_yes_no_openers`, check_fixes); Test: `tests/test_basics_checks.py`

**Interfaces:**
- Produces: `check_fact_once(page) -> CheckResult`, `check_hook_framing(page, cfg) -> CheckResult`, `check_faq_answer_first(page, cfg) -> CheckResult`, `check_no_risk_stats(page, facts_by_id, cfg) -> CheckResult`. Each is `not_run` when its input is missing (no hook, no FAQ, no sentences).

- [ ] **Step 1: Planted fails + known-good**: `test_fact_once_ects_three_sections_fails` (same ects fact id cited in hero, models, recognition); `test_fact_once_chip_plus_sentence_other_section_passes`; `test_fact_once_sentence_repeats_table_value_same_section_fails` (§10a.5); `test_fact_once_ignores_faq`; `test_hook_with_digits_fails` ("180 ECTS"); `test_hook_with_claim_word_fails` ("garantiert"); `test_hook_with_fact_id_fails`; `test_plain_hook_passes`; `test_faq_yes_no_without_ja_nein_fails` (BAföG question "Kann ich BAföG bekommen?" answered "Das Studium …"); `test_faq_yes_no_with_ja_passes`; `test_faq_w_question_is_not_judged_yes_no`; `test_no_risk_stats_fails` (sentence citing a fact of field automation_risk, and one citing career_future whose quote says "von Maschinen ausgeführt"); `test_no_risk_stats_demand_projection_passes`.
- [ ] **Step 2–4:** run → FAIL, implement, run → PASS. Rules: fact_once compares fact ids across prose sections except `faq`; a summary value repeated by a sentence of the same section fails (number match against the summary's values). no_risk_stats: field in `no_risk_stats_fields`, or a `career_*` fact whose quote matches `no_risk_stats_words` (today the IAB number sits in `career_future`).
- [ ] **Step 5: Run full suite in background; commit** "Overview basics B1–B3"; report to Control if B4–B5 are still far.

### Task 4: Blocks: hero chips, proof strip, model cards + layer check, interactive slot, cost & time, roles, why_iu, contact

**Files:** Create `pipeline/build/blocks.py`; modify `pipeline/build/loop.py` (`assemble` sets `hero`, `model_cards`, `interactive`, `role_cards`, `lead`, `contact`, cost_time table), `pipeline/build/basics_checks.py` (`check_layer_cards`), `templates/programme.html.j2`, `templates/page.css` (reuse tokens); Test: `tests/test_basics_blocks.py`

**Interfaces:**
- Consumes: usable facts; `model_links(facts)` and `model_family` from loop.py.
- Produces: `build_hero(facts) -> dict`, `build_model_cards(facts, model_links) -> list[dict]`, `build_interactive(kind, facts) -> dict`, `build_cost_time(facts) -> dict` (`{"rows": [{"model","time_model","duration","weekly_hours","price","start","fact_ids"}]}`), `build_role_cards(facts) -> list[dict]`, `build_contact(facts) -> dict | None`, `build_lead(facts) -> dict | None`, `check_layer_cards(page, facts) -> CheckResult`.

- [ ] **Step 1: Failing tests**: `test_chips_from_facts_only` (degree, shortest duration, lowest regular price "ab 259 € im Monat"; every chip has fact_ids; a missing fact = no chip); `test_zero_euro_chip_only_with_dual_fact` (funding fact quote with "0 €"/"0€" → "0 € im Dualen Studium" chip; none without); `test_proof_strip_only_from_facts` (recognition + rating + award facts → badges; none without); `test_layer_cards_missing_card_fails` (2 study models, 1 card) and its known-good; `test_finder_single_model_has_no_model_question`; `test_finder_questions_split_models` (each question's options lead to ≥2 different model sets; questions from admission_ohne_abitur, funding/practice of the dual model, weekly_hours); `test_interactive_kind_from_config` (finder, calculator, boxes each render; the page's script has no `fetch(`/`XMLHttpRequest` except the lead POST to `/lead`); `test_cost_time_one_table_per_page` (model · time model split from the price fact's model string; one `<table>` on the page); `test_role_cards_from_career_roles`; `test_why_iu_bullets_cite_offer_facts` (every why_iu sentence cites exactly one offer fact); `test_contact_block_only_with_contact_fact`; `test_blocks_absent_without_new_fields`.
- [ ] **Step 2–4:** run → FAIL, implement, run → PASS. The calculator's numbers are computed in the page from embedded fact values (price × months), shown as „regulär"; the calculator gets `fact_ids` for the trace.
- [ ] **Step 5: Commit** with Task 5.

### Task 5: Pictures per slot, lead section markup, mock honesty, images_logged

**Files:** `config/images.yaml` (slots `why_iu`, `lead`, `role:<n>`, `model:<m>` with section ids/heading words), `pipeline/images/select.py` (`_slot_of`/`_assign` for role and model slots by section + IU alt), `pipeline/build/basics_checks.py` (`check_mock_honest(html, cfg)`, `check_images_logged(page, manifest)`), `pipeline/build/render.py` + template (images per slot, lead form `data-lead` posting to `/lead` with `mock` hidden field and finder answers); `config/build.yaml` (`mock_honest_words: ["sicher übertragen", "gesendet", "verschlüsselt übertragen"]`); Test: `tests/test_basics_images_lead.py`

**Interfaces:**
- Consumes: manifest `images[{slot, file, alt, why, source_url}]` and `selection_log.json`.
- Produces: page.json `image` on role/model cards (slot name or None).

- [ ] **Step 1: Failing tests**: `test_role_and_model_slots_matched_by_section_and_alt`; `test_empty_image_slot_renders_nothing`; `test_images_logged_fails_without_log_entry` and known-good; `test_lead_form_posts_to_local_lead_endpoint` (form method post, endpoint `/lead`, fields interest, first_name, last_name, email, phone, consent; brochure contents list from `brochure_contents`); `test_mock_honest_fails_on_sicher_uebertragen` and known-good.
- [ ] **Step 2–4:** run → FAIL, implement, run → PASS.
- [ ] **Step 5: Full suite green** (`.venv/bin/python -m pytest -q`), code-reviewer pass, commit "Overview basics B4–B5", report the commit to Control with gaps (fields Facts hasn't delivered show as absent blocks).

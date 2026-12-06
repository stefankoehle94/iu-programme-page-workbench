# Personalisation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build every overview page with its personalisation variations, check each variation in its own page context, serve the right view per visitor on the local server, track locally, A/B-test variations, and show and explain all of it in the Workbench.

**Architecture:** One page per programme plus a `variants` block in `page.json` (slot alternatives + rules), built from `config/personalisation.yaml`. A pure `resolve()` turns page + (interest, stage, arms) into one view; checks and the server only ever use resolved views. Tracking and experiments reuse the pre-reset code from tag `before-reset-2026-12-02`, adapted to segments and slots.

**Tech Stack:** Python 3, PyYAML, Jinja2 (`templates/programme.html.j2`), BeautifulSoup (checks), stdlib `http.server` (local server), Streamlit (Workbench), pytest.

**Spec:** `docs/superpowers/specs/2026-12-06-personalisation-design.md` (approved 2026-12-06). Read it with this plan; § references below point there.

## Global Constraints
- Primary button label is always „Studienplatz sichern"; only the secondary changes by stage: exploring → brochure, comparing → advisor (Studienberatung), deciding → none. Only exception: the E-swap test arm (§7a.2).
- Interests: `default`, `no_abitur`, `working_professional`, `career_changer`, `first_degree` (Master only, needs `admission_first_degree`), `cost`. Stages: `exploring`, `comparing`, `deciding`. No school-leaver interest.
- Precedence: saved profile > link params > referrer category > default. The visitor never picks an interest (spec decision 11): no chips, no „ändern", no „Angepasst" label. Stage only moves up within a visit.
- A variation never removes a section or fact; the `lead` section is on every view.
- Default view stays live per segment until the user approves a personalised winner (decision 10).
- Nothing written to browser storage before „Ja"; „Ja"/„Nein" equal size, colour, position, first layer.
- Referrer: host only → category (`search`, `ai_assistant`, `social`, `email`, `none`); the full URL is never stored. AI assistant entry starts at `comparing`.
- Retention: anonymous events 90 days, consented profile 30 days, leads until deleted.
- Studienplatz form fields come from iu.de's own form as facts; missing = gap, never invented.
- Every simulated result is labelled SIMULATED; the user approves every winner while visitors are simulated.
- Everything binds to 127.0.0.1; no request leaves the machine.
- CLAUDE.md rules apply: test-engineer writes tests + planted errors before any check; code-reviewer after each change; one branch per part, Control merges after a green full suite.
- Workbench layout changes (Part E) are shown to the user as a mockup and need their OK before building (memory: no silent UI changes; links, not radios, for navigation).

## Review Focus
1. A programme whose facts meet no interest's `needs` → only the default view exists, view checks run on the default (status pass/fail, never not_run). Test in Task A2 and B1.
2. Unknown or hostile `?intent=` / `?stage=` / `?ch=` values (e.g. `?intent=<script>`) → default view, 200, raw value never echoed or stored. Test in Task A4 and C1.
3. A referrer with personal data in path or query (`https://mail.example/?to=a@b.de`) → only the category is kept. Test in Task A4 and C3.
4. A fact removed after the build, so an interest's `needs` no longer holds → that interest resolves to default and `variant_spec_fits` fails with the reason. Test in Task B2.
5. „Nein" or no choice at all → zero `localStorage`/`sessionStorage` writes and byte-identical page apart from the bar. Test in Task C2.

---

## Part A — Spec, build, resolve (branch `claude/personalisation-build`)

### Task A1: Variation spec and config fixes

**Files:**
- Create: `config/personalisation.yaml`, `pipeline/personalise/__init__.py`, `pipeline/personalise/spec.py`
- Modify: `config/page_types.yaml` (`inputs.audience_intent` add `cost`; `page_types.overview.next_step` → `secondary_by_stage: {exploring: brochure, comparing: advisor, deciding: none}`), `pipeline/build/request.py:85-88` (`next_step` reads the new key; primary stays `secure_place`)
- Test: `tests/test_personalise_spec.py`

**Interfaces:**
- Produces: `load_spec(path: Path | None = None) -> dict`; `validate_spec(spec: dict, build_cfg: dict, fact_fields: dict) -> list[str]` (plain-English errors; empty = valid). Spec shape exactly as §6.3 (`interests.<name>.needs|hook|move_up|model_first|slot`, `stages.<name>.secondary`, `signals.referrer_categories`, `signals.stage_rules`). `MODEL_FIRST_RULES = ("admits_without_abitur", "part_time", "most_flexible", "matches_first_degree", "lowest_price", "none")`.

- [ ] **Step 1: Write failing tests**
```python
def test_shipped_spec_is_valid(): assert validate_spec(load_spec(), load_build_config(), load_fact_fields()) == []
def test_unknown_section_named(): spec = {**load_spec()}; spec["interests"]["cost"]["move_up"] = "costs"
    # → error contains "cost: move_up 'costs' is not a section"
def test_unknown_fact_field_named(): needs [{field: "nope"}] → error contains "'nope' is not a fact field"
def test_unknown_model_rule_named(): model_first {rule: "random"} → error names the allowed rules
def test_first_degree_needs_master_field(): load_spec()["interests"]["first_degree"]["needs"] == [{"field": "admission_first_degree"}]
def test_secondary_by_stage(): page_types overview secondary_by_stage == {"exploring": "brochure", "comparing": "advisor", "deciding": "none"}
def test_primary_never_changes(): next_step(req, pt)["key"] == "secure_place" for every journey_stage
```
- [ ] **Step 2:** `pytest tests/test_personalise_spec.py -v` → FAIL (module missing).
- [ ] **Step 3:** Write `config/personalisation.yaml` (all six interests; referrer host lists per category). `needs` use existing fields only: no_abitur `[admission_ohne_abitur]`; working_professional `[{field: study_models, value_contains: "Fernstudium"}]`; career_changer `[career_roles, study_models]`; first_degree `[admission_first_degree]`; cost `[price]`. Test-group slots (default first): `slot_tool` {finder, calculator, boxes}, `lead_form_steps` {2, 1} (U2), `sticky_bar` {off, on} (K4), `cta_swap` {standard, swapped} (E-swap) and `spec.py`. Fix `page_types.yaml` and `request.py`.
- [ ] **Step 4:** `pytest tests/test_personalise_spec.py tests/test_cta_secure_place.py tests/test_build_inputs.py -v` → PASS.
- [ ] **Step 5:** Commit `Personalisation spec + secondary CTA by stage`.

### Task A2: Build the variants block

**Files:**
- Create: `pipeline/personalise/variants.py`
- Modify: `pipeline/build/blocks.py` (`build_interactive` accepts `preset: dict | None`), `pipeline/build/loop.py:457` (after `set_blocks`, call `build_variants`)
- Test: `tests/test_personalise_variants.py`

**Interfaces:**
- Consumes: `load_spec`, `validate_spec` (A1); `set_blocks`, `build_interactive` (existing).
- Produces: `build_variants(page: dict, usable: list[dict], spec: dict, build_cfg: dict, hooks: dict[str, str]) -> dict` returning
  `{"slots": {"hero_hook": {"group": "interest", "alternatives": {interest: {"text": str}}}, "slot_tool": {"group": "interest", "alternatives": {interest: {"kind": str, "preset": dict}}}, "second_cta": {"group": "stage", "alternatives": {stage: str}}}, "rules": {interest: {"move_up": str, "model_first": [model_name, ...]}}, "skipped": [{"interest": str, "reason": str}]}`.
  `default` is always present in every slot. Stored at `page["variants"]`.
- `model_order(rule: str, model_cards: list[dict], facts: list[dict]) -> list[str]`: model names in display order; unknown data → original order.

- [ ] **Step 1: Write failing tests** (fixture facts in `tests/fixtures/personalise/`):
  - `test_interest_skipped_when_need_missing`: facts without `admission_ohne_abitur` → `no_abitur` not in any slot; `skipped == [{"interest": "no_abitur", "reason": "fact admission_ohne_abitur missing"}]`.
  - `test_no_interest_met_gives_default_only` (Review Focus 1): every slot has only `default`; `rules == {}`.
  - `test_cost_gets_calculator`: `slots.slot_tool.alternatives.cost.kind == "calculator"`.
  - `test_no_abitur_finder_preset`: preset `{"abitur": "nein"}`.
  - `test_lowest_price_order`: cards with regular prices 329/259 € → first is the 259 € model.
  - `test_hook_without_text_skips_interest`: hooks lacks `cost` → `cost` in `skipped` with reason "no hook written".
  - `test_rules_keep_order_without_data`: one test per `model_first` rule (`admits_without_abitur`, `part_time`, `most_flexible`, `matches_first_degree`, `lowest_price`) with the deciding fact missing → original card order.
  - `test_test_slots_present`: `lead_form_steps`, `sticky_bar`, `cta_swap` slots exist, group `test`, alternative `default` = today's behaviour (2 steps, off, standard).
  - `test_second_cta_by_stage`: `{"exploring": "brochure", "comparing": "advisor", "deciding": "none"}`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement `build_variants`, `model_order`; wire into `loop.py` after `set_blocks`.
- [ ] **Step 4:** `pytest tests/test_personalise_variants.py tests/test_basics_blocks.py tests/test_build_loop.py -v` → PASS.
- [ ] **Step 5:** Commit `Variants block built with the page`.

### Task A3: Writer writes one hook per interest; judge checks each in the hero

**Files:**
- Modify: `pipeline/build/agents.py:29-30` (schema: `hooks: {type: object, additionalProperties: {type: string, minLength: 1}}`, required key `default`), writer prompt/payload (list of interests whose `needs` hold, with each hook's topic and `from_fields` facts), `pipeline/build/loop.py:492` (store `hooks`; hero `hook` = `hooks.default`), `pipeline/build/loop.py:673` (one judge head item per hook, id `hook:<interest>`, section `hero`, type `framing`), `pipeline/build/basics_checks.py:62` (`check_hook_framing` checks every alternative; issue text starts with `hook <interest>:`)
- Test: `tests/test_personalise_hooks.py`, planted error `tests/planted_errors/personalise/hook_with_number.json`

**Interfaces:**
- Consumes: `build_variants(..., hooks=out["hooks"])` (A2).
- Produces: `page["variants"]["slots"]["hero_hook"]` filled; judge verdict ids `hook:<interest>`.

- [ ] **Step 1: Write failing tests** (test-engineer first: planted errors before the check change)
  - `test_writer_schema_requires_default_hook`; `test_judge_payload_has_one_item_per_hook` (3 hooks → ids `hook:default`, `hook:no_abitur`, `hook:cost`, all section `hero`);
  - `test_hook_framing_fails_on_any_alternative`: `hooks.cost = "Ab 259 € im Monat"` → fail, issue starts `hook cost:` (planted);
  - `test_hook_framing_passes_clean_alternatives`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement as listed. Reviser fixes a failing hook alternative like any sentence; a hook still failing after the loop is dropped and its interest goes to `skipped` ("hook failed: <issue>").
- [ ] **Step 4:** `pytest tests/test_personalise_hooks.py tests/test_basics_prompts.py tests/test_basics_checks.py -v` → PASS.
- [ ] **Step 5:** Commit `Hooks per interest, judged in the hero`.

### Task A4: Placement and resolve

**Files:**
- Create: `pipeline/personalise/place.py`, `pipeline/personalise/resolve.py`
- Test: `tests/test_personalise_place.py`, `tests/test_personalise_resolve.py`

**Interfaces:**
- Produces:
  - `referrer_category(referrer: str | None, spec: dict) -> str` (host only; returns one of the five categories).
  - `place(signals: dict, spec: dict, page: dict) -> dict` with `{"interest", "stage", "channel", "reasons": [str]}`. `signals` keys: `intent`, `stage`, `ch`, `referrer`, `profile`, `lead_token` (any may be missing; a valid `lead_token` = known lead → `deciding`). Unknown values ignored with a reason; interests not in the page's variants fall back to `default` with reason.
  - `resolve(page: dict, interest: str, stage: str, arms: dict[str, str] | None = None) -> dict`: deep copy without `variants`, with `page["view"] = {"interest", "stage", "arms", "personalised": bool}`; hero hook = chosen alternative; section given by `move_up` placed directly after `hero`; model cards ordered; interactive = chosen slot; `page["cta"]["secondary"]` = stage alternative. `arms` set any test-group slot (`slot_tool`, `lead_form_steps`, `sticky_bar`, `cta_swap`); for `slot_tool` the arm overrides the interest (§7a.4). `cta_swap: swapped` makes the brochure the primary and „Studienplatz sichern" the secondary (E-swap only).
  - `reachable_views(page: dict) -> list[tuple[str, str]]`: every (interest, stage) pair with the interest in `hero_hook` alternatives.
  - `ViewKey = tuple[str, str]`.

- [ ] **Step 1: Write failing tests**
  - place: `test_ai_referrer_starts_comparing` (`referrer="https://chatgpt.com/c/123"` → channel `ai_assistant`, stage `comparing`); `test_brand_email_is_deciding` (`ch=email` → `deciding`); `test_hostile_values_ignored` (`intent="<script>"` → `default`, reason text has no `<`) (Review Focus 2); `test_referrer_query_not_kept` (Review Focus 3: result contains no part of the URL besides the category).
  - resolve: `test_one_alternative_per_slot` (no `variants` key in output); `test_move_up_after_hero`; `test_all_sections_kept` (section keys equal default's as a set, `lead` included at `deciding`); `test_default_view_not_personalised` (`view.personalised is False`); `test_arm_beats_interest_slot` (`arms={"slot_tool": "boxes"}`, interest `cost` → kind `boxes`); `test_reachable_views_count` (2 interests met + default → 9); `test_lead_token_is_deciding`; `test_cta_swap_arm_swaps_roles`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement. `resolve` must be pure (no file or clock access).
- [ ] **Step 4:** run both test files → PASS.
- [ ] **Step 5:** Commit `Placement and resolve`.

## Part B — Checks per view (branch `claude/personalisation-checks`; needs Part A merged)

### Task B1: Guard and view runner

**Files:**
- Create: `pipeline/personalise/view_checks.py`
- Modify: `pipeline/build/gates.py:725` (`run_gates` returns `[not_run("variants_unresolved", "gate", "the page still holds all variations; checks run on resolved views")]` when `"variants" in page`), callers `pipeline/build/loop.py:1350`, `pipeline/build/command.py:401`, `pipeline/build/evals.py:47` (call `run_view_gates` instead), `pipeline/build/render.py` (renders the secondary CTA from `page["cta"]["secondary"]`)
- Test: `tests/test_personalise_view_checks.py`, planted `tests/planted_errors/personalise/two_hooks_visible.json`

**Interfaces:**
- Consumes: `resolve`, `reachable_views` (A4); `run_gates`, `render` (existing).
- Produces: `run_view_gates(page: dict, **run_gates_kwargs) -> list[CheckResult]`: renders and checks every reachable view; returns one merged `CheckResult` per check name — fail if any view fails, issues prefixed `view <interest> × <stage>: `, `input["views"] = n`. Text-level judge verdicts are shared (one judge call per build). A page without `variants` behaves exactly as today.

- [ ] **Step 1: Write failing tests**
  - `test_unresolved_page_is_not_run` (status `not_run`, never pass);
  - `test_two_hooks_visible_fails` (planted: HTML with two `data-hook` elements → a duplicate-hook check fails);
  - `test_issue_names_view` (a view with a broken secondary CTA → issue starts `view cost × comparing:`);
  - `test_default_only_page_runs` (Review Focus 1: page with only default → each result pass or fail, none `not_run`, `input["views"] == 3`);
  - `test_page_without_variants_unchanged` (same results as plain `run_gates`).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement; wire callers.
- [ ] **Step 4:** `pytest tests/test_personalise_view_checks.py tests/test_build_gates.py tests/test_build_loop.py tests/test_checks_not_run.py -v` → PASS.
- [ ] **Step 5:** Commit `Checks run per resolved view`.

### Task B2: New variation checks

**Files:**
- Create: `pipeline/personalise/checks.py`
- Modify: `pipeline/personalise/view_checks.py` (adds them), `config/check_explanations.yaml` (UI lines, group `Variations`), check catalogue tests' expected names
- Test: `tests/test_personalise_checks.py`, planted errors in `tests/planted_errors/personalise/`

**Interfaces:**
- Produces (all `-> CheckResult`, kind `gate`):
  - `check_same_facts_every_view(default_view: dict, views: dict[ViewKey, dict])`: every view has the default's section keys and cited fact ids.
  - `check_variant_spec_fits(page: dict, spec: dict, facts_by_id: dict)`: every rule names an existing section/model; every served interest still meets `needs` with today's facts.

- [ ] **Step 1: Write failing tests** (test-engineer: planted error + known-good each)
  - planted `rule_drops_recognition` → `same_facts_every_view` fails naming `recognition`;
  - planted `move_up_typo` (`costs`) → `variant_spec_fits` fails;
  - `test_fact_removed_after_build` (Review Focus 4): `admission_ohne_abitur` gone from facts → `variant_spec_fits` fails "no_abitur: fact admission_ohne_abitur missing";
  - known-good fixture page → both pass.
  - `one_primary_cta` per view: exactly one primary; its label must be „Studienplatz sichern" unless the view's `arms.cta_swap == "swapped"`. Planted: brochure primary without the arm → fail.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** run + `tests/test_check_catalogue.py` → PASS. **Step 5:** commit `Variation checks with planted errors`.

### Task B3: No layout shift on resolved views

**Files:** Modify `pipeline/lighthouse.py`, `config/lighthouse.yaml` (`views: [[default, exploring], [<first met interest>, comparing], [<last met interest>, deciding]]`); Test `tests/test_personalise_lighthouse.py`

**Interfaces:** Produces `lighthouse_views(page: dict, n: int = 3) -> list[ViewKey]` and per-view CLS in the lighthouse result (`input["views"]`); check `no_layout_shift` fails if any view CLS > 0.1.

- [ ] Step 1: tests: `test_picks_three_spread_views`; `test_cls_over_threshold_fails` (stub result CLS 0.2). Step 2: FAIL. Step 3: implement (score stays score-kind except `no_layout_shift` = gate). Step 4: PASS. Step 5: commit.

## Part C — Serve, consent, forms, tracking (branch `claude/personalisation-serve`; needs Part A merged)

### Task C1: Server resolves the view per request

**Files:** Modify `pipeline/serve/server.py` (`do_GET` for `/p/<slug>/`: read `intent`, `stage`, `ch` query params + `Referer` header → `place` → live-map check → `resolve` → `render`), `templates/programme.html.j2` (`<link rel="canonical">` to `/p/<slug>/`); Create `pipeline/personalise/live.py`; Test `tests/test_serve_personalise.py`

**Interfaces:**
- Produces: `live_segments(root: Path, slug: str) -> set[str]` reading `data/pages/<slug>/live_variants.json` (`{"interests": [..]}`; missing file = empty set). An interest not in it is served the default view (decision 10) unless an experiment assigns its arm (Part D).
- [ ] Step 1 tests: `test_no_params_serves_default`; `test_live_interest_served_personalised`; `test_not_live_interest_serves_default`; `test_hostile_param_200_default_not_echoed` (Review Focus 2); `test_canonical_link_present`; `test_no_set_cookie_header`. Step 2 FAIL. Step 3 implement (pre-render nothing; render per request is fine locally). Step 4 PASS with `tests/test_serve*.py`. Step 5 commit.

### Task C1b: Ad keyword → interest (spec decision 12)

**Files:** Modify `config/personalisation.yaml` (new `ad_keyword_interest`: keyword-map topic → interest; a row may narrow a topic by the keyword template's `needs` field, e.g. admission + `admission_ohne_abitur` → `no_abitur`, admission + `admission_first_degree` → `first_degree`; cost → `cost`; builder fills the rest from existing topics only), `pipeline/personalise/spec.py` (validate: topics exist in `config/keyword_templates.yaml`, interests exist), `pipeline/personalise/place.py` (new signal `keyword` + the programme's keyword map → interest; precedence profile > `intent` > keyword > default), `pipeline/serve/server.py` (read `utm_term` and `keyword`; canonical also on `utm_*`/`keyword` URLs); Test `tests/test_personalise_ad_keyword.py`

**Interfaces:**
- Produces: `keyword_interest(keyword: str, keyword_map: list[dict], table: dict) -> str | None` (case- and whitespace-insensitive exact match on `keyword`; unknown keyword or unmapped topic → None).
- [ ] Step 1 tests: `test_ohne_abitur_keyword_gives_no_abitur`; `test_cost_keyword_gives_cost`; `test_unknown_keyword_default` (Review Focus 2: raw value never echoed or stored); `test_intent_beats_keyword`; `test_keyword_interest_not_offered_falls_through`; `test_spec_rejects_unknown_topic` (planted); `test_canonical_on_utm_url`. Step 2 FAIL. Step 3 implement. Step 4 PASS. Step 5 commit `Ad keyword picks the interest`.

### Task C2: Page script: consent bar, in-visit changes

**Files:** Create `templates/personalise.js` (inlined by the template); Modify `templates/programme.html.j2`, `templates/page.css`; Test `tests/test_personalise_js.py` (headless: reuse `pipeline/browser.py`)

**Interfaces:** Page markup contract: sections carry `data-section="<key>"`; model cards `data-model="<name>"`; consent bar `#consent` with `button[data-consent="ja"]` and `button[data-consent="nein"]`; storage key `iu_profile` (only after „Ja"; JSON `{visitor_id, interest, stage, finder, model, visits, saved_at}`, dropped when older than 30 days).
- [ ] Step 1 tests: `test_no_storage_before_ja` and `test_nein_writes_nothing` (Review Focus 5: storage empty after load, after „Nein", after a section is opened); `test_buttons_equal` (same computed width, height, background); `test_section_open_reorders_without_reload` (hook text unchanged, stage moves up, secondary button changes); `test_stage_only_moves_up`; `test_cost_table_opened_moves_to_comparing`; `test_model_link_opened_moves_to_comparing`; `test_finder_done_moves_to_deciding`; `test_footer_link_reopens_consent` (choosing „Nein" there deletes `iu_profile`); `test_ja_saves_profile_and_return_visit_uses_it`. Step 2 FAIL. Step 3 implement. Step 4 PASS. Step 5 commit.

### Task C3: Local tracker and `/event`

**Files:** Restore and adapt from tag: `pipeline/tracking/__init__.py`, `pipeline/tracking/events.py`, `config/tracking.yaml`; Modify `pipeline/serve/server.py` (`POST /event`, same Origin rule as `/lead`, 204); Test `tests/test_tracking_events.py`

**Interfaces:** `clean_event(raw: dict, cfg: dict, *, known_slugs, ts: str, simulated: bool, run_id: str | None = None) -> dict` (tag signature kept). Event types and fields exactly §6.7; `visitor_id` accepted only when `consent == "ja"` was sent in the same page view; `channel` only one of the five categories. `append_events`, `read_events(path, simulated: bool | None)` as in the tag. Prune lines older than 90 days on append. Footer link „Keine Messung" sets an in-page flag that stops events for that page view (no storage).
- [ ] Step 1 tests: one known-good per event type; planted `event_with_email_field` rejected; `test_full_referrer_rejected` (Review Focus 3); `test_visitor_id_without_consent_rejected`; `test_prune_90_days`; `test_opt_out_link_stops_events` (headless). Steps 2–5 as usual; commit `Local tracker`.

### Task C3b: Consented profile on the local server

**Files:** Create `pipeline/tracking/profiles.py`; Modify `pipeline/serve/server.py` (`POST /profile`, `DELETE /profile`, same Origin rule); Test `tests/test_profiles.py`
**Interfaces:** `save_profile(visitor_id: str, profile: dict, root: Path) -> None` (allowlisted keys `interest, stage, finder, model, visits` only; file `data/tracking/profiles.jsonl`); `load_profile(visitor_id, root) -> dict | None` (None when older than 30 days); `delete_profile(visitor_id, root)`; `prune(root, now)`. Page script (C2) sends the profile only after „Ja" and calls DELETE on „Nein" via the footer link. `visitor_id` is the unit for `assign_arm` at level 1 (D4).
- [ ] Tests: `test_extra_keys_dropped`; `test_profile_expires_30_days`; `test_delete_on_nein`; `test_no_profile_without_consent_flag`. Steps 2–5; commit.

### Task C4: Studienplatz mock form

**Files:** Modify `app/leads_view.py` (column `kind`: brochure | studienplatz), `config/fact_fields.yaml` (new field `application_form_fields`, authority iu, the list of fields on iu.de's "Studienplatz sichern" form; extraction is the Facts session's job and is listed as a dependency, not built here), `pipeline/serve/leads.py` (`kind: "brochure" | "studienplatz"`; studienplatz keeps only fields named in the fact), `pipeline/build/blocks.py` (`build_application_form(facts) -> dict | None`), template; Test `tests/test_studienplatz_form.py`

**Interfaces:** `save_lead(programme, entry, root)` unchanged signature; entry `kind` added. No fact → no form; the primary CTA keeps `href="#"` and the page report lists the gap `application_form_fields`.
- [ ] Step 1 tests: `test_form_fields_from_fact_only`; `test_no_fact_no_form_gap_listed`; `test_extra_field_dropped`; `test_mock_flag_true`; `test_prefill_from_finder_and_profile`. Steps 2–5; commit.

### Task C5: `privacy_local` check

**Files:** Create `pipeline/personalise/privacy.py`; Test `tests/test_privacy_local.py` with planted errors.
**Interfaces:** `check_privacy_local(html: str, tracking_cfg: dict, browser_log: dict | None) -> CheckResult` (gate): fails on any absolute URL to a non-127.0.0.1 host in scripts/forms/fetch, a storage write before consent in `browser_log`, an event field off the allowlist in the page script, a referrer stored beyond category. `browser_log` from C2's headless run; missing → `not_run`.
- [ ] Steps 1–5 (planted: external fetch URL; storage write on load; `email` in event payload). Commit.

## Part D — Experiments (branch `claude/personalisation-experiments`; needs Parts A and C merged; D4 also needs C3b)

### Task D1: Experiment spec, plan freeze, analysis

**Files:** Restore and adapt from tag: `pipeline/experiments/{__init__,__main__,plan,analyse,run,report}.py`, `config/experiments.yaml`; Test `tests/test_experiments.py`

**Interfaces:**
- Spec keys (§6.8): `id, programme, segment: {interest|stage|channel: value}, slot | rule, arms: {name: share}, primary: studienplatz_rate, secondary: [brochure_rate], guardrails: [bounce, read_to_end, form_dropoff], baseline, mde, seed`.
- Kept from tag: `sample_size(baseline, mde, alpha, power) -> int`, `validate_spec`, `plan_hash`, `freeze`, `z_test`, `decide(stats, plan) -> dict` (`winner | hold | not_enough_visitors`). Rule values alpha 0.05, power 0.8, guardrail tolerance 0.02.
- New: `assign_arm(spec: dict, unit_id: str) -> str` (deterministic hash of id + seed; unit = `view_id`, or `visitor_id` at level 1 — §7a.1); `active_test(slug: str, view_key: ViewKey, slot: str) -> dict | None` (at most one per segment and slot; a second is refused by `validate_spec`).
- [ ] Step 1 tests: `test_one_test_per_segment_slot`; `test_assign_arm_stable`; `test_not_enough_visitors_never_winner`; `test_changed_config_after_freeze_refused`; `test_first_test_is_default_vs_personalised` (generated from spec for each met interest). Steps 2–5; commit.

### Task D2: Simulated visitors with segments

**Files:** Restore and adapt `pipeline/tracking/simulate.py`, `config/simulation.yaml` (interest/stage/channel mix, per-arm behaviour probabilities as planning assumptions); Test `tests/test_simulate.py`
**Interfaces:** `simulate(sim_cfg, tracking_cfg, *, slug, page, spec, n, seed, run_id) -> list[dict]` producing events through `clean_event` with `simulated=True`; uses `place`, `assign_arm`, `resolve`.
- [ ] Step 1 tests: `test_all_events_simulated`; `test_events_pass_clean_event`; `test_segment_mix_matches_config` (±3 points at n=5000, seed fixed). Steps 2–5; commit.

### Task D3: Winner approval and live map

**Files:** Modify `pipeline/experiments/run.py` (decision `winner` → status `waiting_for_user`, never live by itself while simulated), Create `pipeline/experiments/approve.py`; Test `tests/test_experiments_approve.py`
**Interfaces:** `approve(exp_id: str, *, who: str, root: Path) -> dict` writes the winning interest to `data/pages/<slug>/live_variants.json` (or the winning slot alternative as that segment's default) and logs `promote` to `data/decisions/<slug>.jsonl`; `reject(exp_id, *, who, reason, root)` logs `keep`. A rejected/losing alternative is recorded so `validate_spec` refuses the same test id again. `suggest_next(exp_id, *, root) -> list[dict]`: an approved winner becomes a *suggested* (not started) test spec for each other programme whose page has the same slot/interest (§6.8).
- [ ] Step 1 tests: `test_simulated_winner_waits_for_user`; `test_approve_updates_live_map`; `test_reject_keeps_default`; `test_report_first_line_simulated`; `test_winner_suggested_not_started_elsewhere`. Steps 2–5; commit.

### Task D4: Serve test arms on the local server

**Files:** Modify `pipeline/serve/server.py` (C1 path: after `place`, `active_test(slug, (interest, stage), slot)` for each test slot → `assign_arm(spec, unit_id)` with unit = `visitor_id` if a consented profile exists, else a fresh `view_id` → `resolve(..., arms)`; for a default-vs-personalised test the arm decides whether the interest is served personalised), `templates/personalise.js` (sends `view.arms` in every event); Test `tests/test_serve_experiments.py`
**Interfaces:** Consumes `active_test`, `assign_arm` (D1), `load_profile` (C3b), `resolve` (A4). Produces events whose `view.arms` names the arm for every running test.
- [ ] Tests: `test_running_test_assigns_arm`; `test_consented_visitor_keeps_arm` (same `visitor_id` → same arm on 20 requests); `test_anonymous_unit_is_view_id`; `test_default_vs_personalised_arm`; `test_no_test_no_arm`; `test_events_carry_arms`. Steps 2–5; commit.

## Part E — Workbench and How it works (branch `claude/personalisation-workbench`; needs A–D merged)

Before each task: show the user a text or HTML mockup of the new screen part; build only after their OK.

### Task E1: Journey map with variant toggle (user OK 2026-12-06, mockup `journey-map-mockup.html` in the shared notes)
**Files:** Create `app/variants_view.py`; Modify `app/main.py` (page workspace: new section under the existing tabs); Test `tests/test_app_variants_view.py`
**Interfaces:** `journey_map(page: dict, spec: dict, results: list[CheckResult]) -> dict` (columns = stages with their secondary button; rows = interests with their entry conditions: `?intent`, ad keyword topics from `ad_keyword_interest`, referrer categories; cells = views with check status; skipped interests with reason); `view_conditions(spec: dict, interest: str, stage: str) -> dict` (`when_interest`, `when_stage`, `changes`: hook, order, tool, primary/secondary; `never_changes`); `arm_links(page) -> list[dict]`.
- [ ] Tests: cells are `<a href` links (not radios); every reachable view is a cell; skipped interest shows its reason; conditions text built from config (change the config → the text changes; drift test); preview renders exactly `resolve(page, interest, stage, arms)`; smoke test via the `tests/test_app_smoke.py` pattern. Commit.

### Task E2: Trigger tester
**Files:** Modify `app/variants_view.py`; Test same file.
**Interfaces:** `try_link(url: str, referrer: str | None, page: dict, spec: dict) -> dict` = `place` result + resolved view label + `reasons`; the matching journey-map cell is highlighted.
- [ ] Tests: AI referrer → comparing; ad keyword → its interest; hostile params → default with reason. Commit.

### Task E3: Experiments page
**Files:** Create `app/experiments_view.py`; Modify `app/main.py` `SCREENS` (new entry `"experiments"`); Test `tests/test_app_experiments_view.py`
**Interfaces:** lists tests (`python -m pipeline.experiments list` data), runs simulation + analysis, shows SIMULATED results, Approve/Reject call `approve`/`reject` (D3).
- [ ] Tests: SIMULATED label on every result; approve button only on `waiting_for_user`; smoke. Commit.

### Task E4: How it works: personalisation section
**Files:** Modify `app/main.py how_it_works_screen` (new subheader "4 · Personalisation"), `app/loop_view.py` (DOT pictures generated from `config/personalisation.yaml`); Test `tests/test_app_how_personalisation.py`
Content (user 2026-12-06): what the framework does, how (signals → interest + stage → checked view → served after approval), and how it fits the user journey (Exploring → Comparing → Deciding strip: what moves the visitor, what changes on the page), plus never-changes / consent / what Google sees.
**Interfaces:** `personalisation_dot(spec: dict) -> str` (signals → placement → view), `data_levels_dot() -> str`, `personalisation_text(spec: dict) -> list[str]` (the five parts of §6.10).
- [ ] Tests: every interest and stage in the spec appears in the DOT; changing the spec changes the picture (no hard-coded list); "never changes" text present. Commit.

## After each part
1. `pytest` (full suite) green; show the result.
2. code-reviewer on the diff; spec-guardian before calling the part done.
3. Log `transcripts/YYYY-MM-DD_personalisation-<part>.md`; 2–3 lines in `LEARNINGS.md`.
4. Report the branch to Control for merge.

## Not in this plan (spec §10, later)
Follow-up emails (mock store, one-reminder rule, `one_reminder_max` check); real consent platform, CRM, real traffic.

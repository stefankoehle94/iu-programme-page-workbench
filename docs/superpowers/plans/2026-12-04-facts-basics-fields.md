# Facts: overview-page basics fields (F1, F2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extract `career_roles`, `locations` (+ `virtual_campus`), `trial_month`, `contact_channels`, `brochure_contents`, `rating`, `award` from IU's own pages for any programme, in the contract's value shapes; ratings/awards pass only through the named exception `proof_badge_from_iu`.

**Architecture:** One new rule extractor `pipeline/basics.py` reads the page STRUCTURE of a programme's saved iu.de snapshots (headings, lists, links, image alt texts), driven by `config/basics_rules.yaml` (words, never a programme name). Its proposals go through the normal gates: `validate_fact` gets a branch for fields with `value_shape` (shape check, quote word for word on the page or in an image alt, every value word inside the quote, authority or the exception). `auto_decide` accepts them with a logged reason; conflict and merge steps skip them (option-list fields). The LLM extractor is never asked for these fields.

**Tech Stack:** Python 3.13, BeautifulSoup, pytest, YAML config.

**Spec:** `docs/superpowers/specs/2026-12-04-overview-page-basics-design.md` §6, §10a.2; shared contracts in `docs/superpowers/plans/2026-12-04-overview-page-basics.md`.

## Global Constraints
- No invented fact: every string in a value must appear in its quote, and the quote must appear word for word on the cited page (visible text, or an `<img alt>` for an award).
- No programme name in code or config (existing guard `test_programme_agnostic`).
- `proof_badge_from_iu`: fields `rating`, `award` only; host `www.iu.de` only; reason logged: "proof badge as shown on iu.de (the user 2026-12-04)".
- Forums (question-only hosts) never prove anything (existing guard).
- Contract shapes, exactly: `career_roles` `{"role": str, "description": str}`; `locations` list[str] plus fact key `virtual_campus: bool`; `contact_channels` list of `{"kind": "callback"|"phone"|"whatsapp"|"email"|"advice", "label": str}`; `brochure_contents` list[str]; `rating` `{"score": str, "scale": str, "label": str}`; `award` `{"name": str, "year": str|None}`; `trial_month` stays a string.
- Fixtures only; never run extraction on `data/`.

## Decisions taken here (logged, engineering calls)
- A star value inside a student testimonial card (a card with a person's quote, e.g. "Hannaj 5,0/5") is NOT a rating: one review is not the programme's score. Only an overall score with a label (e.g. "4,6 von 5 Sternen bei FernstudiumCheck") counts. Today's Soziale Arbeit pages show none → `rating` stays a gap with that reason.
- Seals of state recognition / accreditation (ZFU, AR-Siegel, Wissenschaftsrat) are not awards; an award needs an award word in its alt text (config list).
- `career_roles` come from the iu.de career block (role cards under a career heading), framed as IU's description; BERUFENET roles are not added in this task.
- An award's quote may be the image alt text (iu.de shows awards as badge images; the alt is the only text). Ratings and every other field need visible page text.
- `virtual_campus` is true only when its quote names the virtual campus; a contact channel's label must show its kind; value words must be whole words of the quote (code review 2026-12-04).
- Structured facts carry `statement` = a plain text form (e.g. "Aachen, Augsburg, …") so existing views that print strings keep working.

## Review Focus
1. Testimonial stars mistaken for a rating → `test_testimonial_stars_are_not_a_rating`.
2. Accreditation seal mistaken for an award → `test_seal_is_not_an_award`.
3. A role card whose description is missing → card dropped, never an empty description → `test_role_without_text_is_dropped`.
4. A city list on a page of another programme leaking in → only snapshots with `programme == slug` or IU-wide are read → `test_other_programme_page_is_ignored`.
5. LLM extractor asked for a structured field (would return a string) → `test_llm_never_asked_for_structured_fields`.

---

### Task 1: Fields, shapes and the gate (F1 core)

**Files:**
- Modify: `config/fact_fields.yaml` (6 new fields with `value_shape`, add them to `option_list_fields`)
- Modify: `pipeline/facts.py` (`structured_problems`, `validate_fact` branch, `fields_for_source` skips `value_shape`, `_regate` branch)
- Test: `tests/test_basics_fields.py`

**Interfaces:**
- Produces: `shape_problems(shape: str, value) -> list[str]`; `value_text(value) -> str`; `structured_problems(field, value, quote, url, meta, html, sources_cfg, exception: str|None) -> list[str]`.

- [ ] Tests (planted + known good): `test_shape_planted_wrong_types_fail` (dict for list, missing key, bad contact kind), `test_value_word_not_in_quote_is_rejected`, `test_quote_not_on_page_is_rejected`, `test_award_quote_may_be_an_img_alt`, `test_llm_never_asked_for_structured_fields`.
- [ ] Run: FAIL. Implement. Run: PASS.

### Task 2: Extractor `pipeline/basics.py` (F1)

**Files:**
- Create: `config/basics_rules.yaml`, `pipeline/basics.py`
- Create fixtures: `tests/fixtures/basics/*.html.gz` (Soziale Arbeit hub + Fernstudium + Duales Studium pages copied from saved snapshots; Psychologie hub fetched once from iu.de into the fixture folder)
- Modify: `pipeline/run.py` (add `basics_raws` to the raws)
- Test: `tests/test_basics_fields.py`

**Interfaces:**
- Produces: `basics_raws(programme: str, sources_dir: Path, cfg: dict|None = None) -> list[dict]` (raws: field, value, quote, source_id, model, proposed_by "rule:basics", exception for badges).

- [ ] Tests: `test_locations_from_faq_city_list` (24 cities, `virtual_campus` True, model Duales Studium), `test_contact_channels_from_footer` (callback, email, phone, whatsapp, advice), `test_brochure_contents_from_box` (3 items), `test_career_roles_have_role_and_description` (3 roles), `test_trial_month_from_model_page`, `test_award_from_img_alt`, `test_testimonial_stars_are_not_a_rating`, `test_seal_is_not_an_award`, `test_rating_from_overall_score` (synthetic page), `test_role_without_text_is_dropped`, `test_other_programme_page_is_ignored`, `test_second_programme_same_rules` (Psychologie fixture: roles, brochure, contact found by the same code).
- [ ] Each extracted raw passes `build_fact_file` (end to end).
- [ ] Run: FAIL. Implement. Run: PASS. Commit.

### Task 3: `proof_badge_from_iu` exception (F2)

**Files:**
- Modify: `config/source_rules.yaml` (`exceptions.proof_badge_from_iu: {fields: [rating, award], hosts: [www.iu.de], reason: ...}`), `pipeline/facts.py`, `pipeline/fact_decide.py`
- Test: `tests/test_proof_badge.py`

- [ ] Tests: `test_rating_from_iu_page_auto_accepted` (decision reason = the exception reason, fact has `exception`), `test_proof_badge_requires_iu_source` (same badge on an allowed non-iu host → rejected), `test_proof_badge_only_rating_and_award` (`price` with the exception → rejected), `test_badge_without_exception_is_rejected` (switch-off proof: config without the exception rejects the iu.de badge).
- [ ] Run: FAIL. Implement. Run: PASS. Full suite. Commit; report one commit.

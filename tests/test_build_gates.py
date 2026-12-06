"""Phase 4 coded gates (pipeline/build/gates.py). Offline, no models.

Planted errors live in tests/planted_errors/build/*.py. Each file defines GATE (the gate that
must fail), PAGE, and optionally JUDGE, GLOSSARY, RENDER_PAGE, tamper(html), ONLY (default True:
no other gate may fail). A planted error counts only because its gate fails while the
known-good page passes everything.
"""
import copy
import runpy
from pathlib import Path

import pytest

from pipeline.build.gates import (check_claims_cited, check_facts_allowed, check_no_unsupported,
                                  check_numbers, run_gates)
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build"
PLANT_FILES = sorted(p for p in PLANT_DIR.glob("*.py") if not p.name.startswith("fixtures"))
GATE_NAMES = {"claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported",
              "tone_voice", "one_primary_cta"}


@pytest.fixture
def env(tmp_path):
    return {"facts": fx.facts_by_id(), "source_urls": fx.make_sources(tmp_path)}


def allowed(page, env):
    return check_facts_allowed(page, env["facts"], fx.ALLOWED, env["source_urls"], fx.SOURCES_CFG)


def gates(page, env, html=None, judge="ok", glossary=None):
    if html is None:
        html = render(page, env["facts"], env["source_urls"], build_cfg=fx.legacy_build_cfg())
    judge = fx.judge_ok(page) if judge == "ok" else judge
    return {g.name: g for g in run_gates(page, html, env["facts"], fx.ALLOWED, env["source_urls"],
                                         fx.SOURCES_CFG, **fx.gate_cfg(), judge=judge,
                                         glossary=glossary or fx.CLEAN_GLOSSARY,
                                         keyword_map=fx.keyword_map_primary())}


# ---------- known good ----------

def test_known_good_page_passes_every_gate(env):
    results = gates(fx.good_page(), env)
    assert set(results) >= GATE_NAMES
    failed = {n: g.issues for n, g in results.items() if fx.counts(g)}
    assert failed == {}


def test_every_gate_is_kind_gate(env):
    assert all(g.kind == "gate" for g in gates(fx.good_page(), env).values())


def test_known_good_passes_with_the_real_glossary_and_rules(env):
    page = fx.good_page()
    html = render(page, env["facts"], env["source_urls"], build_cfg=fx.legacy_build_cfg())
    results = run_gates(page, html, env["facts"], fx.ALLOWED, env["source_urls"], fx.SOURCES_CFG, **fx.gate_cfg(),
                        judge=fx.judge_ok(page), keyword_map=fx.keyword_map_primary())
    assert [g.name for g in results if fx.counts(g)] == []


def test_individual_gates_have_their_names(env):
    page = fx.good_page()
    assert check_claims_cited(page).name == "claims_cited"
    assert allowed(page, env).name == "facts_allowed"
    assert check_numbers(page, env["facts"]).name == "numbers_in_facts"
    assert check_no_unsupported(fx.judge_ok(page)).name == "no_unsupported"
    for r in (check_claims_cited(page), allowed(page, env), check_numbers(page, env["facts"])):
        assert r.kind == "gate" and r.passed


# ---------- planted errors ----------

def test_planted_error_files_exist_with_header_and_cover_the_handover_list():
    names = {p.stem for p in PLANT_FILES}
    for needed in ["number_invented", "fact_sentence_no_ids", "judge_framing_has_claim",
                   "fact_status_conflict", "fact_status_needs_review", "fact_unknown_id",
                   "fact_blocked_host", "table_row_disallowed_fact", "judge_unsupported",
                   "du_sie_mid_sentence", "pressure_phrase", "cta_missing", "cta_duplicated"]:
        assert needed in names, f"missing planted error {needed}.py"
    for p in PLANT_FILES:
        first = p.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("# PLANTS:"), p.name
        assert "Must fail" in p.read_text(encoding="utf-8").split("\n\n")[0], p.name


@pytest.mark.parametrize("plant", PLANT_FILES, ids=lambda p: p.stem)
def test_planted_error_fails_its_gate(plant, env):
    ns = runpy.run_path(str(plant))
    page = ns["PAGE"]
    html = render(ns.get("RENDER_PAGE", page), env["facts"], env["source_urls"], build_cfg=fx.legacy_build_cfg())
    if "tamper" in ns:
        html = ns["tamper"](html)
    results = gates(page, env, html=html, judge=ns.get("JUDGE", fx.judge_ok(page)),
                    glossary=ns.get("GLOSSARY"))
    assert not results[ns["GATE"]].passed, f"{plant.name}: {ns['GATE']} did not fail"
    if ns.get("ONLY", True):
        others = ({n for n, g in results.items() if fx.counts(g)} - {ns["GATE"]}
                  - set(ns.get("ALSO", ())))
        assert others == set(), f"{plant.name}: unexpected extra failures {others}"


@pytest.mark.parametrize("plant", PLANT_FILES, ids=lambda p: p.stem)
def test_planted_error_is_not_in_the_known_good_page(plant, env):
    # Guard: the plant must differ from the good page, or the test above proves nothing.
    ns = runpy.run_path(str(plant))
    # html-tamper and judge-only plants keep the good page
    assert ns["PAGE"] != fx.good_page() or "tamper" in ns or "JUDGE" in ns


# ---------- claims_cited ----------

def test_claims_cited_fails_naming_the_sentence(env):
    page = fx.edit_sentence(fx.good_page(), "s4", fact_ids=[])
    r = check_claims_cited(page)
    assert not r.passed and any("s4" in i for i in r.issues)


def test_claims_cited_framing_sentence_without_ids_is_fine():
    assert check_claims_cited(fx.good_page()).passed


def test_claims_cited_judge_flag_fails_and_other_verdicts_pass():
    page = fx.good_page()
    flagged = check_claims_cited(page, fx.judge_ok(page, {"s2": "framing_has_claim"}))
    assert not flagged.passed and any("s2" in i for i in flagged.issues)
    assert check_claims_cited(page, fx.judge_ok(page, {"s3": "unsupported", "s4": "partly"})).passed


# ---------- facts_allowed ----------

@pytest.mark.parametrize("fid", ["f_conflict", "f_nc", "f_rejected", "f_blocked", "f_does_not_exist"])
def test_facts_allowed_names_the_bad_fact(fid, env):
    page = fx.edit_sentence(fx.good_page(), "s8", text="Das Studium ist beliebt.", type="fact", fact_ids=[fid])
    r = allowed(page, env)
    assert not r.passed and any(fid in i for i in r.issues)


def test_facts_allowed_one_bad_id_among_good_ones_fails(env):
    page = fx.edit_sentence(fx.good_page(), "s3", fact_ids=["f_price_fern", "f_conflict"])
    assert not allowed(page, env).passed


def test_facts_allowed_accepts_both_allowed_statuses(env):
    page = fx.edit_sentence(fx.good_page(), "s3", fact_ids=["f_price_fern", "f_price_dual"])  # auto_accepted + approved
    assert allowed(page, env).passed


def test_facts_allowed_checks_table_rows(env):
    page = copy.deepcopy(fx.good_page())
    next(x for x in page["sections"] if x["key"] == "cost")["table"][0]["fact_id"] = "f_rejected"
    r = allowed(page, env)
    assert not r.passed and any("f_rejected" in i for i in r.issues)


def test_facts_allowed_blocks_by_url_not_by_stored_tier(env):
    # f_blocked says tier 1 and its meta.json says tier 1, but the host blog.example is blocked.
    assert fx.facts_by_id()["f_blocked"]["tier"] == 1
    page = fx.edit_sentence(fx.good_page(), "s8", text="Der Studiengang ist akkreditiert.", type="fact",
                            fact_ids=["f_blocked"])
    assert not allowed(page, env).passed


def test_facts_allowed_unlisted_host_is_blocked(env):
    urls = dict(env["source_urls"], **{fx.GOOD_SRC: "https://unknown.example/bachelor/"})
    r = check_facts_allowed(fx.good_page(), env["facts"], fx.ALLOWED, urls, fx.SOURCES_CFG)
    assert not r.passed


def test_facts_allowed_source_without_url_fails(env):
    urls = {k: v for k, v in env["source_urls"].items() if k != fx.GOOD_SRC}
    assert not check_facts_allowed(fx.good_page(), env["facts"], fx.ALLOWED, urls, fx.SOURCES_CFG).passed


def test_facts_allowed_follows_the_allowed_set(env):
    page = fx.edit_sentence(fx.good_page(), "s8", text="Das Studium hat keinen NC.", type="fact", fact_ids=["f_nc"])
    r = check_facts_allowed(page, env["facts"], fx.ALLOWED | {"needs_review"}, env["source_urls"], fx.SOURCES_CFG)
    assert r.passed


# ---------- numbers_in_facts ----------

def test_numbers_invented_names_the_number_and_sentence(env):
    page = fx.edit_sentence(fx.good_page(), "s3", text="Regulär kostet das Studium 299 € im Monat.")
    r = check_numbers(page, env["facts"])
    assert not r.passed and any("299" in i for i in r.issues)


def test_numbers_match_when_all_are_in_the_cited_value(env):
    assert check_numbers(fx.good_page(), env["facts"]).passed   # 359 and 36, 48, 72


def test_numbers_may_come_from_any_cited_fact(env):
    page = fx.edit_sentence(fx.good_page(), "s3", text="Das Studium kostet 359 € oder 699 € im Monat.",
                            fact_ids=["f_price_fern", "f_price_dual"])
    assert check_numbers(page, env["facts"]).passed


def test_number_from_an_uncited_fact_does_not_count(env):
    page = fx.edit_sentence(fx.good_page(), "s3", text="Das Studium kostet 699 € im Monat.")   # cites the 359 fact
    assert not check_numbers(page, env["facts"]).passed


def test_one_wrong_number_among_right_ones_fails(env):
    page = fx.edit_sentence(fx.good_page(), "s5", text="Das Studium dauert 36, 48 oder 60 Monate.")
    assert not check_numbers(page, env["facts"]).passed


def test_sentence_without_numbers_passes_even_if_the_fact_has_numbers(env):
    page = fx.edit_sentence(fx.good_page(), "s3", text="Das Fernstudium hat einen festen Monatspreis.")
    assert check_numbers(page, env["facts"]).passed


def test_number_in_a_sentence_that_cites_nothing_fails(env):
    page = fx.edit_sentence(fx.good_page(), "s8", text="Dein Studium startet 2027.")
    assert not check_numbers(page, env["facts"]).passed


# ---------- no_unsupported ----------

def test_no_unsupported_fails_on_one_unsupported_and_names_it():
    page = fx.good_page()
    r = check_no_unsupported(fx.judge_ok(page, {"s5": "unsupported"}))
    assert not r.passed and any("s5" in i for i in r.issues)


def test_no_unsupported_passes_with_partly_and_framing_verdicts():
    page = fx.good_page()
    judge = fx.judge_ok(page, {"s3": "partly", "s8": "framing_has_claim"})
    assert check_no_unsupported(judge).passed


# ---------- run_gates ----------

def test_run_gates_reports_each_planted_failure_once_and_keeps_others_green(env):
    page = fx.edit_sentence(fx.good_page(), "s3", text="Regulär kostet das Studium 299 € im Monat.")
    results = gates(page, env)
    assert [n for n, g in results.items() if fx.counts(g)] == ["numbers_in_facts"]


def test_run_gates_catches_two_errors_at_once(env):
    page = fx.edit_sentence(fx.good_page(), "s3", text="Regulär kostet das Studium 299 € im Monat.")
    page = fx.edit_sentence(page, "s4", text="Du kannst starten, wenn Sie Abitur haben.")
    failed = {n for n, g in gates(page, env).items() if fx.counts(g)}
    assert failed == {"numbers_in_facts", "tone_voice"}


def test_run_gates_does_not_change_its_inputs(env):
    page = fx.good_page()
    before = copy.deepcopy(page)
    gates(page, env)
    assert page == before


def test_calculator_price_that_cannot_be_read_is_an_issue_not_a_known_number():
    page = fx.good_page()
    facts = fx.facts_by_id()
    facts = {**facts, "f_odd": {"id": "f_odd", "field": "price", "value": "x", "quote": "Preis 1,2,3 Euro"}}
    page["interactive"] = {"kind": "calculator", "rows": [
        {"label": "Fernstudium", "price": "bald", "months": 48, "fact_ids": ["f_odd"]}]}
    assert not check_numbers(page, facts).passed

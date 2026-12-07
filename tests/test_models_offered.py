"""A page names only study models its programme offers (fact check 2026-12-07: Psychologie said
"Im Dualen Studium …" although IU offers it only as Fernstudium; Wirtschaftspsychologie described
the campus dual model although it has only Duales myStudium). Offline, no models.

Contracts:
  facts.offered_models(facts): models from the programme's OWN study_models facts only; an
      IU-wide fact never adds a model.
  facts.model_fact_problem(fact, offered) -> str | None: an IU-wide fact about a model the
      programme doesn't offer is not for this programme (family not offered → always; same family
      → only fields in config fact_fields.yaml family_wide_fields may stay).
  inputs.usable_facts(doc, allowed): leaves those facts out (the writer never sees them).
  gates.check_models_offered(page, facts_by_id) -> CheckResult "models_offered", kind "gate".
Planted errors: tests/planted_errors/models_offered/*.py (CHECK, result(tmp_path)).
"""
import runpy
from pathlib import Path

import pytest

from pipeline.build.gates import check_models_offered, status
from pipeline.build.inputs import usable_facts
from pipeline.facts import model_fact_problem, offered_models
from tests.planted_errors.build import fixtures_models as fx

PLANTS = sorted((Path(__file__).resolve().parent / "planted_errors" / "models_offered").glob("*.py"))
OK = {"approved", "auto_accepted"}


@pytest.mark.parametrize("plant", PLANTS, ids=lambda p: p.stem)
def test_planted_error_fails(plant, tmp_path):
    mod = runpy.run_path(str(plant))
    res = mod["result"](tmp_path)
    assert res.name == mod["CHECK"] == "models_offered"
    assert status(res) == "fail", res.issues
    assert res.issues and all(i.strip() for i in res.issues)


def test_plants_exist():
    assert len(PLANTS) >= 3


def test_offered_models_ignore_iu_wide_facts():
    assert offered_models(fx.FERN_ONLY) == ["Fernstudium", "Fernstudium Vollzeit"]  # own sub-model
    assert set(offered_models(fx.MYSTUDIUM_ONLY)) == {"Duales myStudium", "Fernstudium"}


def test_offered_models_fall_back_to_own_facts_without_study_models():
    facts = [f for f in fx.FERN_ONLY if f["field"] != "study_models"]
    assert offered_models(facts) == ["Fernstudium Vollzeit"]


def test_iu_wide_fact_for_unoffered_family_is_not_for_this_programme():
    offered = offered_models(fx.FERN_ONLY)
    facts = fx.by_id(fx.FERN_ONLY)
    assert model_fact_problem(facts["f_iu_dual_start"], offered)
    assert model_fact_problem(facts["f_iu_dual_fund"], offered)       # even a family-wide field
    assert model_fact_problem(facts["f_iu_fern_adm"], offered) is None
    assert model_fact_problem(facts["f_dur"], offered) is None


def test_same_family_keeps_family_wide_fields_only():
    offered = offered_models(fx.MYSTUDIUM_ONLY)
    facts = fx.by_id(fx.MYSTUDIUM_ONLY)
    assert model_fact_problem(facts["f_iu_campus"], offered)           # campus model only
    assert model_fact_problem(facts["f_iu_dual_adm"], offered) is None  # admission: all dual
    assert model_fact_problem(facts["f_own_price"], offered) is None    # programme's own page


def test_usable_facts_leave_out_facts_for_unoffered_models():
    ids = {f["id"] for f in usable_facts({"facts": fx.FERN_ONLY}, OK)}
    assert ids == {"f_sm_fern", "f_dur", "f_iu_fern_adm"}
    ids = {f["id"] for f in usable_facts({"facts": fx.MYSTUDIUM_ONLY}, OK)}
    assert ids == {"f_sm_my", "f_sm_fern", "f_own_price", "f_iu_dual_adm"}


def test_good_pages_pass():
    fern = fx.page(("Im Fernstudium dauert es 36 Monate.", ["f_dur"]),
                   ("Mit Abitur steigst Du direkt ein.", ["f_iu_fern_adm"]))
    assert status(check_models_offered(fern, fx.by_id(fx.FERN_ONLY))) == "pass"
    mystudium = fx.page(("Im Dualen Studium zahlst Du regulär 0 €.", ["f_own_price"]),
                        ("Im Duales myStudium lernst Du online.", ["f_sm_my"]),
                        ("Mit Abitur wirst Du im Dualen Studium direkt zugelassen.", ["f_iu_dual_adm"]))
    assert status(check_models_offered(mystudium, fx.by_id(fx.MYSTUDIUM_ONLY))) == "pass"


def test_specific_model_not_offered_fails():
    page = fx.page(("Im Virtuellen Dualen Studium lernst Du live online.", ["f_own_price"]))
    assert status(check_models_offered(page, fx.by_id(fx.MYSTUDIUM_ONLY))) == "fail"


def test_issue_names_sentence_and_offered_models():
    page = fx.page(("Im Dualen Studium startest Du am 1. Oktober.", ["f_iu_dual_start"]))
    res = check_models_offered(page, fx.by_id(fx.FERN_ONLY))
    assert any("s1" in i and "Fernstudium" in i for i in res.issues)


def test_not_run_without_study_models():
    page = fx.page(("Im Dualen Studium startest Du am 1. Oktober.", []))
    res = check_models_offered(page, {})
    assert status(res) == "not_run"


def test_run_gates_includes_models_offered():
    from pipeline.build.gates import run_gates
    page = fx.page(("Im Dualen Studium startest Du am 1. Oktober.", ["f_iu_dual_start"]))
    results = run_gates(page, "<html><body></body></html>", fx.by_id(fx.FERN_ONLY), OK, {}, {})
    assert "models_offered" in {r.name for r in results}


def test_sub_models_count_as_offered():
    """Review 2026-12-07: offered "Fernstudium Vollzeit" covers an IU-wide "Fernstudium" fact,
    and offered "Fernstudium" covers a "Fernstudium Teilzeit I" fact."""
    iu_fern = fx.fact("f_iu_exam", "exam_format", "online", "Fernstudium", owner="iu_wide")
    assert model_fact_problem(iu_fern, ["Fernstudium Vollzeit"]) is None
    iu_tz = fx.fact("f_iu_tz", "learning_method", "x", "Fernstudium Teilzeit I", owner="iu_wide")
    assert model_fact_problem(iu_tz, ["Fernstudium"]) is None


def test_own_variant_sub_model_is_offered_but_bare_family_page_is_not():
    facts = fx.MYSTUDIUM_ONLY + [fx.fact("f_tz", "price", "259 €", "Fernstudium Teilzeit II")]
    offered = offered_models(facts)
    assert "Fernstudium Teilzeit II" in offered
    assert "Duales Studium" not in offered        # f_own_price sits on the /duales-studium/ page


def test_words_that_only_start_with_dual_pass():
    page = fx.page(("Im Fernstudium lernst Du Dualismus und Dualität kennen.", ["f_dur"]))
    assert status(check_models_offered(page, fx.by_id(fx.FERN_ONLY))) == "pass"

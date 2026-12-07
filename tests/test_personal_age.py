"""A person's age must not reach a page (the user 2026-12-07: "Fernstudium mit
47"): the shared helper, the forum rewrite check and the page check `no_visitor_age`."""
import pytest

from pipeline.build import guide_checks as G
from pipeline.build.gates import status
from pipeline.personal_age import find_personal_ages
from pipeline.questions import check_general
from tests.evals.check_cases import good
from tests.planted_errors.build import fixtures as fx

PLANTED = "Fernstudium mit 47: Lohnt sich das?"


@pytest.mark.parametrize("text", [
    PLANTED, "Geht das mit 30 Jahren noch?", "Ich bin 47, lohnt sich das?", "mit Mitte 40 studieren?",
    "mit Ende 30 ein Studium?", "Als 52-Jährige bewerben?", "Er ist 47 Jahre alt", "Ü40 Studium?",
    "Lohnt sich das über 40?"])
def test_a_persons_age_is_found(text):
    assert find_personal_ages(text)


@pytest.mark.parametrize("text", [
    "Zugang ab 18", "Dauer: 36 Monate", "180 ECTS", "in 6 Semestern", "mit 20 Stunden pro Woche",
    "seit 2008", "mit 3 Schwerpunkten", "mit 30 Jahren Berufserfahrung", "mit 12 weiteren Modulen",
    "über 40 Module", "Studienstart mit 20 %"])
def test_programme_facts_are_not_ages(text):
    assert find_personal_ages(text) == []


def test_check_general_rejects_a_form_that_keeps_the_age_and_keeps_one_that_drops_it():
    orig = "Lohnt sich Fernstudium mit 47 noch?"
    kept, problems = check_general(orig, [PLANTED])
    assert kept == [] and "personal age" in problems[0] and "mit 47" in problems[0]
    kept, problems = check_general(orig, ["Lohnt sich Fernstudium?"])
    assert kept == ["Lohnt sich Fernstudium?"] and problems == []


def test_check_general_still_allows_programme_numbers_of_the_original():
    orig = "Geht Das Studium in 6 Semestern mit 20 Stunden pro Woche?"
    kept, _ = check_general(orig, [orig])
    assert kept == [orig]


def test_the_page_check_fails_a_planted_age_and_passes_the_known_good_page():
    from tests.evals.check_cases import _edit, inputs
    ok = good()
    assert status(G.check_no_visitor_age(ok["page"], ok["html"])) == "pass"
    bad = inputs(page=_edit("s8", text=PLANTED))
    r = G.check_no_visitor_age(bad["page"], bad["html"])
    assert status(r) == "fail" and "mit 47" in r.issues[0]


def test_the_page_check_reads_faq_questions_and_personalised_hooks():
    from tests.evals.check_cases import good_page
    page = good_page()
    faq = next(s for s in page["sections"] if s.get("key") == "faq")
    faq["faq"][0]["question"] = PLANTED
    assert status(G.check_no_visitor_age(page, "<html><body><p>Du studierst.</p></body></html>")) == "fail"
    page = good_page()
    page["variants"] = {"slots": {"hero_hook": {"alternatives": {"cost": {"text": "Mit 47 günstig studieren."}}}}}
    assert status(G.check_no_visitor_age(page, "<html><body><p>Du studierst.</p></body></html>")) == "fail"


def test_the_page_check_is_not_run_without_any_text():
    assert status(G.check_no_visitor_age({}, "")) == "not_run"


def test_the_check_is_a_registered_fixable_writer_check():
    cfg = fx.real_build_cfg()
    assert cfg["checks"]["no_visitor_age"]["owner"] == "writer"
    assert cfg["check_fixes"]["no_visitor_age"]["owner"] == "writer"

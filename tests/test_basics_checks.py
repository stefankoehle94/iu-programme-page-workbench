"""Overview page basics, Task B3 (spec §7): checks R1 fact_once, R2 hook_framing, R5
faq_answer_first, R7 no_risk_stats. Each has a planted error that fails it and a known-good case."""
from pathlib import Path

import yaml

from pipeline.build.basics_checks import (check_fact_once, check_faq_answer_first,
                                          check_hook_framing, check_no_risk_stats)
from pipeline.build.gates import status

CFG = yaml.safe_load((Path(__file__).resolve().parent.parent / "config/build.yaml").read_text(encoding="utf-8"))


def _s(sid, text, ids=()):
    return {"id": sid, "text": text, "type": "fact" if ids else "framing", "fact_ids": list(ids)}


def _page(**sections):
    return {"sections": [{"key": k, "sentences": v} for k, v in sections.items()]}


ECTS = "Das Studium umfasst 180 ECTS."


# ---------- R1 fact_once ----------

def test_fact_once_ects_three_sections_fails():
    page = _page(hero=[_s("s1", ECTS, ["f_ects"])], models=[_s("s2", ECTS, ["f_ects"])],
                 recognition=[_s("s3", ECTS, ["f_ects"])])
    r = check_fact_once(page)
    assert status(r) == "fail" and "f_ects" in " ".join(r.issues)
    assert "hero" in " ".join(r.issues) and "recognition" in " ".join(r.issues)


def test_fact_once_each_fact_once_passes():
    page = _page(recognition=[_s("s1", ECTS, ["f_ects"])], cost_time=[_s("s2", "Das Studium dauert 36 Monate.", ["f_dur"])])
    assert status(check_fact_once(page)) == "pass"


def test_fact_once_chip_plus_sentence_other_section_passes():
    page = _page(recognition=[_s("s1", ECTS, ["f_ects"])])
    page["hero"] = {"chips": [{"label": "ECTS", "value": "180 ECTS", "fact_ids": ["f_ects"]}]}
    assert status(check_fact_once(page)) == "pass"


def test_fact_once_sentence_repeats_table_value_same_section_fails():
    # C5 (Control's call 2026-12-04): the LEAD sentence may repeat one table value; a later one may not
    page = _page(cost_time=[_s("s1", "Im Dualen Studium zahlt der Praxispartner.", ["f_fund"]),
                            _s("s2", "Das Fernstudium kostet regulär 399 € im Monat.", ["f_price"])])
    page["sections"][0]["table"] = [{"model": "Fernstudium", "field": "price", "value": "399 € im Monat",
                                    "fact_id": "f_price"}]
    r = check_fact_once(page)
    assert status(r) == "fail" and "table" in " ".join(r.issues)


def test_fact_once_sentence_with_other_table_value_passes():
    page = _page(cost_time=[_s("s1", "Im Dualen Studium zahlt der Praxispartner.", ["f_fund"])])
    page["sections"][0]["table"] = [{"model": "Fernstudium", "field": "price", "value": "399 € im Monat",
                                    "fact_id": "f_price"}]
    assert status(check_fact_once(page)) == "pass"


def test_fact_once_ignores_faq():
    page = _page(cost_time=[_s("s1", "Das kostet 399 €.", ["f_price"])],
                 faq=[_s("s2", "Ja, es kostet 399 €.", ["f_price"])])
    assert status(check_fact_once(page)) == "pass"


def test_fact_once_without_sentences_is_not_run():
    assert status(check_fact_once({"sections": []})) == "not_run"


# ---------- R2 hook_framing ----------

def _hook(text, **extra):
    return {"hero": {"hook": {"text": text, **extra}}}


def test_hook_with_digits_fails():
    r = check_hook_framing(_hook("Mit 180 ECTS hilfst Du Menschen."), CFG)
    assert status(r) == "fail" and "digit" in " ".join(r.issues)


def test_hook_with_claim_word_fails():
    assert status(check_hook_framing(_hook("Garantiert ein Job, in dem Du Menschen hilfst."), CFG)) == "fail"


def test_hook_with_fact_id_fails():
    assert status(check_hook_framing(_hook("Du hilfst Menschen.", fact_ids=["f_career"]), CFG)) == "fail"


def test_plain_hook_passes():
    assert status(check_hook_framing(_hook("Du hilfst Menschen in schwierigen Lagen."), CFG)) == "pass"


def test_no_hook_is_not_run():
    assert status(check_hook_framing({}, CFG)) == "not_run"


# ---------- R5 faq_answer_first ----------

def _faq(question, answer):
    page = _page(faq=[_s("s1", answer, ["f"])])
    page["sections"][0]["faq"] = [{"question": question, "sentence_ids": ["s1"]}]
    return page


def test_faq_yes_no_without_ja_nein_fails():
    r = check_faq_answer_first(_faq("Kann ich BAföG bekommen?", "Das Studium ist BAföG-fähig."), CFG)
    assert status(r) == "fail" and "BAföG" in " ".join(r.issues)


def test_faq_yes_no_with_ja_passes():
    assert status(check_faq_answer_first(_faq("Kann ich BAföG bekommen?", "Ja, das Studium ist BAföG-fähig."), CFG)) == "pass"
    assert status(check_faq_answer_first(_faq("Brauche ich Abitur?", "Nein. Es geht auch ohne."), CFG)) == "pass"


def test_faq_w_question_is_not_judged_yes_no():
    assert status(check_faq_answer_first(_faq("Wie lange dauert das Studium?", "36 Monate im Vollzeitmodell."), CFG)) == "pass"


def test_faq_choice_question_is_not_judged_yes_no():
    assert status(check_faq_answer_first(_faq("Ist Fernstudium oder Duales Studium besser für mich?", "Das hängt von Deinem Alltag ab."), CFG)) == "pass"


def test_faq_without_questions_is_not_run():
    assert status(check_faq_answer_first(_page(hero=[]), CFG)) == "not_run"


# ---------- R7 no_risk_stats ----------

FACTS = {"f_auto": {"id": "f_auto", "field": "automation_risk", "quote": "9 %"},
         "f_fut": {"id": "f_fut", "field": "career_future",
                   "quote": "9% der typischen Aufgaben könnten vollständig von Maschinen ausgeführt werden."},
         "f_qube": {"id": "f_qube", "field": "career_future",
                    "quote": "Der Bedarf an Fachkräften steigt bis 2040."}}


def test_no_risk_stats_fails():
    page = _page(why=[_s("s1", "Laut IAB könnten 9 % der Aufgaben von Maschinen erledigt werden.", ["f_fut"])])
    r = check_no_risk_stats(page, FACTS, CFG)
    assert status(r) == "fail" and "s1" in " ".join(r.issues)
    page = _page(why=[_s("s1", "Laut IAB liegt das Risiko bei 9 %.", ["f_auto"])])
    assert status(check_no_risk_stats(page, FACTS, CFG)) == "fail"


def test_no_risk_stats_demand_projection_passes():
    page = _page(why=[_s("s1", "Laut BIBB steigt der Bedarf bis 2040.", ["f_qube"])])
    assert status(check_no_risk_stats(page, FACTS, CFG)) == "pass"


def test_new_checks_are_in_the_catalogue_and_groups():
    rows = CFG["checks"]
    members = {m for r in rows.values() for m in r.get("members") or []}
    grouped = {c for g in CFG["check_groups"] for c in g["checks"]}
    for name in ("fact_once", "hook_framing", "layer_cards", "faq_answer_first", "mock_honest",
                 "no_risk_stats", "images_logged"):
        assert name in members, name
        assert name in grouped or any(name in (r.get("members") or []) and r.get("group") for r in rows.values()), name

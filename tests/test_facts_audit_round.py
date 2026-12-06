"""Audit round (2026-12-02), written BEFORE the code: number words in conflicts, all-models vs
model conflicts, lead-in quotes, model taken from IU-wide model pages. Planted errors:
tests/planted_errors/fact_*.py."""
import runpy
from pathlib import Path

import pytest

from pipeline.facts import _markers, detect_conflicts, load_fields, validate_fact
from pipeline.fetch import source_id, write_snapshot
from pipeline.util import read_yaml

PLANTED = Path(__file__).parent / "planted_errors"
NOW = "2026-12-02T10:00:00Z"
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []},
       "independent_fields": {}}
FIELDS = load_fields()


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def snap(tmp_path, url, body, extra):
    write_snapshot(tmp_path, url, f"<html><head><title>t</title></head><body>{body}</body></html>",
                   NOW, 1, extra)
    return source_id(url)


def check(tmp_path, url, body, raw, extra):
    sid = snap(tmp_path, url, body, extra)
    return validate_fact({**raw, "source_id": sid}, FIELDS, tmp_path, CFG, programme="x")


def tf(i, value, model):
    return {"id": i, "field": "trial_month", "model": model, "value": value}


# ---- A1 number words ----

@pytest.mark.parametrize("text,expected", [("vier Wochen kostenlos", "4"), ("zwei Monate", "2"),
                                           ("ein Monat gratis", "1"), ("zwölf Semester", "12")])
def test_number_word_before_unit_counts(text, expected):
    assert expected in _markers(text, "trial_month")


def test_number_word_without_unit_is_no_number():
    assert not (_markers("ein Studium", "duration") - {"pol:pos"})


# ---- A2 all models vs one model ----

def test_PLANT_all_vs_model_conflict():
    facts = planted("fact_conflict_all_vs_model")["FACTS"]
    c = detect_conflicts(facts)
    assert len(c) == 1 and set(c[0]["fact_ids"]) == {"a", "b"}


def test_same_number_word_and_digit_no_conflict():
    assert detect_conflicts([tf("a", "4 Wochen kostenlos", None),
                             tf("b", "vier Wochen kostenlos testen", "Fernstudium")]) == []


def test_different_models_neither_none_no_conflict():
    f = [{"id": "a", "field": "price", "model": "Duales Studium", "value": "0 €"},
         {"id": "b", "field": "price", "model": "Fernstudium Vollzeit", "value": "399 €"}]
    assert detect_conflicts(f) == []


# ---- B lead-in quotes ----

def test_PLANT_lead_in_quote_rejected(tmp_path):
    p = planted("fact_quote_lead_in")
    fact, problems = check(tmp_path, "https://www.iu.de/bachelor/x/inhalte/", p["BODY"], p["RAW"],
                           {"programme": "x", "role": "programme"})
    assert fact is None and any("lead-in" in x for x in problems), problems


def test_quote_with_a_content_word_accepted(tmp_path):
    body = "<p>Inhalte sind unter anderem Gesundheitsökonomie, Qualitätsmanagement.</p>"
    raw = {"field": "contents", "value": "Gesundheitsökonomie, Qualitätsmanagement",
           "quote": "Inhalte sind unter anderem Gesundheitsökonomie", "model": None}
    fact, problems = check(tmp_path, "https://www.iu.de/bachelor/x/inhalte/", body, raw,
                           {"programme": "x", "role": "programme"})
    assert fact and not problems, problems


# ---- C model from IU-wide model pages ----

def test_config_has_model_url_segments():
    import yaml
    from pipeline.facts import FIELDS_PATH
    cfg = read_yaml(FIELDS_PATH)
    assert cfg["model_url_segments"] == {"fernstudium": "Fernstudium",
                                         "duales-studium": "Duales Studium"}


def test_PLANT_model_taken_from_iu_wide_page(tmp_path):
    p = planted("fact_model_from_iu_wide_page")
    fact, problems = check(tmp_path, p["URL"], p["BODY"], p["RAW"], {"role": "iu_wide"})
    assert fact and fact["model"] == "Duales Studium", problems


def test_PLANT_model_page_mismatch_rejected(tmp_path):
    p = planted("fact_model_page_mismatch")
    fact, problems = check(tmp_path, p["URL"], p["BODY"], p["RAW"], {"role": "iu_wide"})
    assert fact is None and any("model page" in x for x in problems), problems


def test_sub_model_on_its_family_page_stays(tmp_path):
    body = "<p>Im Fernstudium Vollzeit zahlst du monatlich 359 € laut FAQ.</p>"
    raw = {"field": "funding", "value": "359 €", "model": "Fernstudium Vollzeit",
           "quote": "Fernstudium Vollzeit zahlst du monatlich 359 €"}
    fact, problems = check(tmp_path, "https://www.iu.de/fernstudium/faq/", body, raw,
                           {"role": "iu_wide"})
    assert fact and fact["model"] == "Fernstudium Vollzeit", problems


def test_other_iu_wide_page_keeps_model_none(tmp_path):
    raw = {"field": "funding", "value": "Praxispartner übernimmt Gebühren", "model": None,
           "quote": "Praxispartner übernimmt Gebühren"}
    fact, problems = check(tmp_path, "https://www.iu.de/hochschule/faq/",
                           "<p>Der Praxispartner übernimmt Gebühren im dualen Modell.</p>", raw,
                           {"role": "iu_wide"})
    assert fact and fact["model"] is None, problems

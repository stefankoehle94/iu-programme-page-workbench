"""BERUFENET may prove next_degree as well as career_fields (the user, 2026-12-02), framed as
general information about the study SUBJECT, never a promise about IU.

Written BEFORE the code (test-first). No network. Tests marked "PLANT:" must fail if the check
is missing. New gate: `about: subject` fields reject a value that names the institution.
"""
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.discover import load_rules
from pipeline.facts import fields_for_source, load_fields, validate_fact
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors"
TODAY = "2026-12-02"
SOURCES = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
BERUFENET = "https://web.arbeitsagentur.de/berufenet/beruf/93948#perspektiven"
IU_PAGE = "https://www.iu.de/studium/psychologie/"
GOOD_QUOTE = "Weiterführende Studienfächer: Psychologie (Master), Klinische Psychologie (Master)"
PLANT_VALUE = runpy.run_path(str(PLANTED / "fact_subject_value_names_iu.py"))
PLANT_CAREER = runpy.run_path(str(PLANTED / "fact_subject_career_names_iu.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


@pytest.fixture
def fields():
    return load_fields()


@pytest.fixture
def sources_dir(tmp_path):
    d = tmp_path / "sources"
    meta = {"role": "independent", "for_programme": "x"}
    write_snapshot(d, BERUFENET,
                   page(f"<p>{PLANT_VALUE['QUOTE']}</p><p>{PLANT_CAREER['QUOTE']}</p>"
                        f"<p>{GOOD_QUOTE}</p>"),
                   "2026-12-02T10:00:00Z", 2, meta)
    write_snapshot(d, IU_PAGE, page(f"<p>{GOOD_QUOTE}</p>"), "2026-12-02T10:00:00Z", 1,
                   {"for_programme": "x"})
    return d


def check(raw, fields, sources_dir):
    return validate_fact(raw, fields, sources_dir, SOURCES, today=TODAY)


# 1. real config
def test_config_berufenet_lists_both_fields():
    assert SOURCES["independent_fields"]["web.arbeitsagentur.de"] == ["career_fields", "next_degree"]


def test_config_berufenet_rule_has_both_fields():
    by_id = {r["id"]: r for r in load_rules()}
    assert by_id["berufenet_study_subject"]["fields"] == ["career_fields", "next_degree"]


# 2. fields_for_source
def test_berufenet_page_gets_both_fields(fields):
    meta = {"role": "independent", "url": BERUFENET}
    assert {f["key"] for f in fields_for_source(meta, fields, SOURCES)} == \
        {"career_fields", "next_degree"}


def test_kmk_still_lists_next_degree(fields):
    meta = {"role": "independent", "url": "https://www.kmk.org/x.html"}
    assert "next_degree" in {f["key"] for f in fields_for_source(meta, fields, SOURCES)}


# 3. the subject gate
def test_config_subject_flag_on_both_fields(fields):
    by = {f["key"]: f for f in fields}
    for key in ("career_fields", "next_degree"):
        assert by[key].get("about") == "subject", key


def test_plant_next_degree_value_names_iu_is_rejected(sources_dir, fields):
    fact, problems = check(PLANT_VALUE["RAW"], fields, sources_dir)
    assert fact is None
    assert any("subject" in p for p in problems), problems


def test_plant_career_fields_value_names_iu_is_rejected(sources_dir, fields):
    fact, problems = check(PLANT_CAREER["RAW"], fields, sources_dir)
    assert fact is None
    assert any("subject" in p for p in problems), problems


def test_known_good_next_degree_from_berufenet_is_accepted(sources_dir, fields):
    raw = {"field": "next_degree", "value": "Master in Psychologie, Klinischer Psychologie",
           "quote": GOOD_QUOTE, "source_id": PLANT_VALUE["RAW"]["source_id"], "model": None}
    fact, problems = check(raw, fields, sources_dir)
    assert problems == [] and fact is not None
    assert fact.get("authority") == "external"


def test_known_good_career_fields_without_iu_name_is_accepted(sources_dir, fields):
    raw = {"field": "career_fields", "value": "Jugendhilfe, Beratungsstellen, Schulen",
           "quote": PLANT_CAREER["QUOTE"], "source_id": PLANT_CAREER["RAW"]["source_id"],
           "model": None}
    fact, problems = check(raw, fields, sources_dir)
    assert problems == [] and fact is not None


def test_iux_is_not_the_institution_name(sources_dir, fields):
    raw = {"field": "next_degree", "value": "Master in IUx-Psychologie",
           "quote": GOOD_QUOTE, "source_id": PLANT_VALUE["RAW"]["source_id"], "model": None}
    _, problems = check(raw, fields, sources_dir)
    assert not any("subject" in p for p in problems), problems


def test_next_degree_from_iu_page_is_still_rejected(sources_dir, fields):
    from pipeline.fetch import source_id
    raw = {"field": "next_degree", "value": "Master in Psychologie", "quote": GOOD_QUOTE,
           "source_id": source_id(IU_PAGE), "model": None}
    fact, problems = check(raw, fields, sources_dir)
    assert fact is None and problems


# 4. extractor prompt
def test_independent_prompt_has_next_degree_rule():
    text = (ROOT / "prompts" / "extractor_independent.md").read_text(encoding="utf-8")
    assert "next_degree" in text
    assert "weiterführende" in text.lower()

"""Time-limited statements (accreditation "für fünf Jahre" ...) need a start year, and the
end must not be in the past. Offline. Tests marked "PLANT:" must fail if the check is missing.
Real case: Wissenschaftsrat press release, January 2021, checked on 2026-12-02.
"""
import runpy
from pathlib import Path

import pytest

import pipeline.facts as facts
from pipeline.facts import load_fields, validate_fact
from pipeline.fetch import write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
TODAY = "2026-12-02"
WR_URL = "https://www.wissenschaftsrat.de/SharedDocs/Pressemitteilungen/DE/PM_2021/PM_0421.html"
CFG = {
    "tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["www.wissenschaftsrat.de"]}},
    "blocked": {"domains": []},
    "independent_fields": {"www.wissenschaftsrat.de": ["accreditation"]},
}


def _with_publishers(c):
    """Fact record (Phase B): every tier-2 host names a publisher and licence."""
    c["publishers"] = {h: {"publisher": f"Herausgeber {h}", "licence": "Zitat mit Quellenangabe"}
                       for h in (c.get("tiers", {}).get(2, {}).get("domains") or [])}
    return c


_with_publishers(CFG)


def tlp(value, quote, today=TODAY):
    assert hasattr(facts, "time_limit_problems"), "time_limit_problems is missing in pipeline/facts.py"
    return facts.time_limit_problems(value, quote, today)


def has_time_problem(problems):
    return any(p.startswith("time:") for p in problems)


# ---- unit: time_limit_problems ----

@pytest.mark.parametrize("word", ["fünf", "5", "zehn", "eins", "zwölf", "drei"])
def test_plant_n_years_without_start_year_fails(word):
    """PLANT: 'für N Jahre' with no 4-digit year in the quote (digit and word forms)."""
    problems = tlp("x", f"Die Hochschule wird für {word} Jahre reakkreditiert.")
    assert has_time_problem(problems)
    assert any("without a start year" in p for p in problems)


def test_plant_dauer_von_n_jahren_without_year_fails():
    """PLANT: 'für die Dauer von N Jahren' phrase, no year."""
    assert has_time_problem(tlp("x", "Akkreditiert für die Dauer von sieben Jahren."))


def test_plant_time_words_only_in_value_fail_without_year():
    """PLANT: the time limit is in the value, the quote has no year."""
    assert has_time_problem(tlp("für 5 Jahre akkreditiert", "Die Hochschule wurde akkreditiert."))


def test_plant_expired_n_years_fails():
    """PLANT: 2019 + 5 = 2024 < 2026."""
    assert has_time_problem(tlp("x", "Im Jahr 2019 für fünf Jahre reakkreditiert."))


def test_plant_expired_dauer_von_fails():
    """PLANT: 2020 + 3 = 2023 < 2026."""
    assert has_time_problem(tlp("x", "2020 akkreditiert für die Dauer von 3 Jahren."))


@pytest.mark.parametrize("quote", [
    "Bis 2025 ist die Hochschule akkreditiert.",
    "Der Studiengang ist gültig bis 2020 akkreditiert.",
    "Die Akkreditierung läuft bis zum 31.12.2025.",
    "Die Akkreditierung läuft bis zum 01.12.2026.",
])
def test_plant_end_date_in_the_past_fails(quote):
    """PLANT: 'bis YYYY' / 'gültig bis' / 'bis zum DD.MM.YYYY' ended before today."""
    assert has_time_problem(tlp("x", quote))


def test_plant_year_found_only_in_value_is_not_enough_for_end_date_in_past():
    """PLANT: end date in the value (bis 2020) is also checked."""
    assert has_time_problem(tlp("akkreditiert bis 2020", "Die Hochschule ist akkreditiert."))


@pytest.mark.parametrize("quote", [
    "Die Hochschule wurde 2022 für fünf Jahre reakkreditiert.",    # 2027 > 2026 (boundary, <= rule)
    "Die Hochschule wurde 2024 für fünf Jahre reakkreditiert.",
    "Im Jahr 2020 für zehn Jahre akkreditiert.",
    "Im Jahr 2023 für die Dauer von 5 Jahren akkreditiert.",
    "Seit 2015 akkreditiert, 2024 für fünf Jahre reakkreditiert.",  # latest year is the start
])
def test_n_years_with_valid_start_year_passes(quote):
    assert tlp("x", quote) == []


@pytest.mark.parametrize("quote", [
    "Die Systemreakkreditierung gilt bis 2033.",
    "Der Studiengang ist gültig bis 2030 akkreditiert.",
    "Die Akkreditierung läuft bis zum 31.12.2026.",
    "Die Akkreditierung läuft bis zum 02.12.2026.",     # today is still inside
])
def test_end_date_in_the_future_passes(quote):
    assert tlp("x", quote) == []


@pytest.mark.parametrize("value,quote", [
    ("Bachelor of Arts (B.A.)", "Der Abschluss lautet Bachelor of Arts (B.A.)."),
    ("180 ECTS", "Das Studium umfasst insgesamt 180 ECTS-Punkte."),
])
def test_no_time_words_no_problem(value, quote):
    assert tlp(value, quote) == []


def test_today_defaults_are_explicit_string_dates():
    # the same quote flips with the date: 2022 + 5 = 2027 (end year <= current year fails)
    q = "Im Jahr 2022 für fünf Jahre reakkreditiert."
    assert tlp("x", q, "2026-12-02") == []
    assert has_time_problem(tlp("x", q, "2027-01-01"))


# ---- integration: validate_fact ----

@pytest.fixture
def sources_dir(tmp_path):
    d = tmp_path / "sources"
    now = "2026-12-02T10:00:00Z"
    wr = runpy.run_path(str(PLANTED / "fact_time_limited_no_year.py"))
    write_snapshot(d, wr["URL"], f"<html><head><title>t</title></head><body>{wr['BODY']}"
                   "<p>Die IU Internationale Hochschule wurde 2024 für fünf Jahre reakkreditiert.</p>"
                   "<p>Die Hochschule wurde 2019 für fünf Jahre reakkreditiert.</p>"
                   "</body></html>", now, 2)
    return d


def _raw(plant, **kw):
    r = dict(plant["RAW"])
    r.update(kw)
    return r


def test_plant_real_wissenschaftsrat_quote_rejected_by_validate_fact(sources_dir):
    """PLANT: the real expired-by-now accreditation without a year must not become a fact."""
    plant = runpy.run_path(str(PLANTED / "fact_time_limited_no_year.py"))
    sid = _sid(sources_dir)
    fact, problems = validate_fact(_raw(plant, source_id=sid), load_fields(), sources_dir,
                                   CFG, today=TODAY)
    assert fact is None and has_time_problem(problems)


def test_plant_expired_with_year_rejected_by_validate_fact(sources_dir):
    """PLANT: quote has a year, but 2019 + 5 < 2026."""
    plant = runpy.run_path(str(PLANTED / "fact_time_limited_no_year.py"))
    q = "Die Hochschule wurde 2019 für fünf Jahre reakkreditiert."
    fact, problems = validate_fact(_raw(plant, source_id=_sid(sources_dir), quote=q),
                                   load_fields(), sources_dir, CFG, today=TODAY)
    assert fact is None and has_time_problem(problems)


def test_known_good_time_limited_with_year_passes_validate_fact(sources_dir):
    plant = runpy.run_path(str(PLANTED / "fact_time_limited_no_year.py"))
    q = "Die IU Internationale Hochschule wurde 2024 für fünf Jahre reakkreditiert."
    plant = {**plant, "RAW": {**plant["RAW"], "value": "IU reakkreditiert 2024"}}
    fact, problems = validate_fact(_raw(plant, source_id=_sid(sources_dir), quote=q),
                                   load_fields(), sources_dir, CFG, today=TODAY)
    assert problems == [] and fact is not None and fact["tier"] == 2


def test_validate_fact_today_is_optional():
    import inspect
    p = inspect.signature(validate_fact).parameters.get("today")
    assert p is not None and p.default is None


def _sid(sources_dir):
    return next(p.name for p in Path(sources_dir).iterdir() if p.is_dir())

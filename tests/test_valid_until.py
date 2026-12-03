"""valid_until: the LAST day a fact holds (ISO), from time limits in value/quote; key absent
otherwise. Written BEFORE the code (contract from the refresh loop). Offline.
Planted errors: tests/planted_errors/fact_valid_until_*.py. Tests marked "PLANT:" must fail if
the check is missing."""
import re
import runpy
from datetime import date
from pathlib import Path

import pytest

import pipeline.facts as facts
from pipeline.facts import build_fact_file, load_fields, validate_fact
from pipeline.fetch import write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
TODAY = "2026-12-02"
NOW = "2026-12-02T10:00:00Z"
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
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


def vu(field, value, quote):
    assert hasattr(facts, "valid_until"), "valid_until is missing in pipeline/facts.py"
    return facts.valid_until(field, value, quote)


def planted(name):
    return runpy.run_path(str(PLANTED / f"fact_valid_until_{name}.py"))


def _setup(tmp_path, url, body):
    d = tmp_path / "sources"
    write_snapshot(d, url, f"<html><head><title>t</title></head><body>{body}</body></html>",
                   NOW, 2)
    return d, next(p.name for p in d.iterdir() if p.is_dir())


def run(tmp_path, plant, **kw):
    d, sid = _setup(tmp_path, plant["URL"], plant["BODY"])
    raw = {**plant["RAW"], "source_id": sid, **kw}
    fact, problems = validate_fact(raw, load_fields(), d, CFG, today=TODAY)
    return fact, problems


# ---- unit: valid_until ----

@pytest.mark.parametrize("field,value,quote,expected", [
    ("accreditation", "x", "2022 für fünf Jahre reakkreditiert", "2026-12-31"),
    ("accreditation", "x", "Die IU wurde 2024 für fünf Jahre reakkreditiert.", "2028-12-31"),
    ("accreditation", "x", "Seit 2015 akkreditiert, 2024 für 3 Jahre reakkreditiert.", "2026-12-31"),
    ("funding", "x", "Gilt bis 31.12.2027 für alle.", "2027-12-31"),
    ("funding", "x", "Gilt bis 31.12.27 für alle.", "2027-12-31"),
    ("funding", "x", "Gilt bis Ende März 2027 für alle.", "2027-03-31"),
    ("funding", "x", "Gilt bis März 2027 für alle.", "2027-03-31"),
    ("funding", "x", "Gilt bis Februar 2028 für alle.", "2028-02-29"),     # leap year
    ("funding", "x", "Gilt bis 15. März 2027 für alle.", "2027-03-15"),
    ("funding", "x", "Gilt bis 2028 für alle.", "2028-12-31"),
    ("funding", "Stipendium bis 31.12.2027", "Die IU bietet ein Stipendium an.", "2027-12-31"),
    ("study_start", "1. Oktober 2027", "Start am 1. Oktober 2027.", "2027-10-01"),
    ("study_start", "01.10.2027", "Start am 01.10.2027.", "2027-10-01"),
    ("study_start", "Oktober 2027", "Start im Oktober 2027.", "2027-10-01"),
])
def test_valid_until_dates(field, value, quote, expected):
    assert vu(field, value, quote) == expected


def test_plant_earliest_of_several_limits_wins():
    """PLANT: three limits (2028-12-31, 2027-03-31, 2029-12-31): the earliest must win."""
    q = "Gilt bis 2028, Angebot bis Ende März 2027, Akkreditierung 2025 für fünf Jahre."
    assert vu("funding", "x", q) == "2027-03-31"


@pytest.mark.parametrize("value", ["Start jederzeit möglich", "monatlich", "2027"])
def test_study_start_without_a_full_date_is_none(value):
    assert vu("study_start", value, "Der Studienstart ist jederzeit möglich, ab 2027 neu.") is None


def test_plant_for_n_years_without_start_year_is_none():
    """PLANT: no year in the quote: never guess."""
    assert vu("accreditation", "x", "Die IU wurde für fünf Jahre reakkreditiert.") is None


def test_plant_invalid_date_is_ignored():
    """PLANT: 'bis 31.02.2027' is no date."""
    assert vu("funding", "x", "Stipendium bis 31.02.2027 für alle.") is None


def test_invalid_date_does_not_hide_a_valid_limit():
    assert vu("funding", "x", "Bis 31.02.2027 oder bis 30.06.2028 gültig.") == "2028-06-30"


def test_start_date_only_counts_for_study_start():
    """PLANT: a date in the value of another field is not a limit."""
    assert vu("funding", "1. Oktober 2027", "Die IU zahlt einen Zuschuss für Studierende.") is None


def test_no_limit_is_none():
    assert vu("degree", "Bachelor of Arts", "Der Abschluss lautet Bachelor of Arts (B.A.).") is None


def test_every_result_is_iso_and_parses():
    cases = [("accreditation", "x", "2024 für fünf Jahre akkreditiert"),
             ("funding", "x", "bis Ende Februar 2028 gültig"),
             ("funding", "x", "bis 31.12.27 gültig"),
             ("study_start", "1. Oktober 2027", "Start am 1. Oktober 2027"),
             ("funding", "x", "bis 2030 gültig")]
    for f, v, q in cases:
        r = vu(f, v, q)
        assert r is not None and ISO.match(r), (f, v, q, r)
        date.fromisoformat(r)


# ---- integration: validate_fact ----

def test_plant_expired_start_rejected(tmp_path):
    """PLANT: study_start 1. Oktober 2025 is past (today 2026-12-02)."""
    fact, problems = run(tmp_path, planted("expired_start"))
    assert fact is None and any("expired" in p for p in problems)


def test_plant_expired_offer_rejected_for_iu_field(tmp_path):
    """PLANT: 'Stipendium bis 31.12.2025' in an IU-authority field (funding)."""
    fact, problems = run(tmp_path, planted("expired_offer"))
    assert fact is None and any("expired" in p for p in problems)


def test_plant_no_year_start_accepted_without_key(tmp_path):
    """PLANT: 'Start jederzeit möglich' must stay accepted and get no valid_until."""
    fact, problems = run(tmp_path, planted("no_year"))
    assert problems == [] and fact is not None
    assert "valid_until" not in fact


def test_plant_bad_date_gets_no_valid_until(tmp_path):
    """PLANT: 'bis 31.02.2027' must never produce a valid_until."""
    fact, problems = run(tmp_path, planted("bad_date"))
    assert "valid_until" not in (fact or {})


def test_known_good_future_start_gets_valid_until(tmp_path):
    q = "Der nächste Studienstart ist am 1. April 2027 an der IU."
    plant = {"URL": "https://www.iu.de/studium/start/", "BODY": f"<p>{q}</p>",
             "RAW": {"field": "study_start", "value": "1. April 2027", "quote": q,
                     "source_id": None, "model": None}}
    fact, problems = run(tmp_path, plant)
    assert problems == [] and fact is not None
    assert fact["valid_until"] == "2027-04-01"


def test_known_good_external_accreditation_gets_valid_until(tmp_path):
    q = "Die IU wurde 2024 für fünf Jahre reakkreditiert."
    plant = {"URL": "https://www.wissenschaftsrat.de/x/pm.html", "BODY": f"<p>{q}</p>",
             "RAW": {"field": "accreditation", "value": "IU reakkreditiert", "quote": q,
                     "source_id": None, "model": None}}
    fact, problems = run(tmp_path, plant)
    assert problems == [] and fact is not None
    assert fact["valid_until"] == "2028-12-31"
    assert ISO.match(fact["valid_until"]) and date.fromisoformat(fact["valid_until"])


def test_boundary_last_day_is_not_expired(tmp_path):
    q = "Der Studienstart ist am 2. Dezember 2026 an der IU."   # valid_until == today
    plant = {"URL": "https://www.iu.de/studium/start/", "BODY": f"<p>{q}</p>",
             "RAW": {"field": "study_start", "value": "2. Dezember 2026", "quote": q,
                     "source_id": None, "model": None}}
    fact, problems = run(tmp_path, plant)
    assert fact is not None and fact["valid_until"] == "2026-12-02"


# ---- the key survives build_fact_file and merge_with_previous ----

def test_key_survives_build_fact_file_and_merge(tmp_path):
    q = "Der nächste Studienstart ist am 1. April 2099 an der IU."
    d, sid = _setup(tmp_path, "https://www.iu.de/studium/start/", f"<p>{q}</p>")
    raw = {"field": "study_start", "value": "1. April 2099", "quote": q, "source_id": sid,
           "model": None}
    doc = build_fact_file("x", [raw], load_fields(), d, CFG)
    assert [f.get("valid_until") for f in doc["facts"]] == ["2099-04-01"]
    old = {**doc, "facts": [{**doc["facts"][0], "status": "approved", "decided_by": "user"}]}
    merged = facts.merge_with_previous(doc, old, load_fields(), sources_cfg=CFG, sources_dir=d)
    assert [f.get("valid_until") for f in merged["facts"]] == ["2099-04-01"]


# ---- code-review round (2026-12-02) ----

def test_plant_start_list_holds_until_the_last_start():
    """PLANT: 'Oktober 2026, April 2027' is not over on 2026-12-02; starts use the LATEST date."""
    assert vu("study_start", "Oktober 2026, April 2027", "x") == "2027-04-01"


def test_end_limit_still_cuts_a_start_list_short():
    assert vu("study_start", "April 2027", "Angebot gilt bis 31.01.2027") == "2027-01-31"


def test_plant_carried_old_fact_without_key_gets_it_or_is_rejected(tmp_path):
    """PLANT: a decided fact saved before valid_until existed must get the key on merge,
    and one whose start has passed must not survive the merge."""
    q_ok = "Der nächste Studienstart ist am 1. April 2099 an der IU."
    q_old = "Der nächste Studienstart war am 1. April 2020 an der IU."
    d, sid = _setup(tmp_path, "https://www.iu.de/studium/start/", f"<p>{q_ok}</p><p>{q_old}</p>")
    base = {"field": "study_start", "source_id": sid, "model": None, "status": "approved",
            "decided_by": "user", "risk": "low", "authority": "iu"}
    ok = {**base, "id": "f_ok", "value": "1. April 2099", "quote": q_ok}
    old = {**base, "id": "f_old", "value": "1. April 2020", "quote": q_old}
    new_doc = {"facts": [], "rejected": [], "conflicts": [], "gaps": []}
    merged = facts.merge_with_previous(new_doc, {"facts": [ok, old]}, load_fields(),
                                       sources_cfg=CFG, sources_dir=d)
    by = {f["id"]: f for f in merged["facts"]}
    assert by["f_ok"].get("valid_until") == "2099-04-01"
    assert "f_old" not in by


def test_plant_kept_decided_fact_takes_the_new_quote_and_date(tmp_path):
    """PLANT: the page moved 'bis 2097' to 'bis 2098'; a kept decided fact (same id) must not
    keep the old date."""
    q_new = "Das Stipendium gilt bis 2098 an der IU."
    d, sid = _setup(tmp_path, "https://www.iu.de/finanzierung/", f"<p>{q_new}</p>")
    raw = {"field": "funding", "value": "Stipendium", "quote": q_new, "source_id": sid,
           "model": None}
    doc = build_fact_file("x", [raw], load_fields(), d, CFG)
    new_fact = doc["facts"][0]
    old_fact = {**new_fact, "quote": "Das Stipendium gilt bis 2097 an der IU.",
                "valid_until": "2097-12-31", "status": "approved", "decided_by": "user"}
    merged = facts.merge_with_previous(doc, {"facts": [old_fact]}, load_fields(),
                                       sources_cfg=CFG, sources_dir=d)
    assert [f.get("valid_until") for f in merged["facts"]] == ["2098-12-31"]


def test_plant_trim_recomputes_valid_until(tmp_path):
    """PLANT: auto_decide trims the value to the quote; valid_until follows the new value."""
    from pipeline.fact_decide import auto_decide
    q = "Studienstart: 1. Oktober 2098 und 1. April 2099"
    d, sid = _setup(tmp_path, "https://www.iu.de/studium/start/", f"<p>{q}</p>")
    raw = {"field": "study_start", "value": "1. April 2099 Wintersemester extra", "quote": q,
           "source_id": sid, "model": None}
    doc = build_fact_file("x", [raw], load_fields(), d, CFG)
    doc, _ = auto_decide(doc, load_fields(), d, "B.A.", [])
    f = doc["facts"][0]
    if f["value"] == q:                                  # it was trimmed
        assert f.get("valid_until") == facts.valid_until("study_start", q, q)

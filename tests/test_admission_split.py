"""Admission split and 'no matching statement stays a gap' (Stefan, 2026-12-02). Written BEFORE
the code. Planted errors: tests/planted_errors/fact_admission_legal_rule.py and
fact_independent_no_matching_statement.py."""
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.fact_decide import auto_decide
from pipeline.facts import _gap_reason, build_fact_file, load_fields, validate_fact
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors"
NOW = "2026-12-02T10:00:00Z"
CFG = {
    "tiers": {1: {"domains": ["www.iu.de"]},
              2: {"domains": ["akkreditierungsrat.de", "www.kmk.org"]}},
    "blocked": {"domains": []},
    "independent_fields": {"akkreditierungsrat.de": ["accreditation"],
                           "www.kmk.org": ["next_degree", "admission_legal_basis"]},
    # fact record (Phase B): every tier-2 host names a publisher and licence
    "publishers": {h: {"publisher": f"Herausgeber {h}", "licence": "Zitat mit Quellenangabe"}
                   for h in ("akkreditierungsrat.de", "www.kmk.org")},
}


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


@pytest.fixture
def fields():
    return load_fields()


# ---- D: config ----

def test_config_admission_legal_basis_is_external_and_listed_for_kmk():
    ff = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    src = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    f = {x["key"]: x for x in ff["fields"]}["admission_legal_basis"]
    assert f["authority"] == "external" and f["question"] == "admission"
    assert f["scope"] == "iu" and f["risk"] == "low"
    assert "admission_legal_basis" in src["independent_fields"]["www.kmk.org"]


def test_config_has_legal_rule_words_for_both_admission_fields():
    ff = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    words = ff["rules"]["legal_rule_words_by_field"]
    assert words["admission_ohne_abitur"] and words["admission_abitur"]


@pytest.fixture
def admission_dir(tmp_path):
    d = tmp_path / "sources"
    write_snapshot(d, "https://www.iu.de/zulassung/", page(
        "<p>Zulassung mit Meisterbrief möglich</p>"
        "<p>Der Meistertitel ersetzt die Hochschulreife</p>"
        "<p>Die Fachhochschulreife ist der Hochschulzugangsberechtigung gleichgestellt</p>"),
        NOW, 1, {"role": "iu_wide"})
    return d


def _admission(raw, d, fields):
    return validate_fact(raw, fields, d, CFG, programme="x")


def test_known_good_iu_admission_route_passes(admission_dir, fields):
    raw = {"field": "admission_ohne_abitur", "value": "Zulassung mit Meisterbrief möglich",
           "quote": "Zulassung mit Meisterbrief möglich",
           "source_id": "src_iu-de_zulassung", "model": None}
    fact, problems = _admission(raw, admission_dir, fields)
    assert problems == [] and fact["field"] == "admission_ohne_abitur"


@pytest.mark.parametrize("name", ["RAW", "RAW_ABITUR"])
def test_plant_legal_rule_in_iu_admission_value_is_rejected(admission_dir, fields, name):
    """PLANT: the general legal rule stated as an IU admission fact."""
    raw = planted("fact_admission_legal_rule")[name]
    fact, problems = _admission(raw, admission_dir, fields)
    assert fact is None
    assert any(p.startswith("external claim:") for p in problems), problems


# ---- E: independent_checked and gap reasons ----

@pytest.fixture
def checked_dir(tmp_path):
    p = planted("fact_independent_no_matching_statement")
    d = tmp_path / "sources"
    write_snapshot(d, p["URL"], page(p["BODY"]), NOW, 2,
                   {"role": "independent", "for_programme": None})
    write_snapshot(d, "https://akkreditierungsrat.de/register/other/",
                   page("<p>Anderes Programm</p>"), NOW, 2,
                   {"role": "independent", "for_programme": "other"})
    write_snapshot(d, "https://www.kmk.org/lehrer/", page("<p>Lehrer</p>"), NOW, 2,
                   {"role": "independent", "for_programme": "x"})
    return d


SID = "src_akkreditierungsrat-de_ueber-uns"


def _gap(doc, key):
    return {g["field"]: g for g in doc["gaps"]}[key]


def test_independent_checked_lists_matching_snapshots_only(checked_dir, fields):
    doc = build_fact_file("x", [], fields, checked_dir, CFG)
    checked = doc["independent_checked"]
    assert checked["accreditation"] == [SID]          # not the 'other' programme's page
    assert not any(SID in v for k, v in checked.items() if k != "accreditation")
    assert "src_kmk-org_lehrer" in checked["next_degree"]
    assert "src_kmk-org_lehrer" not in checked.get("accreditation", [])


def test_plant_checked_source_without_statement_stays_a_gap(checked_dir, fields):
    """PLANT: a listed source that says nothing -> gap that names the source, never a fact."""
    doc = build_fact_file("x", [], fields, checked_dir, CFG)
    assert "accreditation" not in {f["field"] for f in doc["facts"]}
    reason = _gap(doc, "accreditation")["reason"]
    assert "checked" in reason and SID in reason and "no matching statement" in reason


def test_gap_reason_helper_and_auto_decide_agree(checked_dir, fields):
    doc = build_fact_file("x", [], fields, checked_dir, CFG)
    doc, decisions = auto_decide(doc, fields, checked_dir, "B.A.", ["accreditation"])
    reason = _gap(doc, "accreditation")["reason"]
    assert "checked" in reason and SID in reason
    gap_dec = [d for d in decisions if d["subject"] == "field:accreditation"
               and d["action"] == "gap"]
    assert gap_dec and SID in gap_dec[0]["reason"]


def test_gap_without_any_independent_source_keeps_old_reason(tmp_path, fields):
    (tmp_path / "s").mkdir()
    doc = build_fact_file("x", [], fields, tmp_path / "s", CFG)
    assert doc["independent_checked"].get("accreditation", []) == []
    reason = _gap(doc, "accreditation")["reason"]
    assert "checked" not in reason.replace("no independent official source checked", "")
    assert "no independent official source checked" in reason
    assert "listed but not fetched yet" in reason      # CFG lists akkreditierungsrat.de for it


def test_known_good_accepted_accreditation_is_not_a_gap(tmp_path, fields):
    d = tmp_path / "sources"
    write_snapshot(d, "https://akkreditierungsrat.de/register/x/",
                   page("<p>Der Studiengang der IU ist akkreditiert bis 2030.</p>"), NOW, 2,
                   {"role": "independent", "for_programme": "x"})
    raw = {"field": "accreditation", "value": "IU akkreditiert bis 2030",
           "quote": "der IU ist akkreditiert bis 2030",
           "source_id": "src_akkreditierungsrat-de_register_x", "model": None}
    doc = build_fact_file("x", [raw], fields, d, CFG)
    assert "accreditation" in {f["field"] for f in doc["facts"]}
    assert "accreditation" not in {g["field"] for g in doc["gaps"]}

"""Institution check (2026-12-02): a fact about IU's recognition/accreditation must name IU in
its quote. A press release about three universities must not back a fact about ours.

Written BEFORE the code (test-first). No network. The tests marked "PLANT:" must fail if the
check is missing; the config test pins the new keys in config/fact_fields.yaml.
"""
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.facts import institution_problems, load_fields, validate_fact
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors"
TODAY = "2026-12-02"
CFG = {
    "tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["www.wissenschaftsrat.de"]}},
    "blocked": {"domains": ["blog.example"]},
    "independent_fields": {"www.wissenschaftsrat.de": ["accreditation"]},
}


def _with_publishers(c):
    """Fact record (Phase B): every tier-2 host names a publisher and licence."""
    c["publishers"] = {h: {"publisher": f"Herausgeber {h}", "licence": "Zitat mit Quellenangabe"}
                       for h in (c.get("tiers", {}).get(2, {}).get("domains") or [])}
    return c


_with_publishers(CFG)
GOOD_QUOTE = "Die IUBH Internationale Hochschule, Erfurt, wurde 2024 für fünf Jahre reakkreditiert."
PLANT = runpy.run_path(str(PLANTED / "fact_other_institution.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


@pytest.fixture
def sources_dir(tmp_path):
    d = tmp_path / "sources"
    write_snapshot(d, PLANT["URL"],
                   page(f"<p>{PLANT['QUOTE']}</p><p>{GOOD_QUOTE}</p>"
                        "<p>Die Provadis Hochschule wird akkreditiert.</p>"),
                   "2026-12-02T10:00:00Z", 2, {"programme": None})
    return d


@pytest.fixture
def fields():
    return load_fields()


def field_of(fields, key):
    return {f["key"]: f for f in fields}[key]


def test_plant_other_institution_is_rejected(sources_dir, fields):
    fact, problems = validate_fact(PLANT["RAW"], fields, sources_dir, CFG, today=TODAY)
    assert fact is None
    assert any(p.startswith("institution:") for p in problems), problems


def test_known_good_iubh_quote_passes(sources_dir, fields):
    raw = {"field": "accreditation", "value": "IUBH reakkreditiert 2024", "quote": GOOD_QUOTE,
           "source_id": PLANT["RAW"]["source_id"], "model": None}
    fact, problems = validate_fact(raw, fields, sources_dir, CFG, today=TODAY)
    assert problems == [] and fact is not None


def test_plant_unit_other_institution_has_problem(fields):
    out = institution_problems(field_of(fields, "accreditation"), PLANT["QUOTE"])
    assert out and out[0].startswith("institution:")


def test_field_without_about_institution_has_no_problem(fields):
    assert institution_problems(field_of(fields, "price"), PLANT["QUOTE"]) == []


def test_iubh_counts_as_iu_name(fields):
    assert institution_problems(field_of(fields, "accreditation"), GOOD_QUOTE) == []
    assert institution_problems(field_of(fields, "accreditation"),
                                "Die IU wurde 2024 reakkreditiert und geprüft.") == []


def test_iux_is_not_a_whole_word(fields):
    assert institution_problems(field_of(fields, "accreditation"),
                                "Die IUx Hochschule wurde 2024 reakkreditiert.")


def test_config_has_institution_names_and_about_flags(fields):
    cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    assert cfg["institution_names"], "institution_names missing or empty"
    assert "IU" in cfg["institution_names"]
    for key in ("accreditation", "state_recognition"):
        assert field_of(fields, key).get("about") == "institution", key

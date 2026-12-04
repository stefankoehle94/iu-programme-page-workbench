"""Phase 4 build inputs: config, usable facts, gaps, writer input, prompts (pipeline/build/inputs.py).

Written before the code. No network, no model calls. Fixtures: tests/planted_errors/build/fixtures.py.
Assumed shape of writer_input(): {"sections": [{"key": ..., "facts": [{id, field, model, value, quote}]}]}
(extra keys allowed).
"""
import json
import shutil
from pathlib import Path

import pytest

from pipeline.build.inputs import load_build_config, page_gaps, usable_facts, writer_input
from tests.planted_errors.build import fixtures as fx

ROOT = Path(__file__).resolve().parent.parent
SECTION_KEYS = ["hero", "why", "why_iu", "models", "cost_time", "admission", "content", "recognition",
                "lead", "faq", "contact"]   # overview basics, the user 2026-12-04


@pytest.fixture
def cfg():
    """The fixture facts were written for the legacy sections (fixtures.legacy_cfg)."""
    return fx.legacy_build_cfg()


@pytest.fixture
def usable(cfg):
    return usable_facts(fx.fact_doc(), fx.ALLOWED)


# ---------- load_build_config ----------

def test_config_default_path_has_sections_in_order():
    assert [s["key"] for s in load_build_config()["sections"]] == SECTION_KEYS


def test_config_has_cta_statuses_and_weights(cfg):
    assert cfg["cta"]["label"] == "Studienplatz sichern"          # the user, 2026-12-03
    assert set(cfg["allowed_statuses"]) == fx.ALLOWED
    assert sum(cfg["quality_weights"].values()) == pytest.approx(1.0)


def test_config_reads_a_given_path(tmp_path):
    copy = tmp_path / "build.yaml"
    shutil.copy(ROOT / "config" / "build.yaml", copy)
    text = copy.read_text(encoding="utf-8").replace('label: "Studienplatz sichern"', 'label: "Testlabel"')
    copy.write_text(text, encoding="utf-8")
    assert load_build_config(copy)["cta"]["label"] == "Testlabel"


# ---------- usable_facts ----------

def test_usable_facts_keeps_only_allowed_statuses(usable):
    assert {f["id"] for f in usable} == {"f_deg", "f_abitur", "f_price_fern", "f_price_dual",
                                         "f_dur", "f_recog", "f_career", "f_blocked"}


@pytest.mark.parametrize("fid", ["f_nc", "f_conflict", "f_rejected"])
def test_usable_facts_drops_needs_review_conflict_rejected(usable, fid):
    assert fid not in {f["id"] for f in usable}


def test_usable_facts_returns_fact_dicts_unchanged(usable):
    original = fx.facts_by_id()
    for f in usable:
        assert f == original[f["id"]]


def test_usable_facts_follows_the_allowed_set():
    only_approved = usable_facts(fx.fact_doc(), {"approved"})
    assert "f_price_fern" not in {f["id"] for f in only_approved}      # auto_accepted
    assert usable_facts(fx.fact_doc(), set()) == []


def test_usable_facts_on_empty_or_statusless_doc():
    assert usable_facts({"programme": "testprogramm", "facts": []}, fx.ALLOWED) == []
    doc = {"programme": "testprogramm", "facts": [{"id": "f_x", "field": "price", "value": "1 €"}]}
    assert usable_facts(doc, fx.ALLOWED) == []


# ---------- page_gaps ----------

def gap_keys(gaps):
    return {(g["section"], g["field"]) for g in gaps}


def test_gaps_list_fields_without_usable_fact(cfg, usable):
    gaps = page_gaps(usable, cfg["sections"])
    keys = gap_keys(gaps)
    for expected in [("hero", "study_models"), ("admission", "admission_ohne_abitur"),
                     ("admission", "nc"), ("cost", "funding"), ("cost", "trial_month"),
                     ("time_model", "study_start"), ("time_model", "exam_format"),
                     ("recognition", "ects"), ("career", "next_degree")]:
        assert expected in keys


def test_gaps_skip_fields_that_have_a_usable_fact(cfg, usable):
    keys = gap_keys(page_gaps(usable, cfg["sections"]))
    for covered in [("hero", "degree"), ("recognition", "degree"), ("admission", "admission_abitur"),
                    ("cost", "price"), ("time_model", "duration"),
                    ("recognition", "state_recognition"), ("career", "career_fields")]:
        assert covered not in keys


def test_gaps_ignore_facts_that_are_not_in_the_usable_list(cfg, usable):
    # f_nc exists in the fact file but is needs_review, so "nc" stays a gap.
    assert ("admission", "nc") in gap_keys(page_gaps(usable, cfg["sections"]))


def test_gap_entries_have_field_section_reason(cfg, usable):
    for g in page_gaps(usable, cfg["sections"]):
        assert {"field", "section", "reason"} <= set(g)
        assert isinstance(g["reason"], str) and g["reason"].strip()


def test_gaps_one_entry_per_section_field(cfg, usable):
    gaps = page_gaps(usable, cfg["sections"])
    assert len(gaps) == len(gap_keys(gaps))


def test_gaps_with_no_usable_facts_list_every_field(cfg):
    total = sum(len(s["fields"]) for s in cfg["sections"])
    assert len(page_gaps([], cfg["sections"])) == total


def test_gaps_section_without_fields_has_no_gap(cfg):
    assert all(g["section"] != "next_step" for g in page_gaps([], cfg["sections"]))


def test_one_model_is_enough_to_cover_a_per_model_field(cfg):
    only_fern = [f for f in fx.fact_doc()["facts"] if f["id"] == "f_price_fern"]
    assert ("cost", "price") not in gap_keys(page_gaps(only_fern, cfg["sections"]))


# ---------- writer_input ----------

def section_facts(payload, key):
    sec = next((s for s in payload["sections"] if s["key"] == key), None)
    return sec["facts"] if sec else []


def test_writer_input_gives_each_section_its_usable_facts(cfg, usable):
    payload = writer_input(fx.PROGRAMME, usable, cfg["sections"])
    assert {f["id"] for f in section_facts(payload, "cost")} == {"f_price_fern", "f_price_dual"}
    assert {f["id"] for f in section_facts(payload, "admission")} == {"f_abitur"}
    assert {f["id"] for f in section_facts(payload, "time_model")} == {"f_dur"}
    assert section_facts(payload, "next_step") == []


def test_writer_input_facts_carry_id_field_model_quote_not_value(cfg, usable):
    # the quote is the only evidence; the value can say more than the quote (2026-12-02)
    payload = writer_input(fx.PROGRAMME, usable, cfg["sections"])
    original = fx.facts_by_id()
    for f in section_facts(payload, "cost"):
        for key in ("id", "field", "model", "quote"):
            assert f[key] == original[f["id"]][key]
        assert "value" not in f


@pytest.mark.parametrize("fid", ["f_nc", "f_conflict", "f_rejected"])
def test_writer_input_never_contains_other_statuses(cfg, usable, fid):
    text = json.dumps(writer_input(fx.PROGRAMME, usable, cfg["sections"]), ensure_ascii=False)
    assert fid not in text
    assert fx.facts_by_id()[fid]["quote"] not in text


def test_writer_input_names_the_programme(cfg, usable):
    text = json.dumps(writer_input(fx.PROGRAMME, usable, cfg["sections"]), ensure_ascii=False)
    assert "Testprogramm" in text


def test_writer_input_is_json_serialisable_and_does_not_change_its_inputs(cfg, usable):
    before = json.dumps(usable, sort_keys=True)
    json.dumps(writer_input(fx.PROGRAMME, usable, cfg["sections"]))
    assert json.dumps(usable, sort_keys=True) == before


# ---------- prompts ----------

@pytest.mark.parametrize("name, must_mention", [
    ("writer", ["fact_ids", "framing"]),
    ("judge", ["unsupported", "framing_has_claim"]),
    ("reviser", ["fact_ids"]),
])
def test_prompts_are_written_not_todo_stubs(name, must_mention):
    text = (ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8")
    assert "TODO" not in text
    assert len(text.strip()) > 300
    for word in must_mention:
        assert word in text, f"prompts/{name}.md never mentions {word}"

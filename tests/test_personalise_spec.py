"""The variation spec (config/personalisation.yaml): shape, validation, and the CTA-by-stage fix."""
import copy

import pytest

from pipeline.build import request as R
from pipeline.build.inputs import load_build_config
from pipeline.personalise.spec import (MODEL_FIRST_RULES, load_fact_fields, load_spec,
                                       validate_spec)
from pipeline.util import read_yaml
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PT = read_yaml(REPO / "config/page_types.yaml")


def _errors(spec):
    return validate_spec(spec, load_build_config(), load_fact_fields(), PT)


def _spec():
    return copy.deepcopy(load_spec())


def test_shipped_spec_is_valid():
    assert _errors(load_spec()) == []


def test_has_all_six_interests_and_no_school_leaver():
    assert set(load_spec()["interests"]) == {"default", "no_abitur", "working_professional",
                                             "career_changer", "first_degree", "cost"}
    assert "cost" in PT["inputs"]["audience_intent"]


def test_unknown_section_named():
    spec = _spec()
    spec["interests"]["cost"]["move_up"] = "costs"
    assert any("cost: move_up 'costs' is not a section" in e for e in _errors(spec))


def test_unknown_fact_field_named():
    spec = _spec()
    spec["interests"]["cost"]["needs"] = [{"field": "nope"}]
    assert any("'nope' is not a fact field" in e for e in _errors(spec))


def test_unknown_model_rule_named():
    spec = _spec()
    spec["interests"]["cost"]["model_first"] = {"rule": "random"}
    errs = _errors(spec)
    assert any("random" in e and all(r in e for r in MODEL_FIRST_RULES) for e in errs)


def test_unknown_stage_secondary_named():
    spec = _spec()
    spec["stages"]["exploring"]["secondary"] = "ring_me"
    assert any("exploring" in e and "ring_me" in e for e in _errors(spec))


def test_first_degree_needs_master_field():
    assert load_spec()["interests"]["first_degree"]["needs"] == [{"field": "admission_first_degree"}]


def test_test_group_slots_default_first():
    slots = load_spec()["test_slots"]
    assert slots["slot_tool"][0] == "finder" and set(slots["slot_tool"]) == {"finder", "calculator", "boxes"}
    assert slots["lead_form_steps"] == [2, 1]
    assert slots["sticky_bar"] == ["off", "on"]
    assert slots["cta_swap"] == ["standard", "swapped"]


def test_referrer_categories_are_the_five():
    cats = load_spec()["signals"]["referrer_categories"]
    assert set(cats) == {"search", "ai_assistant", "social", "email", "none"}


def test_secondary_by_stage():
    assert PT["page_types"]["overview"]["secondary_by_stage"] == {
        "exploring": "brochure", "comparing": "advisor", "deciding": "none"}


@pytest.mark.parametrize("stage", ["exploring", "comparing", "deciding"])
def test_primary_never_changes(stage):
    req = R.make_request("x", "overview", page_types=PT, journey_stage=stage)
    assert R.next_step(req, PT)["key"] == "secure_place"


def test_stage_secondary_must_agree_with_page_types():
    spec = _spec()
    spec["stages"]["comparing"]["secondary"] = "brochure"
    assert any("stage comparing: secondary 'brochure' differs from page_types "
               "secondary_by_stage 'advisor'" in e for e in _errors(spec))


def test_default_secondary_label_and_href_must_equal_build_cta_secondary():
    cfg = load_build_config()
    pt = copy.deepcopy(PT)
    pt["next_steps"]["brochure"]["label"] = "Broschüre bestellen"
    errs = validate_spec(load_spec(), cfg, load_fact_fields(), pt)
    assert any("exploring" in e and "build.yaml cta.secondary" in e for e in errs)
    pt = copy.deepcopy(PT)
    pt["next_steps"]["brochure"]["href"] = "/brochure"
    assert any("build.yaml cta.secondary" in e
               for e in validate_spec(load_spec(), cfg, load_fact_fields(), pt))
    cfg = {**cfg, "cta": {k: v for k, v in cfg["cta"].items() if k != "secondary"}}
    assert validate_spec(load_spec(), cfg, load_fact_fields(), PT) == []     # not set: nothing to compare


def test_hook_from_fields_must_be_fact_fields():
    spec = _spec()
    spec["interests"]["cost"]["hook"]["from_fields"] = ["price", "nope"]
    assert any("cost: hook field 'nope' is not a fact field" in e for e in _errors(spec))


def test_slot_kind_must_be_known():
    spec = _spec()
    spec["interests"]["cost"]["slot"] = {"kind": "wheel"}
    assert any("cost: slot kind 'wheel' is not one of" in e for e in _errors(spec))


def test_stage_rules_values_must_be_stages():
    spec = _spec()
    spec["signals"]["stage_rules"]["start"]["search"] = "browsing"
    assert any("stage_rules" in e and "'browsing' is not a stage" in e for e in _errors(spec))


def test_interest_must_be_an_allowed_audience_intent():
    spec = _spec()
    spec["interests"]["school_leaver"] = copy.deepcopy(spec["interests"]["cost"])
    assert any("school_leaver" in e and "audience_intent" in e for e in _errors(spec))


def test_test_slots_must_be_non_empty_lists():
    spec = _spec()
    spec["test_slots"]["sticky_bar"] = []
    spec["test_slots"]["cta_swap"] = "standard"
    errs = _errors(spec)
    assert any("test_slots sticky_bar" in e for e in errs)
    assert any("test_slots cta_swap" in e for e in errs)


def test_need_that_is_not_a_mapping_names_the_raw_entry():
    spec = _spec()
    spec["interests"]["cost"]["needs"] = ["price"]
    assert any("cost: needs entry 'price'" in e for e in _errors(spec))


def test_validate_spec_loads_page_types_when_not_given():
    assert validate_spec(load_spec(), load_build_config(), load_fact_fields()) == []


def test_plant_a_step_after_a_stage_with_no_button_is_refused():
    spec = _spec()
    spec["stages"] = {"exploring": {"secondary": "brochure"}, "comparing": {"secondary": "none"},
                      "deciding": {"secondary": "advisor"}}
    assert any("cannot add a button back" in e for e in _errors(spec))


def test_unknown_in_visit_event_is_refused():
    spec = _spec()
    spec["signals"]["stage_rules"]["moves_up"]["scrolled_far"] = "comparing"
    assert any("moves_up" in e and "scrolled_far" in e for e in _errors(spec))


def test_in_visit_move_to_unknown_stage_is_refused():
    spec = _spec()
    spec["signals"]["stage_rules"]["moves_up"]["cost_table_opened"] = "browsing"
    assert any("moves_up" in e and "'browsing' is not a stage" in e for e in _errors(spec))


def test_test_slot_labels_must_name_real_slots_and_arms():
    spec = _spec()
    spec["test_slot_labels"]["sticky_bars"] = {"on": "x"}
    assert any("test_slot_labels" in e and "sticky_bars" in e for e in _errors(spec))
    spec = _spec()
    spec["test_slot_labels"]["sticky_bar"]["onn"] = "typo"
    assert any("test_slot_labels sticky_bar" in e and "onn" in e for e in _errors(spec))
    assert _errors(load_spec()) == []


def test_test_slot_labels_of_the_wrong_shape_give_errors_not_a_crash():
    spec = _spec()
    spec["test_slot_labels"]["sticky_bar"] = "sticky"
    assert any("test_slot_labels sticky_bar" in e for e in _errors(spec))
    spec["test_slot_labels"] = ["sticky_bar"]
    assert any("test_slot_labels" in e for e in _errors(spec))


@pytest.mark.parametrize("url", ["http://www.iu.de/datenschutz/", "https://evil.example/iu.de",
                                 "https://iu.de.evil.example/", "javascript:alert(1)", "", None])
def test_consent_privacy_url_must_be_https_on_iu_de(url):
    spec = _spec()
    spec["consent"] = {"privacy_url": url}
    assert any("consent privacy_url" in e for e in _errors(spec))


def test_consent_privacy_url_shipped_value_is_valid():
    assert load_spec()["consent"]["privacy_url"] == "https://www.iu.de/datenschutz/"
    assert _errors(_spec()) == []

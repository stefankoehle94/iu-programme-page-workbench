"""Study models only (the user 2026-12-02): pages = overview, each study model, sea_landing.
Variants (e.g. fernstudium/180-ects-de) are NOT pages; they show on their study-model page with
their own scoped facts. Variant pages stay config-switchable via page_types.yaml `layer_pages`.
Tests first: layer_pages, facts_for_scope(children=), adapt() children handling and the
per-variant consistency grouping do not exist yet. Offline.

Assumptions: missing `layer_pages` key means [study_model] (safe default). Plants live in
tests/planted_errors/layer_pages_switch/. NOTE: this intentionally supersedes
tests/test_build_request.py::test_adapt_filters_facts_to_the_layer_scope, which asserts that a
child variant fact is dropped from a study-model page; with the real config that is no longer
true. That test (not edited here) must be updated by its owner.
"""
import copy
import importlib

import pytest

from pipeline.build.inputs import load_build_config
from pipeline.build.request import facts_for_scope, load_page_types, make_request, requests_for
from pipeline.compare import score_page
from tests.planted_errors.build import fixtures_compare as fc


def plant(name):
    return importlib.import_module(f"tests.planted_errors.layer_pages_switch.{name}")


def adapt(*a, **kw):
    from pipeline.build.request import adapt as _adapt
    return _adapt(*a, **kw)


def ids(facts):
    return [f["id"] for f in facts]


@pytest.fixture(scope="module")
def pt0():
    return load_page_types()


@pytest.fixture(scope="module")
def cfg0():
    return load_build_config()


@pytest.fixture(scope="module")
def pt_sm(pt0):
    """Study models only + sea_landing: the old default, now a copy of the real config
    (the real config builds study models AND variants since the page tree, 2026-12-02)."""
    return {**copy.deepcopy(pt0), "layer_pages": ["study_model"], "extra_pages": ["sea_landing"]}


# ---------- 1. layer_pages and requests_for ----------

def test_real_config_generates_pages_for_study_models_and_variants(pt0):
    # changed 2026-12-02 (page tree): was == ["study_model"]
    assert pt0.get("layer_pages") == ["study_model", "variant"]
    assert pt0.get("extra_pages") == []


def test_plant_variant_layers_make_no_request_with_study_models_only(pt_sm):
    layers = plant("variant_request_without_switch").LAYERS
    reqs = requests_for("testprogramm", layers, pt_sm)
    assert [r["page_type"] for r in reqs] == ["overview", "study_model", "study_model", "sea_landing"]
    assert [r["scope"] for r in reqs] == ["", "fernstudium", "duales-studium", ""]


def test_switch_on_brings_variant_requests_back(pt0):
    pt = copy.deepcopy(pt0)
    pt["layer_pages"] = ["study_model", "variant"]
    pt["extra_pages"] = ["sea_landing"]
    reqs = requests_for("testprogramm", plant("variant_request_without_switch").LAYERS, pt)
    assert [r["scope"] for r in reqs if r["page_type"] == "variant"] == \
        ["fernstudium/180-ects-de", "duales-studium/dms"]
    assert reqs[0]["page_type"] == "overview" and reqs[-1]["page_type"] == "sea_landing"


def test_missing_layer_pages_key_defaults_to_study_model_only(pt0):
    pt = copy.deepcopy(pt0)
    pt.pop("layer_pages", None)
    reqs = requests_for("testprogramm", plant("variant_request_without_switch").LAYERS, pt)
    assert "variant" not in [r["page_type"] for r in reqs]
    assert [r["page_type"] for r in reqs].count("study_model") == 2


def test_no_layers_gives_overview_and_sea_landing_only_when_extra_pages_says_so(pt0, pt_sm):
    # changed 2026-12-02: the real config has extra_pages [] so no sea_landing request
    assert [r["page_type"] for r in requests_for("x", None, pt0)] == ["overview"]
    assert [r["page_type"] for r in requests_for("x", None, pt_sm)] == ["overview", "sea_landing"]


# ---------- 2. facts_for_scope(children=) ----------

def test_children_false_is_todays_behaviour():
    facts = plant("sibling_model_variant_fact").FACTS
    assert ids(facts_for_scope(facts, "fernstudium", "Fernstudium")) == ["f_general", "f_fern"]
    assert ids(facts_for_scope(facts, "fernstudium", "Fernstudium", children=False)) == \
        ids(facts_for_scope(facts, "fernstudium", "Fernstudium"))


def test_children_true_adds_own_variant_facts():
    facts = plant("sibling_model_variant_fact").FACTS
    got = ids(facts_for_scope(facts, "fernstudium", "Fernstudium", children=True))
    assert got == ["f_general", "f_fern", "f_fern_v"]


def test_plant_sibling_models_variant_fact_is_never_a_child():
    p = plant("sibling_model_variant_fact")
    got = ids(facts_for_scope(p.FACTS, "fernstudium", "Fernstudium", children=True))
    assert p.LEAK not in got and "f_dual" not in got


def test_plant_prefix_lookalike_scope_is_not_a_child():
    p = plant("prefix_lookalike_scope")
    got = ids(facts_for_scope(p.FACTS, "fernstudium", "Fernstudium", children=True))
    assert got == ["f_fern", "f_child"] and p.LEAK not in got


def test_children_true_on_the_overview_keeps_everything():
    facts = plant("sibling_model_variant_fact").FACTS
    assert facts_for_scope(facts, "", children=True) == facts


# ---------- 3. adapt() follows the switch ----------

def _doc(facts):
    return {"programme": "testprogramm", "facts": copy.deepcopy(facts), "gaps": ["kept"]}


def _fern_req(pt):
    return make_request("testprogramm", "study_model", scope="fernstudium", page_types=pt,
                        model="Fernstudium")


def test_study_model_page_holds_own_parent_and_child_variant_facts(pt_sm, cfg0):
    p = plant("sibling_model_variant_fact")
    _, doc, _ = adapt(_fern_req(pt_sm), cfg0, _doc(p.FACTS), pt_sm)
    assert ids(doc["facts"]) == ["f_general", "f_fern", "f_fern_v"]
    assert doc["gaps"] == ["kept"]


def test_plant_sibling_variant_fact_never_in_the_study_model_doc(pt0, cfg0):
    p = plant("sibling_model_variant_fact")
    for layer_pages in (["study_model"], ["study_model", "variant"]):
        pt = copy.deepcopy(pt0)
        pt["layer_pages"] = layer_pages
        _, doc, _ = adapt(_fern_req(pt), cfg0, _doc(p.FACTS), pt)
        assert p.LEAK not in ids(doc["facts"]) and "f_dual" not in ids(doc["facts"])


def test_variant_pages_on_means_children_off(pt0, cfg0):
    p = plant("sibling_model_variant_fact")
    pt = copy.deepcopy(pt0)
    pt["layer_pages"] = ["study_model", "variant"]
    _, doc, _ = adapt(_fern_req(pt), cfg0, _doc(p.FACTS), pt)
    assert ids(doc["facts"]) == ["f_general", "f_fern"]          # f_fern_v lives on its own page


def test_missing_layer_pages_key_adapt_treats_variants_as_children(pt0, cfg0):
    p = plant("sibling_model_variant_fact")
    pt = copy.deepcopy(pt0)
    pt.pop("layer_pages", None)
    _, doc, _ = adapt(_fern_req(pt), cfg0, _doc(p.FACTS), pt)
    assert "f_fern_v" in ids(doc["facts"])


def test_variant_page_request_still_gets_only_its_own_scope(pt0, cfg0):
    p = plant("sibling_model_variant_fact")
    pt = copy.deepcopy(pt0)
    pt["layer_pages"] = ["study_model", "variant"]
    req = make_request("testprogramm", "variant", scope="fernstudium/180-ects-de",
                       page_types=pt, model="Fernstudium")
    _, doc, _ = adapt(req, cfg0, _doc(p.FACTS), pt)
    assert ids(doc["facts"]) == ["f_general", "f_fern", "f_fern_v"]


def test_overview_adapt_unchanged(pt0, cfg0):
    p = plant("sibling_model_variant_fact")
    _, doc, _ = adapt(make_request("testprogramm", "overview", page_types=pt0), cfg0,
                      _doc(p.FACTS), pt0)
    assert doc["facts"] == p.FACTS


# ---------- 4. consistency groups by variant ----------

def _scored(values):
    """Good page + one paragraph showing the given [(id, value, extra-fact-keys)] tuition facts."""
    doc = fc.good_fact_doc()
    for fid, value, extra in values:
        doc["facts"].append({"id": fid, "field": "tuition", "value": value, "model": "Fernstudium",
                             "status": "approved", "source_id": doc["facts"][0]["source_id"],
                             "quote": value, "risk": "high", "tier": 1, "programme": "testprogramm",
                             **extra})
    shown = " ".join(v[0] for v in values)
    para = f'<p data-sentence-id="s_x" data-fact-ids="{shown}">Preis.</p>'
    html = fc.good_html().replace("</body>", para + "</body>")
    return score_page(html, fc.rules(), fc.cfg(), report=fc.good_report(), fact_doc=doc)["consistency"]


def test_baseline_good_page_is_consistent():
    assert _scored([])["value"] == 0


def test_two_values_for_different_variants_are_not_a_contradiction():
    p = plant("consistency_same_variant_two_values")
    c = _scored([("t_a", "359 €", p.VARIANT_A), ("t_b", "399 €", p.VARIANT_B)])
    assert c["value"] == 0 and c["detail"]["shown_with_two_values"] == []


def test_two_values_for_different_scopes_without_variant_key_are_not_a_contradiction():
    c = _scored([("t_a", "359 €", {"scope": "fernstudium"}),
                 ("t_b", "399 €", {"scope": "fernstudium/180-ects-de"})])
    assert c["value"] == 0


def test_plant_same_variant_two_values_is_a_contradiction():
    p = plant("consistency_same_variant_two_values")
    c = _scored([("t_a", "359 €", p.VARIANT_A), ("t_b", "399 €", p.VARIANT_A)])
    assert c["value"] == 1 and len(c["detail"]["shown_with_two_values"]) == 1


def test_same_model_no_variant_two_values_still_counts():
    c = _scored([("t_a", "359 €", {}), ("t_b", "399 €", {})])
    assert c["value"] == 1

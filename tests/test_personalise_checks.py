"""Personalisation Part B2: the variation checks (pipeline/personalise/checks.py), written first.
Planted errors: tests/planted_errors/personalise/. Fixtures only, no live data/."""
import copy
import json
from pathlib import Path

import pytest

from pipeline.build.gates import status
from pipeline.build.render import render
from pipeline.build.request import load_page_types
from pipeline.personalise import variants as V
from pipeline.personalise.resolve import reachable_views, resolve
from pipeline.personalise.spec import load_spec
from pipeline.personalise.view_checks import run_view_gates
from pipeline.util import read_yaml
from tests.planted_errors.build import fixtures as fx
from tests.test_personalise_view_checks import with_variants

HERE = Path(__file__).parent
FIX = HERE / "fixtures" / "personalise"
PLANT = HERE / "planted_errors" / "personalise"
ROOT = HERE.parent
BUILD_CFG = read_yaml(ROOT / "config" / "build.yaml")
RULES = read_yaml(ROOT / "config" / "text_rules.yaml")
SPEC = load_spec()
BROCHURE = BUILD_CFG["cta"]["secondary"]["label"]
PRIMARY = "Studienplatz sichern"
HOOKS = {i: f"Hook {i}" for i in ("default", "no_abitur", "working_professional",
                                  "career_changer", "first_degree", "cost")}


def plant(name):
    return json.loads((PLANT / f"{name}.json").read_text(encoding="utf-8"))


def _sent(sid, fid):
    return {"id": sid, "text": "x", "type": "fact", "fact_ids": [fid]}


def facts():
    return {f["id"]: f for f in json.loads((FIX / "facts.json").read_text())}


def make_page():
    keys = ("hero", "why", "why_iu", "models", "cost_time", "admission", "content",
            "recognition", "lead", "faq", "contact")
    cited = {"hero": "deg", "cost_time": "p_fv", "admission": "ohne", "recognition": "deg"}
    p = {"hero": {"hook": {"text": "Hook default"}},
         "sections": [{"key": k, "text": k,
                       "sentences": [_sent(f"s_{k}", cited[k])] if k in cited else []} for k in keys],
         "model_cards": [{"model": "Duales Studium"}, {"model": "Fernstudium"}],
         "interactive": {"kind": "finder", "questions": []},
         "cta": {"label": PRIMARY, "href": "#", "places": ["hero", "contact"],
                 "secondary": {"label": BROCHURE, "href": "#brochure", "places": ["hero"]}}}
    p["variants"] = V.build_variants(p, list(facts().values()), SPEC, BUILD_CFG, HOOKS,
                                     load_page_types())
    return p


@pytest.fixture
def page():
    return make_page()


# ---------- same_facts_every_view ----------

def all_views(page):
    return {(i, s): resolve(page, i, s) for i, s in reachable_views(page)}


def test_good_views_have_same_facts(page):
    from pipeline.personalise.checks import check_same_facts_every_view
    views = all_views(page)
    res = check_same_facts_every_view(views[("default", "exploring")], views)
    assert status(res) == "pass" and res.kind == "gate" and res.name == "same_facts_every_view"
    assert len(views) > 3                       # sanity: interests really were compared


def test_rule_drops_recognition_fails(page):
    from pipeline.personalise.checks import check_same_facts_every_view
    p = plant("rule_drops_recognition")
    views = all_views(page)
    key = (p["interest"], p["stage"])
    views[key]["sections"] = [s for s in views[key]["sections"] if s["key"] != p["drop_section"]]
    res = check_same_facts_every_view(views[("default", "exploring")], views)
    assert status(res) == "fail"
    assert any(p["expect"] in i and p["interest"] in i for i in res.issues)


def test_dropped_fact_id_in_a_section_fails(page):
    from pipeline.personalise.checks import check_same_facts_every_view
    views = all_views(page)
    sec = next(s for s in views[("cost", "comparing")]["sections"] if s["key"] == "admission")
    sec["sentences"] = []
    res = check_same_facts_every_view(views[("default", "exploring")], views)
    assert status(res) == "fail" and any("ohne" in i or "admission" in i for i in res.issues)


def test_interactive_tool_facts_are_excluded(page):
    from pipeline.personalise.checks import check_same_facts_every_view
    views = all_views(page)
    views[("cost", "exploring")]["interactive"] = {"kind": "calculator", "rows": [
        {"label": "x", "price": 1, "months": 1, "fact_ids": ["p_ft", "p_fv"]}]}
    default = views[("default", "exploring")]
    default["interactive"] = {"kind": "finder", "questions": [{"fact_ids": ["sm_d"]}]}
    assert status(check_same_facts_every_view(default, views)) == "pass"


def test_same_facts_without_a_default_view_is_not_run():
    from pipeline.personalise.checks import check_same_facts_every_view
    res = check_same_facts_every_view({}, {})
    assert status(res) == "not_run" and res.issues[0].startswith("not run:")


# ---------- variant_spec_fits ----------

def test_good_page_fits_spec(page):
    from pipeline.personalise.checks import check_variant_spec_fits
    assert {"no_abitur", "cost"} <= set(page["variants"]["rules"])     # sanity
    res = check_variant_spec_fits(page, SPEC, facts())
    assert status(res) == "pass" and res.kind == "gate" and res.name == "variant_spec_fits"


def test_move_up_typo_fails(page):
    from pipeline.personalise.checks import check_variant_spec_fits
    p = plant("move_up_typo")
    page["variants"]["rules"][p["interest"]]["move_up"] = p["move_up"]
    res = check_variant_spec_fits(page, SPEC, facts())
    assert status(res) == "fail" and any(p["expect"] in i for i in res.issues)
    page["variants"]["rules"][p["interest"]]["move_up"] = p["good_move_up"]
    assert status(check_variant_spec_fits(page, SPEC, facts())) == "pass"


def test_model_first_unknown_model_fails(page):
    from pipeline.personalise.checks import check_variant_spec_fits
    page["variants"]["rules"]["no_abitur"]["model_first"] = ["Zaubermodell"]
    res = check_variant_spec_fits(page, SPEC, facts())
    assert status(res) == "fail" and any("Zaubermodell" in i for i in res.issues)


def test_fact_removed_after_build(page):
    from pipeline.personalise.checks import check_variant_spec_fits
    p = plant("fact_removed_after_build")
    today = facts()
    today.pop(p["remove_fact_id"])
    res = check_variant_spec_fits(page, SPEC, today)
    assert status(res) == "fail" and p["expect"] in res.issues


def test_skipped_interest_that_is_served_fails(page):
    from pipeline.personalise.checks import check_variant_spec_fits
    page["variants"]["skipped"].append({"interest": "cost", "reason": "fact price missing"})
    res = check_variant_spec_fits(page, SPEC, facts())
    assert status(res) == "fail" and any("cost" in i for i in res.issues)


def test_variant_spec_fits_not_run_without_input(page):
    from pipeline.personalise.checks import check_variant_spec_fits
    for spec, today in ((SPEC, {}), ({}, facts()), (None, facts())):
        res = check_variant_spec_fits(page, spec, today)
        assert status(res) == "not_run" and not res.passed
        assert res.issues[0].startswith("not run:")


def test_variant_spec_fits_default_only_page_passes():
    from pipeline.personalise.checks import check_variant_spec_fits
    p = make_page()
    p["variants"] = V.default_only([], p, HOOKS)
    assert status(check_variant_spec_fits(p, SPEC, facts())) == "pass"


# ---------- primary_cta_label ----------

def primary_html(label):
    return f'<main><a data-cta="primary" href="#">{label}</a>' \
           f'<a data-cta="secondary" href="#">Anderes</a></main>'


def test_standard_primary_label_passes():
    from pipeline.personalise.checks import check_primary_cta_label
    res = check_primary_cta_label(primary_html(PRIMARY), {"cta_swap": "standard"}, BUILD_CFG, RULES)
    assert status(res) == "pass" and res.kind == "gate" and res.name == "primary_cta_label"


def test_brochure_primary_without_arm_fails():
    from pipeline.personalise.checks import check_primary_cta_label
    p = plant("brochure_primary_without_arm")
    for arms in (p["arms"], {}):
        res = check_primary_cta_label(primary_html(p["html_primary_label"]), arms, BUILD_CFG, RULES)
        assert status(res) == "fail" and res.issues


def test_swapped_arm_needs_the_brochure_label():
    from pipeline.personalise.checks import check_primary_cta_label
    p = plant("brochure_primary_without_arm")
    ok = check_primary_cta_label(primary_html(BROCHURE), p["swapped_arms"], BUILD_CFG, RULES)
    assert status(ok) == "pass"
    bad = check_primary_cta_label(primary_html(PRIMARY), p["swapped_arms"], BUILD_CFG, RULES)
    assert status(bad) == "fail"


def test_primary_label_not_run_without_a_primary_or_config():
    from pipeline.personalise.checks import check_primary_cta_label
    none = check_primary_cta_label("<main><a href='#'>x</a></main>", {}, BUILD_CFG, RULES)
    assert status(none) == "not_run" and none.issues[0].startswith("not run:")
    nocfg = check_primary_cta_label(primary_html(PRIMARY), {"cta_swap": "swapped"}, {}, RULES)
    assert status(nocfg) == "not_run"


# ---------- wiring in run_view_gates ----------

NAMES = {"same_facts_every_view", "variant_spec_fits", "primary_cta_label"}
STEPS_BROCHURE = {"label": BROCHURE, "href": "#brochure"}


@pytest.fixture
def env(tmp_path):
    return {"facts": fx.facts_by_id(), "urls": fx.make_sources(tmp_path)}


def gates(page, env, **kw):
    html = render(page, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    return {g.name: g for g in run_view_gates(
        page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **fx.gate_cfg(),
        judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
        keyword_map=fx.keyword_map_primary(), **kw)}


def swap_page():
    p = with_variants(fx.good_page(), arms=False)
    p["cta"]["secondary"]["label"] = BROCHURE
    p["variants"]["slots"]["cta_swap"] = {"group": "test", "alternatives": {
        "default": {"value": "standard"}, "swapped": {"value": "swapped"}}}
    return p


def test_variation_checks_present_for_a_variants_page(env):
    res = gates(swap_page(), env, spec=SPEC)
    assert NAMES <= set(res)
    assert status(res["same_facts_every_view"]) == "pass"
    assert status(res["variant_spec_fits"]) == "pass"
    assert status(res["primary_cta_label"]) == "pass"     # incl. the swapped-arm view


def test_variation_checks_absent_for_a_plain_page(env):
    page = fx.good_page()
    html = render(page, env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    out = run_view_gates(page, html, env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG,
                         **fx.gate_cfg(), judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                         keyword_map=fx.keyword_map_primary())
    assert not NAMES & {g.name for g in out}


def test_wrong_primary_label_fails_in_every_view(env):
    p = swap_page()
    p["cta"]["label"] = "Jetzt bewerben"
    res = gates(p, env, spec=SPEC)["primary_cta_label"]
    assert status(res) == "fail"
    views = ", ".join(f"{i} × {s}" for i in ("default", "cost")
                      for s in ("exploring", "comparing", "deciding"))
    assert res.issues == [f"views {views}: primary button reads „Jetzt bewerben“, "
                          f"need „Studienplatz sichern“"]


def test_variants_page_without_facts_input_is_not_run_never_pass(env):
    html = render(swap_page(), env["facts"], env["urls"], build_cfg=fx.legacy_build_cfg())
    out = {g.name: g for g in run_view_gates(
        swap_page(), html, {}, fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **fx.gate_cfg(),
        judge=fx.judge_ok(swap_page()), glossary=fx.CLEAN_GLOSSARY,
        keyword_map=fx.keyword_map_primary())}
    assert status(out["variant_spec_fits"]) == "not_run"
    assert out["variant_spec_fits"].issues[0].startswith("not run:")


def test_spec_none_loads_the_default_spec(env):
    res = gates(swap_page(), env, spec=None)
    assert status(res["variant_spec_fits"]) == "pass"


def test_default_only_variants_page_gets_only_the_label_check(env):
    p = with_variants(fx.good_page(), interests=("default",), arms=False)
    p["cta"]["label"] = BROCHURE                      # brochure as primary, no swap arm
    res = gates(p, env, spec=SPEC)
    assert status(res["primary_cta_label"]) == "fail"
    assert not {"same_facts_every_view", "variant_spec_fits"} & set(res)


# ---------- the Variations group in the report ----------

def _rows(**st):
    return [{"name": n, "status": s} for n, s in st.items()]


def _group(rows):
    from pipeline.build.loop import group_checks
    cfg = fx.real_build_cfg()
    out = group_checks(rows, cfg["check_groups"], cfg["checks"])
    return next((g for g in out if g["key"] == "variations"), None)


def test_variations_group_passes_when_hidden_members_passed():
    g = _group(_rows(**{n: "pass" for n in NAMES}))
    assert g and g["status"] == "pass"


def test_variations_group_fails_or_not_run_from_its_members():
    assert _group(_rows(same_facts_every_view="pass", variant_spec_fits="pass",
                        primary_cta_label="fail"))["status"] == "fail"
    assert _group(_rows(same_facts_every_view="pass", variant_spec_fits="not_run",
                        primary_cta_label="pass"))["status"] == "not_run"


def test_no_variations_group_on_a_page_without_variants():
    assert _group(_rows(du="pass")) is None


# ---------- final review: a gate that never ran is not hidden ----------

def test_variants_page_without_a_layout_result_is_not_run_and_the_group_follows():
    from pipeline.build.loop import catalogue_rows, group_checks
    cfg = fx.real_build_cfg()
    rows = _rows(**{n: "pass" for n in NAMES if n != "no_layout_shift"})
    cat = {r["name"]: r for r in catalogue_rows(rows, cfg["checks"], True)}
    assert cat["no_layout_shift"]["status"] == "not_run"
    g = next(g for g in group_checks(rows, cfg["check_groups"], cfg["checks"], True)
             if g["key"] == "variations")
    assert g["status"] == "not_run"
    assert not any(r["name"] == "no_layout_shift"
                   for r in catalogue_rows(rows, cfg["checks"], False))          # no variants block: no row


def test_group_status_counts_a_listed_row_the_catalogue_does_not_know():
    from pipeline.build.loop import group_checks
    cat = {"a": {"label": "A", "members": ["a"]}}
    groups = [{"key": "g", "label": "G", "checks": ["a", "raw"]}]
    out = group_checks([{"name": "a", "status": "pass"}, {"name": "raw", "status": "fail"}], groups, cat)
    assert out[0]["status"] == "fail"

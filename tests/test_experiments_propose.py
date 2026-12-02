"""Phase 8: challenger proposal (pipeline/experiments/propose.py): weak spot, reorder,
same-core-facts gate and the page gates on the variant.

Planted errors: tests/planted_errors/experiments/core_*.py (plant(page), EXPECT) and
gate_*.py (GATE, tamper(html)).
"""
import copy
import runpy
from pathlib import Path

import pytest

from pipeline.build.render import render
from pipeline.checks.text import CheckResult, load_rules
from pipeline.experiments.propose import (check_same_core_facts, reorder, run_proposal_gates,
                                          weak_spot)
from tests.planted_errors.build import fixtures as fx

PLANTS = Path(__file__).resolve().parent / "planted_errors" / "experiments"
CORE_PLANTS = sorted(PLANTS.glob("core_*.py"))
GATE_PLANTS = sorted(PLANTS.glob("gate_*.py"))


def keys(page):
    return [s["key"] for s in page["sections"]]


def sec(key, n_sentences=1, table=False):
    return {"key": key, "heading": key,
            "sentences": [{"id": f"{key}-{i}", "text": f"Text {key} {i}.", "type": "fact",
                           "fact_ids": ["f1"]} for i in range(n_sentences)],
            "table": [{"model": "m", "field": "f", "label": "l", "value": "v", "fact_id": "f1"}]
            if table else []}


def mini(order=("hero", "admission", "cost", "career", "next_step"), **special):
    """Small page. special: key -> section dict that replaces the default one."""
    return {"title": "T", "h1": "H", "meta_description": "M", "cta": {"label": "Go", "href": "#"},
            "sections": [special.get(k, sec(k)) for k in order]}


# ---------- weak_spot ----------

MAP = {"budget": "cost", "berufsbegleitend": "career", "ohne-abitur": "admission"}


def rates(**kw):
    return {k: {"views": v[0], "cta_rate": v[1]} for k, v in kw.items()}


def test_weak_spot_picks_the_lowest_cta_rate():
    r = rates(budget=(100, 0.02), berufsbegleitend=(100, 0.05))
    assert weak_spot(r, MAP, mini(), 50)["intent"] == "budget"


def test_weak_spot_result_has_the_agreed_keys():
    result = weak_spot(rates(budget=(100, 0.02)), MAP, mini(), 50)
    assert set(result) == {"intent", "section", "cta_rate", "views", "reason"}


def test_weak_spot_result_carries_section_numbers_and_a_reason():
    result = weak_spot(rates(budget=(100, 0.02)), MAP, mini(), 50)
    assert (result["section"], result["cta_rate"], result["views"]) == ("cost", 0.02, 100)
    assert result["reason"].strip()


def test_weak_spot_ignores_intents_with_too_few_views():
    r = rates(budget=(10, 0.0), berufsbegleitend=(100, 0.05))
    assert weak_spot(r, MAP, mini(), 50)["intent"] == "berufsbegleitend"


def test_weak_spot_exactly_min_views_counts():
    assert weak_spot(rates(budget=(50, 0.02)), MAP, mini(), 50)["intent"] == "budget"


def test_weak_spot_ignores_intents_without_a_mapped_section():
    r = rates(quereinstieg=(100, 0.0), berufsbegleitend=(100, 0.05))
    assert weak_spot(r, MAP, mini(), 50)["intent"] == "berufsbegleitend"


def test_weak_spot_ignores_the_none_intent():
    r = rates(none=(500, 0.0), budget=(100, 0.05))
    assert weak_spot(r, MAP, mini(), 50)["intent"] == "budget"


def test_weak_spot_ignores_a_section_that_is_not_on_the_page():
    r = rates(budget=(100, 0.0), berufsbegleitend=(100, 0.05))
    page = mini(order=("hero", "admission", "career", "next_step"))
    assert weak_spot(r, MAP, page, 50)["intent"] == "berufsbegleitend"


def test_weak_spot_ignores_a_section_without_content():
    r = rates(budget=(100, 0.0), berufsbegleitend=(100, 0.05))
    assert weak_spot(r, MAP, mini(cost=sec("cost", 0)), 50)["intent"] == "berufsbegleitend"


def test_weak_spot_a_section_with_only_a_table_has_content():
    r = rates(budget=(100, 0.0), berufsbegleitend=(100, 0.05))
    page = mini(cost=sec("cost", 0, table=True))
    assert weak_spot(r, MAP, page, 50)["intent"] == "budget"


def test_weak_spot_ignores_a_section_that_is_already_first_after_hero():
    r = rates(budget=(100, 0.0), berufsbegleitend=(100, 0.05))
    page = mini(order=("hero", "cost", "career", "next_step"))
    assert weak_spot(r, MAP, page, 50)["intent"] == "berufsbegleitend"


def test_weak_spot_none_when_the_only_candidate_is_already_first():
    page = mini(order=("hero", "cost", "career", "next_step"))
    assert weak_spot(rates(budget=(100, 0.0)), MAP, page, 50) is None


def test_weak_spot_none_when_nothing_has_enough_views():
    assert weak_spot(rates(budget=(5, 0.0)), MAP, mini(), 50) is None


def test_weak_spot_none_when_there_are_no_intent_rates():
    assert weak_spot({}, MAP, mini(), 50) is None


def test_weak_spot_none_when_the_map_is_empty():
    assert weak_spot(rates(budget=(100, 0.0)), {}, mini(), 50) is None


def test_weak_spot_none_for_an_empty_page():
    assert weak_spot(rates(budget=(100, 0.0)), MAP, {}, 50) is None


def test_weak_spot_does_not_change_its_input():
    page, r = mini(), rates(budget=(100, 0.02))
    before = copy.deepcopy((page, r))
    weak_spot(r, MAP, page, 50)
    assert (page, r) == before


# ---------- reorder ----------

def test_reorder_moves_the_section_directly_after_hero():
    assert keys(reorder(mini(), "career")) == ["hero", "career", "admission", "cost", "next_step"]


def test_reorder_keeps_hero_first_and_next_step_last():
    out = keys(reorder(mini(), "cost"))
    assert out[0] == "hero" and out[-1] == "next_step"


def test_reorder_keeps_the_other_sections_in_their_order():
    assert keys(reorder(mini(), "cost")) == ["hero", "cost", "admission", "career", "next_step"]


def test_reorder_section_that_is_already_first_changes_nothing():
    assert keys(reorder(mini(), "admission")) == keys(mini())


def test_reorder_does_not_change_the_original():
    page = mini()
    before = copy.deepcopy(page)
    reorder(page, "career")
    assert page == before


def test_reorder_returns_a_deep_copy():
    page = mini()
    out = reorder(page, "career")
    out["sections"][1]["sentences"][0]["text"] = "changed"
    assert page["sections"][3]["sentences"][0]["text"] != "changed"


def test_reorder_leaves_all_content_untouched():
    page = mini()
    out = reorder(page, "career")
    by_key = lambda p: {s["key"]: s for s in p["sections"]}
    assert by_key(out) == by_key(page)
    assert all(out[k] == page[k] for k in ("title", "h1", "meta_description", "cta"))


@pytest.mark.parametrize("bad", ["hero", "next_step", "does_not_exist", ""])
def test_reorder_refuses_unknown_hero_and_next_step(bad):
    with pytest.raises(ValueError):
        reorder(mini(), bad)


def test_reorder_works_on_the_real_page():
    page = fx.good_page()
    assert keys(reorder(page, "career"))[:2] == ["hero", "career"]


# ---------- check_same_core_facts ----------

def test_same_core_known_good_identical_page_passes():
    r = check_same_core_facts(fx.good_page(), fx.good_page())
    assert r.passed and r.issues == []


def test_same_core_result_is_a_gate_with_its_name():
    r = check_same_core_facts(fx.good_page(), fx.good_page())
    assert isinstance(r, CheckResult) and (r.name, r.kind) == ("same_core_facts", "gate")


def test_same_core_known_good_reordered_page_passes():
    page = fx.good_page()
    assert check_same_core_facts(page, reorder(page, "career")).passed


def test_same_core_known_good_with_other_fact_id_order_in_a_sentence_passes():
    page = fx.good_page()
    a = fx.edit_sentence(page, "s2", fact_ids=["f_abitur", "f_deg"])
    b = fx.edit_sentence(page, "s2", fact_ids=["f_deg", "f_abitur"])
    assert check_same_core_facts(a, b).passed


def test_same_core_known_good_with_other_table_row_order_passes():
    page = fx.good_page()
    other = copy.deepcopy(page)
    for s in other["sections"]:
        s["table"].reverse()
    assert check_same_core_facts(page, other).passed


@pytest.mark.parametrize("plant", CORE_PLANTS, ids=lambda p: p.stem)
def test_planted_core_change_fails(plant):
    ns = runpy.run_path(str(plant))
    default = fx.good_page()
    r = check_same_core_facts(default, ns["plant"](copy.deepcopy(default)))
    assert not r.passed and r.issues, plant.name


@pytest.mark.parametrize("plant", CORE_PLANTS, ids=lambda p: p.stem)
def test_planted_core_change_names_what_changed(plant):
    ns = runpy.run_path(str(plant))
    default = fx.good_page()
    r = check_same_core_facts(default, ns["plant"](copy.deepcopy(default)))
    text = " | ".join(r.issues).lower()
    assert any(e.lower() in text for e in ns["EXPECT"]), f"{plant.name}: {r.issues}"


@pytest.mark.parametrize("plant", CORE_PLANTS, ids=lambda p: p.stem)
def test_planted_core_change_is_a_real_change(plant):
    ns = runpy.run_path(str(plant))
    assert ns["plant"](copy.deepcopy(fx.good_page())) != fx.good_page()


@pytest.mark.parametrize("plant", CORE_PLANTS, ids=lambda p: p.stem)
def test_planted_core_change_still_fails_when_the_sections_are_also_reordered(plant):
    ns = runpy.run_path(str(plant))
    default = fx.good_page()
    variant = reorder(ns["plant"](copy.deepcopy(default)), "career")
    assert not check_same_core_facts(default, variant).passed


def test_planted_core_files_cover_the_handover_list_and_have_headers():
    names = {p.stem for p in CORE_PLANTS}
    assert {"core_sentence_text_changed", "core_fact_id_added", "core_sentence_dropped",
            "core_table_value_changed", "core_cta_label_changed"} <= names
    for p in CORE_PLANTS + GATE_PLANTS:
        text = p.read_text(encoding="utf-8")
        assert text.startswith("# PLANTS:") and "Must" in text.split("\n\n")[0], p.name


def test_same_core_a_sentence_added_fails():
    default = fx.good_page()
    variant = copy.deepcopy(default)
    variant["sections"][1]["sentences"].append(
        {"id": "s99", "text": "Neuer Satz.", "type": "framing", "fact_ids": []})
    r = check_same_core_facts(default, variant)
    assert not r.passed and any("s99" in i or "Neuer Satz" in i for i in r.issues)


def test_same_core_a_table_row_dropped_fails():
    default = fx.good_page()
    variant = copy.deepcopy(default)
    next(s for s in variant["sections"] if s["table"])["table"].pop()
    assert not check_same_core_facts(default, variant).passed


@pytest.mark.parametrize("empty", [None, {}])
def test_same_core_empty_variant_is_not_run(empty):
    r = check_same_core_facts(fx.good_page(), empty)
    assert not r.passed and r.issues[0].startswith("not run")


@pytest.mark.parametrize("empty", [None, {}])
def test_same_core_empty_default_is_not_run(empty):
    r = check_same_core_facts(empty, fx.good_page())
    assert not r.passed and r.issues[0].startswith("not run")


def test_same_core_both_empty_is_not_run_not_a_pass():
    r = check_same_core_facts({}, {})
    assert not r.passed and r.issues[0].startswith("not run")


# ---------- run_proposal_gates ----------

@pytest.fixture
def env(tmp_path):
    return {"facts": fx.facts_by_id(), "source_urls": fx.make_sources(tmp_path),
            "rules": load_rules()}


def gates(env, default, variant, html=None):
    html = render(variant, env["facts"], env["source_urls"]) if html is None else html
    results = run_proposal_gates(default, variant, html, env["facts"], fx.ALLOWED,
                                 env["source_urls"], fx.SOURCES_CFG, env["rules"])
    return {r.name: r for r in results}


GATE_NAMES = {"same_core_facts", "facts_allowed", "numbers_in_facts", "du", "one_primary_cta",
              "no_pressure"}


def test_proposal_gates_known_good_variant_passes_every_gate(env):
    page = fx.good_page()
    results = gates(env, page, reorder(page, "career"))
    assert {n: r.issues for n, r in results.items() if not r.passed} == {}


def test_proposal_gates_return_the_six_named_gates(env):
    page = fx.good_page()
    assert set(gates(env, page, reorder(page, "career"))) == GATE_NAMES


def test_proposal_gates_are_all_gates(env):
    page = fx.good_page()
    assert all(r.kind == "gate" for r in gates(env, page, reorder(page, "career")).values())


@pytest.mark.parametrize("plant", GATE_PLANTS, ids=lambda p: p.stem)
def test_planted_html_error_fails_its_gate(plant, env):
    ns = runpy.run_path(str(plant))
    page = fx.good_page()
    variant = reorder(page, "career")
    html = ns["tamper"](render(variant, env["facts"], env["source_urls"]))
    assert html != render(variant, env["facts"], env["source_urls"])
    results = gates(env, page, variant, html=html)
    assert not results[ns["GATE"]].passed, plant.name


@pytest.mark.parametrize("plant", GATE_PLANTS, ids=lambda p: p.stem)
def test_planted_html_error_fails_only_its_own_gate(plant, env):
    ns = runpy.run_path(str(plant))
    page = fx.good_page()
    variant = reorder(page, "career")
    html = ns["tamper"](render(variant, env["facts"], env["source_urls"]))
    failed = {n for n, r in gates(env, page, variant, html=html).items() if not r.passed}
    assert failed == {ns["GATE"]}


def test_proposal_gates_pressure_phrase_from_the_rules_fails(env):
    page = fx.good_page()
    variant = reorder(page, "career")
    phrase = env["rules"]["pressure_phrases"][0]
    html = render(variant, env["facts"], env["source_urls"]).replace(
        "</body>", f"<p>{phrase}</p></body>")
    assert not gates(env, page, variant, html=html)["no_pressure"].passed


def test_proposal_gates_catch_a_core_change_in_the_variant(env):
    page = fx.good_page()
    variant = reorder(fx.edit_sentence(page, "s2", text="Du kannst starten."), "career")
    assert not gates(env, page, variant)["same_core_facts"].passed


def test_proposal_gates_catch_a_blocked_fact_cited_by_the_variant(env):
    page = fx.good_page()
    variant = reorder(fx.edit_sentence(page, "s2", fact_ids=["f_conflict"]), "career")
    assert not gates(env, page, variant)["facts_allowed"].passed


def test_proposal_gates_catch_an_invented_number_in_the_variant(env):
    page = fx.good_page()
    variant = reorder(fx.edit_sentence(page, "s2", text="Du startest mit 4711 Kursen."), "career")
    assert not gates(env, page, variant)["numbers_in_facts"].passed


def test_proposal_gates_missing_variant_is_never_all_passing(env):
    page = fx.good_page()
    results = run_proposal_gates(page, None, "", env["facts"], fx.ALLOWED, env["source_urls"],
                                 fx.SOURCES_CFG, env["rules"])
    assert results and not all(r.passed for r in results)
    assert not next(r for r in results if r.name == "same_core_facts").passed


def test_proposal_gates_empty_html_does_not_pass_the_cta_gate(env):
    page = fx.good_page()
    assert not gates(env, page, reorder(page, "career"), html="")["one_primary_cta"].passed


# ---------- code review 2026-12-02: wording and placement must not change ----------

def _with(page, fn):
    out = copy.deepcopy(page)
    fn(out)
    return out


def test_planted_changed_heading_fails_same_core():
    page = fx.good_page()
    variant = _with(reorder(page, "career"),
                    lambda p: p["sections"][1].__setitem__("heading", "Jetzt Karriere sichern!"))
    r = check_same_core_facts(page, variant)
    assert not r.passed and any("heading" in i for i in r.issues)


def test_planted_sentence_moved_to_another_section_fails_same_core():
    page = fx.good_page()

    def move(p):
        a = next(s for s in p["sections"] if s["key"] == "cost")
        b = next(s for s in p["sections"] if s["key"] == "career")
        b["sentences"].append(a["sentences"].pop(0))
    r = check_same_core_facts(page, _with(page, move))
    assert not r.passed


def test_planted_hero_not_first_fails_same_core():
    page = fx.good_page()
    variant = _with(page, lambda p: p["sections"].append(p["sections"].pop(0)))
    assert not check_same_core_facts(page, variant).passed


def test_planted_section_dropped_fails_same_core():
    page = fx.good_page()
    variant = _with(page, lambda p: p["sections"].pop(2))
    assert not check_same_core_facts(page, variant).passed


def test_planted_h1_fact_ids_changed_fails_same_core():
    page = fx.good_page()
    variant = _with(page, lambda p: p.__setitem__("h1_fact_ids", ["f_other"]))
    assert not check_same_core_facts(page, variant).passed

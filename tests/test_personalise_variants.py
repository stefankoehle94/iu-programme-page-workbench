"""Variants block (spec §6.4): built by code from the spec and the usable facts, no model call."""
import json
from pathlib import Path

import pytest

from pipeline.build import blocks as B
from pipeline.personalise import variants as V
from pipeline.build.request import load_page_types
from pipeline.personalise.spec import MODEL_FIRST_RULES, load_spec
from pipeline.util import read_yaml

FIX = Path(__file__).parent / "fixtures" / "personalise"
PAGE_TYPES = load_page_types()
BUILD_CFG = read_yaml(Path(__file__).parents[1] / "config" / "build.yaml")
HOOKS = {i: f"Hook {i}" for i in ("default", "no_abitur", "working_professional",
                                  "career_changer", "first_degree", "cost")}


def facts(drop=()):
    return [f for f in json.loads((FIX / "facts.json").read_text()) if f["field"] not in drop]


def page():
    return {"interactive": {"kind": "finder", "questions": []}}


def build(fs=None, hooks=None):
    return V.build_variants(page(), facts() if fs is None else fs, load_spec(), BUILD_CFG,
                            HOOKS if hooks is None else hooks, PAGE_TYPES)


def test_interest_skipped_when_need_missing():
    v = build(facts(drop=("admission_ohne_abitur",)))
    assert {"interest": "no_abitur", "reason": "fact admission_ohne_abitur missing"} in v["skipped"]
    assert "no_abitur" not in v["slots"]["hero_hook"]["alternatives"]
    assert "no_abitur" not in v["slots"]["slot_tool"]["alternatives"]
    assert "no_abitur" not in v["rules"]


def test_no_interest_met_gives_default_only():
    v = build([{"id": "x", "field": "degree", "value": "B.A.", "model": None}])
    for name in ("hero_hook", "slot_tool"):
        assert list(v["slots"][name]["alternatives"]) == ["default"]
    assert v["rules"] == {}


def test_cost_gets_calculator():
    assert build()["slots"]["slot_tool"]["alternatives"]["cost"]["kind"] == "calculator"


def test_no_abitur_finder_preset():
    alt = build()["slots"]["slot_tool"]["alternatives"]["no_abitur"]
    assert (alt["kind"], alt["preset"]) == ("finder", {"abitur": "nein"})
    assert alt["block"]["preset"] == {"abitur": "nein"}


def test_default_slot_tool_is_the_pages_kind():
    assert build()["slots"]["slot_tool"]["alternatives"]["default"]["kind"] == "finder"


def cards():
    return [{"model": "Duales Studium"}, {"model": "Fernstudium"}]


def test_lowest_price_order():
    # Duales Studium 329, Fernstudium (Teilzeit I) 259: the 259 model comes first
    assert V.model_order("lowest_price", cards(), facts()) == ["Fernstudium", "Duales Studium"]
    assert build()["rules"]["cost"]["model_first"] == ["Fernstudium", "Duales Studium"]


def test_hook_without_text_skips_interest():
    v = build(hooks={k: t for k, t in HOOKS.items() if k != "cost"})
    assert {"interest": "cost", "reason": "no hook written"} in v["skipped"]
    assert "cost" not in v["slots"]["slot_tool"]["alternatives"]


def test_default_hook_may_be_missing():
    v = build(hooks={})
    assert v["slots"]["hero_hook"]["alternatives"] == {"default": {"text": ""}}
    assert v["rules"] == {}


# other facts present, but the one that decides each rule is missing
OTHER = [
    {"id": "d", "field": "duration", "value": "36 Monate", "model": "Fernstudium Vollzeit"},
    {"id": "p1", "field": "price", "value": "399 € mtl.", "model": "Fernstudium Vollzeit"},   # not regular
    {"id": "p2", "field": "price", "value": "329 € mtl.", "model": "Duales Studium",
     "evidence": {"price_kind": "promo"}},
    {"id": "ad", "field": "admission_abitur", "value": "Abitur", "model": "Fernstudium"},
]


@pytest.mark.parametrize("rule", [r for r in MODEL_FIRST_RULES])
def test_rules_keep_order_without_data(rule):
    assert V.model_order(rule, cards(), OTHER) == ["Duales Studium", "Fernstudium"]
    assert V.model_order(rule, cards(), []) == ["Duales Studium", "Fernstudium"]


def test_unknown_rule_keeps_order():
    assert V.model_order("nonsense", cards(), facts()) == ["Duales Studium", "Fernstudium"]


def test_admits_without_abitur_puts_the_admitting_model_first():
    assert V.model_order("admits_without_abitur", cards(), facts())[0] == "Fernstudium"


def test_part_time_first_when_a_teilzeit_variant_exists():
    assert V.model_order("part_time", cards(), facts())[0] == "Fernstudium"


def test_most_flexible_is_the_model_with_most_variants():
    assert V.model_order("most_flexible", cards(), facts())[0] == "Fernstudium"


def test_matches_first_degree_uses_facts_with_a_model():
    fs = facts() + [{"id": "fd", "field": "admission_first_degree", "value": "B.A.",
                     "model": "Duales Studium"}]
    assert V.model_order("matches_first_degree", cards()[::-1], fs)[0] == "Duales Studium"


def test_model_order_is_pure():
    cs, fs = cards(), facts()
    V.model_order("lowest_price", cs, fs)
    assert cs == cards() and fs == facts()


def test_test_slots_present():
    slots = build()["slots"]
    want = {"lead_form_steps": 2, "sticky_bar": "off", "cta_swap": "standard"}
    for name, default in want.items():
        assert slots[name]["group"] == "test"
        assert slots[name]["alternatives"]["default"] == {"value": default}
    assert slots["lead_form_steps"]["alternatives"]["1"] == {"value": 1}


def test_second_cta_by_stage():
    slot = build()["slots"]["second_cta"]
    assert slot["group"] == "stage"
    alts = slot["alternatives"]
    assert {k: alts[k] for k in ("exploring", "comparing", "deciding")} == {
        "exploring": "brochure", "comparing": "advisor", "deciding": "none"}
    assert alts["default"] == "brochure"


def test_steps_hold_label_and_href_without_none():
    steps = build()["steps"]
    nxt = PAGE_TYPES["next_steps"]
    assert steps == {k: {"label": nxt[k]["label"], "href": nxt[k]["href"]}
                     for k in ("brochure", "advisor")}


def test_preset_stored_on_interactive_block():
    block = B.build_interactive("finder", facts(), None, preset={"abitur": "nein"})
    assert block["preset"] == {"abitur": "nein"}
    assert "preset" not in B.build_interactive("finder", facts())


# ---------- a broken spec or an unexpected error never kills the build ----------

def broken_spec():
    spec = load_spec()
    del spec["interests"]["cost"]["slot"]["kind"]
    return spec


def assert_default_only(v):
    for name in ("hero_hook", "slot_tool", "second_cta"):
        assert list(v["slots"][name]["alternatives"]) == ["default"], name
    assert v["rules"] == {}
    assert v["slots"]["lead_form_steps"]["alternatives"]["default"] == {"value": 2}


def test_broken_spec_gives_default_only_block_with_errors():
    v = V.build_variants(page(), facts(), broken_spec(), BUILD_CFG, HOOKS, PAGE_TYPES)
    assert_default_only(v)
    assert any("cost" in e["reason"] and "slot kind" in e["reason"] for e in v["skipped"])


def test_missing_next_step_in_spec_is_reported_not_raised():
    spec = load_spec()
    spec["stages"]["exploring"]["secondary"] = "ghost"
    v = V.build_variants(page(), facts(), spec, BUILD_CFG, HOOKS, PAGE_TYPES)
    assert_default_only(v)
    assert any("ghost" in e["reason"] for e in v["skipped"])


def test_call_site_survives_an_unexpected_exception(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("kaboom")
    monkeypatch.setattr(V, "build_variants", boom)
    v = V.safe_build_variants(page(), facts(), BUILD_CFG, HOOKS)
    assert_default_only(v)
    assert any("kaboom" in e["reason"] for e in v["skipped"])


def test_fallback_keeps_todays_hook_and_secondary_button():
    v = V.build_variants(page(), facts(), broken_spec(), BUILD_CFG, {"default": "X"}, PAGE_TYPES)
    assert v["slots"]["hero_hook"]["alternatives"] == {"default": {"text": "X"}}
    assert v["slots"]["second_cta"]["alternatives"] == {"default": "keep"}
    w = V.safe_build_variants(page(), facts(), BUILD_CFG, {"default": "Y"})
    assert w["slots"]["hero_hook"]["alternatives"]["default"]["text"] == "Y"


def test_every_slot_tool_alternative_and_arm_has_a_block():
    slot = build()["slots"]["slot_tool"]
    assert slot["alternatives"]["cost"]["block"]["kind"] == "calculator"
    assert slot["alternatives"]["default"]["block"]["kind"] == "finder"
    assert set(slot["arm_blocks"]) == {"calculator", "boxes"}      # the fixture has no finder questions
    assert V.default_only([], {"interactive": {"kind": "boxes", "questions": []}}, {}
                          )["slots"]["slot_tool"]["alternatives"]["default"]["block"]["kind"] == "boxes"


def test_no_arm_for_a_tool_with_nothing_to_show():
    v = build()
    assert "finder" not in v["slots"]["slot_tool"]["arm_blocks"]
    assert any("slot_tool arm finder" in e["reason"] and "no finder questions" in e["reason"]
               for e in v["skipped"])
    none = build(facts(drop=("price", "duration")))
    assert "calculator" not in none["slots"]["slot_tool"]["arm_blocks"]
    assert any("slot_tool arm calculator" in e["reason"] for e in none["skipped"])
    assert all(b.get("questions") or b.get("rows") or b["kind"] == "boxes"
               for b in v["slots"]["slot_tool"]["arm_blocks"].values())

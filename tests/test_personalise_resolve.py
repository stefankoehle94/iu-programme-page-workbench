"""Resolve (spec §6.4-6.5, §7a): one view out of a page with a variants block."""
import copy
import json
from pathlib import Path

import pytest

from pipeline.build.request import load_page_types
from pipeline.personalise import variants as V
from pipeline.personalise.place import place
from pipeline.personalise.resolve import reachable_views, resolve
from pipeline.personalise.spec import load_spec
from pipeline.util import read_yaml

FIX = Path(__file__).parent / "fixtures" / "personalise"
BUILD_CFG = read_yaml(Path(__file__).parents[1] / "config" / "build.yaml")
SPEC = load_spec()
HOOKS = {i: f"Hook {i}" for i in ("default", "no_abitur", "working_professional",
                                  "career_changer", "first_degree", "cost")}


@pytest.fixture(scope="module")
def page():
    facts = json.loads((FIX / "facts.json").read_text())
    p = {"hero": {"hook": {"text": "Hook default"}},
         "sections": [{"key": k, "text": k} for k in
                      ("hero", "why", "why_iu", "models", "cost_time", "admission",
                       "content", "recognition", "lead", "faq", "contact")],
         "model_cards": [{"model": "Duales Studium"}, {"model": "Fernstudium"}],
         "interactive": {"kind": "finder", "questions": []},
         "cta": {"label": "Studienplatz sichern", "href": "#", "places": ["hero", "contact"],
                 "secondary": {"label": "Studienbroschüre anfordern", "href": "#brochure",
                               "places": ["hero", "contact"]}}}
    p["variants"] = V.build_variants(p, facts, SPEC, BUILD_CFG, HOOKS, load_page_types())
    return p


def keys(p):
    return [s["key"] for s in p["sections"]]


def test_one_alternative_per_slot(page):
    out = resolve(page, "cost", "comparing")
    assert "variants" not in out and "variants" in page
    assert out["hero"]["hook"]["text"] == "Hook cost"


def test_resolve_is_pure(page):
    before = copy.deepcopy(page)
    resolve(page, "cost", "deciding", {"cta_swap": "swapped"})
    assert page == before


def test_move_up_after_hero(page):
    assert keys(resolve(page, "cost", "exploring"))[:2] == ["hero", "cost_time"]
    assert keys(resolve(page, "no_abitur", "exploring"))[:2] == ["hero", "admission"]


def test_all_sections_kept(page):
    base = set(keys(page))
    for i, s in reachable_views(page):
        out = resolve(page, i, s)
        assert set(keys(out)) == base and len(keys(out)) == len(base)
    assert "lead" in keys(resolve(page, "cost", "deciding"))


def test_default_view_not_personalised(page):
    out = resolve(page, "default", "exploring")
    assert out["view"]["personalised"] is False
    assert keys(out) == keys(page)
    assert out["hero"]["hook"]["text"] == "Hook default"


def test_stage_only_and_arms_not_personalised(page):
    out = resolve(page, "default", "deciding", {"sticky_bar": "on"})
    assert out["view"]["personalised"] is False
    assert resolve(page, "cost", "exploring")["view"]["personalised"] is True


def test_unknown_interest_is_default(page):
    out = resolve(page, "<script>", "exploring")
    assert out["view"]["interest"] == "default"
    p = copy.deepcopy(page)
    del p["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]
    assert resolve(p, "cost", "exploring")["view"]["interest"] == "default"


def test_model_cards_ordered_not_dropped(page):
    out = resolve(page, "cost", "exploring")
    assert [c["model"] for c in out["model_cards"]] == ["Fernstudium", "Duales Studium"]
    p = copy.deepcopy(page)
    p["variants"]["rules"]["cost"]["model_first"] = ["Nope", "Fernstudium"]
    assert [c["model"] for c in resolve(p, "cost", "exploring")["model_cards"]] == \
        ["Fernstudium", "Duales Studium"]


def test_interest_decides_slot_tool(page):
    out = resolve(page, "cost", "exploring")
    assert out["interactive"]["kind"] == "calculator"
    assert resolve(page, "no_abitur", "exploring")["interactive"]["preset"] == {"abitur": "nein"}


def test_arm_beats_interest_slot(page):
    out = resolve(page, "cost", "exploring", {"slot_tool": "boxes"})
    assert out["interactive"]["kind"] == "boxes"
    assert out["view"]["arms"]["slot_tool"] == "boxes"


def test_arm_finder_keeps_interest_preset(page):
    out = resolve(page, "no_abitur", "exploring", {"slot_tool": "finder"})
    assert out["interactive"]["preset"] == {"abitur": "nein"}
    assert resolve(page, "cost", "exploring", {"slot_tool": "finder"})["interactive"]["preset"] == {}


def test_unknown_arm_value_ignored(page):
    out = resolve(page, "default", "exploring",
                  {"sticky_bar": "<b>", "slot_tool": "zzz", "lead_form_steps": "9", "bogus": "x"})
    assert out["view"]["arms"] == {"lead_form_steps": 2, "sticky_bar": "off",
                                   "cta_swap": "standard"}
    assert out["interactive"]["kind"] == "finder"


def test_arm_values_resolved(page):
    arms = resolve(page, "default", "exploring", {"lead_form_steps": "1", "sticky_bar": "on"})["view"]["arms"]
    assert arms["lead_form_steps"] == 1 and arms["sticky_bar"] == "on"


def test_reachable_views_count(page):
    views = reachable_views(page)
    assert len(views) == 3 * len(page["variants"]["slots"]["hero_hook"]["alternatives"])
    assert ("default", "exploring") in views


def test_reachable_views_count_two_interests(page):
    p = copy.deepcopy(page)
    for slot in ("hero_hook", "slot_tool"):
        alts = p["variants"]["slots"][slot]["alternatives"]
        for k in [k for k in alts if k not in ("default", "cost", "no_abitur")]:
            del alts[k]
    assert len(reachable_views(p)) == 9


def test_lead_token_is_deciding(page):
    r = place({"lead_token": "t"}, SPEC, page)
    out = resolve(page, r["interest"], r["stage"])
    assert out["view"]["stage"] == "deciding" and out["cta"]["secondary"] is None
    assert "lead" in keys(out)


def test_secondary_by_stage(page):
    assert resolve(page, "default", "exploring")["cta"]["secondary"]["label"] == \
        page["variants"]["steps"]["brochure"]["label"]
    comparing = resolve(page, "default", "comparing")["cta"]["secondary"]
    assert comparing["label"] == page["variants"]["steps"]["advisor"]["label"]
    assert comparing["places"] == ["hero", "contact"]


def test_secondary_keep_and_missing_step(page):
    p = copy.deepcopy(page)
    p["variants"]["slots"]["second_cta"]["alternatives"]["comparing"] = "keep"
    assert resolve(p, "default", "comparing")["cta"]["secondary"] == page["cta"]["secondary"]
    p["variants"]["slots"]["second_cta"]["alternatives"]["comparing"] = "ghost"
    assert resolve(p, "default", "comparing")["cta"]["secondary"] == page["cta"]["secondary"]


def test_unknown_stage_uses_default_alternative(page):
    out = resolve(page, "default", "weird")
    assert out["cta"]["secondary"]["label"] == page["variants"]["steps"]["brochure"]["label"]


def test_default_only_block_renders_like_today(page):
    p = {k: v for k, v in page.items() if k != "variants"}
    p["variants"] = V.default_only([], p, {"default": "Hook default"})
    for stage in ("exploring", "comparing", "deciding"):
        out = resolve(p, "default", stage)
        assert out["cta"] == page["cta"] and keys(out) == keys(page)
        assert out["model_cards"] == page["model_cards"]


def test_page_without_variants_block(page):
    p = {k: v for k, v in page.items() if k != "variants"}
    out = resolve(p, "cost", "deciding")
    assert out["view"]["interest"] == "default" and out["cta"] == page["cta"]


def test_cta_swap_arm_swaps_roles(page):
    out = resolve(page, "default", "exploring", {"cta_swap": "swapped"})
    brochure = page["variants"]["steps"]["brochure"]
    assert out["cta"]["label"] == brochure["label"]
    assert out["cta"]["secondary"]["label"] == "Studienplatz sichern"
    assert out["view"]["arms"]["cta_swap"] == "swapped"
    std = resolve(page, "default", "exploring", {"cta_swap": "standard"})
    assert std["cta"]["label"] == "Studienplatz sichern"


# ---- fix round 1 ----
def test_cost_interest_gets_calculator_block_with_rows(page):
    assert "rows" not in page["interactive"]
    out = resolve(page, "cost", "exploring")
    assert out["interactive"]["kind"] == "calculator" and out["interactive"]["rows"]
    out["interactive"]["rows"].clear()
    assert resolve(page, "cost", "exploring")["interactive"]["rows"]      # the block is copied


def test_arm_boxes_gets_boxes_block(page):
    out = resolve(page, "cost", "exploring", {"slot_tool": "boxes"})
    assert out["interactive"]["kind"] == "boxes" and "rows" not in out["interactive"]
    # the fixture has no finder questions: no finder arm exists, so the current tool stays
    fin = resolve(page, "cost", "exploring", {"slot_tool": "finder"})
    assert fin["interactive"]["kind"] == "calculator"


def test_default_view_keeps_page_interactive(page):
    assert resolve(page, "default", "exploring")["interactive"] == page["interactive"]


def test_default_only_keeps_current_block(page):
    p = {k: v for k, v in page.items() if k != "variants"}
    p["variants"] = V.default_only([], p, {})
    assert resolve(p, "default", "exploring")["interactive"] == page["interactive"]


def test_swap_at_deciding_keeps_places(page):
    out = resolve(page, "default", "deciding", {"cta_swap": "swapped"})
    assert out["cta"]["secondary"]["label"] == "Studienplatz sichern"
    assert out["cta"]["secondary"]["places"] == page["cta"]["places"]


def test_stage_normalised(page):
    for bad in ("weird", ["x"], {"a": 1}, None, 5):
        out = resolve(page, "default", bad)
        assert out["view"]["stage"] == "exploring"


def test_default_view_of_the_golden_page_equals_today():
    golden = json.loads((Path(__file__).parent / "golden" / "page.json").read_text(encoding="utf-8"))
    out = resolve(golden, "default", "exploring")
    out.pop("view")
    want = {k: v for k, v in golden.items() if k != "variants"}
    assert out == want


def test_fallback_stage_constants_equal_the_spec():
    from pipeline.personalise.resolve import STAGES
    assert STAGES == tuple(SPEC["stages"])
    assert STAGES[0] == SPEC["signals"]["stage_rules"]["start"]["none"]


def test_finder_arm_with_questions_swaps_in_and_copies_the_interest_preset(page):
    # coverage lost in B1 (resolve.py arm_kind == "finder"): a finder arm block WITH questions
    p = copy.deepcopy(page)
    questions = [{"key": "abitur", "label": "Abitur?", "options": ["ja", "nein"]}]
    p["variants"]["slots"]["slot_tool"]["arm_blocks"]["finder"] = {"kind": "finder",
                                                                    "questions": questions}
    out = resolve(p, "no_abitur", "exploring", {"slot_tool": "finder"})
    assert out["interactive"]["questions"] == questions          # the arm's block, not the interest's
    assert out["interactive"]["preset"] == {"abitur": "nein"}    # the interest preset is copied in
    assert out["view"]["arms"]["slot_tool"] == "finder"
    other = resolve(p, "cost", "exploring", {"slot_tool": "finder"})
    assert other["interactive"]["questions"] == questions and other["interactive"]["preset"] == {}
    assert "preset" not in p["variants"]["slots"]["slot_tool"]["arm_blocks"]["finder"]   # input untouched

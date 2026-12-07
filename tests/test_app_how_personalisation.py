"""How it works, section 4 (Task E4): the personalisation picture, journey strip and text are
generated from config/personalisation.yaml and config/page_types.yaml. Behaviour and drift only:
every interest and stage in the spec appears, and a changed spec changes the output."""
import copy
from pathlib import Path

import pytest

from app import loop_view
from pipeline.util import load_yaml
from tests.test_how_view import _run, _text
from tests.test_sixth_programme import root  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SPEC = load_yaml(ROOT / "config" / "personalisation.yaml")
PTYPES = load_yaml(ROOT / "config" / "page_types.yaml")


def test_every_interest_stage_and_signal_in_the_spec_is_in_the_picture():
    dot = loop_view.personalisation_dot(SPEC, PTYPES)
    for name in SPEC["interests"]:
        assert f'"interest:{name}"' in dot
    for name in SPEC["stages"]:
        assert f'"stage:{name}"' in dot
    for cat in SPEC["signals"]["referrer_categories"]:
        assert f'"ref:{cat}"' in dot
    for key in SPEC["signals"]["stage_rules"]["moves_up"]:
        assert f'"move:{key}"' in dot
    assert dot.count('"ad:') >= len(SPEC["ad_keyword_interest"])


def test_a_new_interest_and_stage_change_the_picture_and_the_strip_without_code_changes():
    spec = copy.deepcopy(SPEC)
    spec["interests"]["new_interest_x"] = {"needs": [], "move_up": "faq"}
    spec["stages"]["new_stage_y"] = {"secondary": "apply"}
    spec["signals"]["stage_rules"]["moves_up"]["new_move_z"] = "new_stage_y"
    dot = loop_view.personalisation_dot(spec, PTYPES)
    assert '"interest:new_interest_x"' in dot and '"stage:new_stage_y"' in dot and "new move z" in dot
    assert dot != loop_view.personalisation_dot(SPEC, PTYPES)
    rows = {r["stage"]: r for r in loop_view.journey_rows(spec, PTYPES)}
    assert list(rows) == [*SPEC["stages"], "new_stage_y"]
    assert rows["new_stage_y"]["moves"] == ["new move z"]
    assert rows["new_stage_y"]["secondary"] == PTYPES["next_steps"]["apply"]["label"]
    assert any("new interest x" in t for t in loop_view.personalisation_text(spec, PTYPES))


def test_journey_strip_follows_the_spec_order_and_secondary_buttons():
    rows = loop_view.journey_rows(SPEC, PTYPES)
    assert [r["stage"] for r in rows] == list(SPEC["stages"])
    for r in rows:
        key = SPEC["stages"][r["stage"]]["secondary"]
        want = "no second button" if key == "none" else PTYPES["next_steps"][key]["label"]
        assert r["secondary"] == want
    starts = {k for r in rows for k in r["starts"]}
    assert starts == {k.replace("_", " ") for k in SPEC["signals"]["stage_rules"]["start"]}
    swapped = copy.deepcopy(SPEC)
    swapped["stages"]["exploring"]["secondary"] = "advisor"
    assert loop_view.journey_rows(swapped, PTYPES)[0]["secondary"] == PTYPES["next_steps"]["advisor"]["label"]


def test_text_has_five_parts_and_says_what_never_changes():
    parts = loop_view.personalisation_text(SPEC, PTYPES)
    assert len(parts) == 5
    assert PTYPES["next_steps"]["secure_place"]["label"] in parts[0] and "Never changes" in parts[0]
    for key in SPEC["test_slots"]:
        assert key.replace("_", " ") in parts[4]
    changed = copy.deepcopy(PTYPES)
    changed["next_steps"]["secure_place"]["label"] = "Other label"
    assert "Other label" in loop_view.personalisation_text(SPEC, changed)[0]


def test_data_levels_picture_is_a_chain_of_the_four_levels():
    dot = loop_view.data_levels_dot()
    assert dot.startswith("digraph") and dot.count("->") == len(loop_view.DATA_LEVELS) - 1
    assert all(lv[0] in dot for lv in loop_view.DATA_LEVELS)
    # a level that is not built is drawn dashed; the text counts the built ones
    unbuilt = [lv for lv in loop_view.DATA_LEVELS if not lv[2]]
    assert unbuilt and all(f'"l{loop_view.DATA_LEVELS.index(lv)}" [label=' in dot for lv in unbuilt)
    assert dot.count("dashed") == len(unbuilt)
    built = sum(1 for lv in loop_view.DATA_LEVELS if lv[2])
    assert f"{built} of {len(loop_view.DATA_LEVELS)}" in loop_view.personalisation_text(SPEC, PTYPES)[3]


def test_the_gate_sits_on_the_interest_side_and_the_view_claims_no_approval():
    dot = loop_view.personalisation_dot(SPEC, PTYPES)
    assert all(f'"interest:{i}" -> "gate"' in dot for i in SPEC["interests"])
    assert '"gate" -> "view"' in dot
    assert not any(f'"stage:{st}" -> "gate"' in dot for st in SPEC["stages"])
    view = next(x for x in dot.splitlines() if x.strip().startswith('"view" ['))
    assert "approv" not in view and "winner" not in view
    # link and profile feed interests and stages; the "none" referrer is plainly labelled
    assert all(f'"link" -> "stage:{st}"' in dot and f'"profile" -> "stage:{st}"' in dot for st in SPEC["stages"])
    assert '"ref:none" [label="No referrer' in dot


def test_config_values_are_escaped_in_the_text_and_the_picture():
    spec = copy.deepcopy(SPEC)
    spec["interests"]["a*b"] = {"needs": [], "move_up": "faq"}
    spec["stages"]['q"x'] = {"secondary": "none"}
    parts = loop_view.personalisation_text(spec, PTYPES)
    assert "a\\*b" in parts[0] and "a*b" not in parts[0].replace("a\\*b", "")
    dot = loop_view.personalisation_dot(spec, PTYPES)
    assert '"stage:q\\"x"' in dot


def test_screen_shows_personalisation_after_the_checks_and_before_trust(root):  # noqa: F811
    at = _run(screen="how")
    heads = [h.value for h in at.subheader]
    i3 = next(i for i, h in enumerate(heads) if h.startswith("4"))
    assert heads[i3 - 1].startswith("3") and heads[i3 + 1] == "Why you can trust it"
    assert "Never changes" in _text(at)
    strip = [df.value for df in at.dataframe if "Stage" in df.value.columns]
    assert len(strip) == 1 and list(strip[0]["Stage"]) == list(SPEC["stages"])


def test_missing_spec_parts_do_not_crash_the_pictures():
    assert loop_view.personalisation_dot({}, {}).startswith("digraph")
    assert loop_view.journey_rows({}, {}) == []
    assert len(loop_view.personalisation_text({}, {})) == 5

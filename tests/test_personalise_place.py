"""Placement (spec §6.1): signals to (interest, stage, channel)."""
import json
from pathlib import Path

import pytest

from pipeline.build.request import load_page_types
from pipeline.personalise import variants as V
from pipeline.personalise.place import place, referrer_category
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
    p = {"interactive": {"kind": "finder", "questions": []}}
    p["variants"] = V.build_variants(p, facts, SPEC, BUILD_CFG, HOOKS, load_page_types())
    return p


def test_choice_beats_link(page):
    r = place({"intent": "cost", "choice": "no_abitur"}, SPEC, page)
    assert r["interest"] == "no_abitur"


def test_profile_beats_link_but_not_choice(page):
    s = {"intent": "cost", "profile": {"interest": "career_changer"}}
    assert place(s, SPEC, page)["interest"] == "career_changer"
    assert place({**s, "choice": "no_abitur"}, SPEC, page)["interest"] == "no_abitur"


def test_link_intent_used(page):
    assert place({"intent": "cost"}, SPEC, page)["interest"] == "cost"


def test_ai_referrer_starts_comparing(page):
    r = place({"referrer": "https://chatgpt.com/c/123"}, SPEC, page)
    assert (r["channel"], r["stage"]) == ("ai_assistant", "comparing")


def test_brand_email_is_deciding(page):
    assert place({"ch": "email"}, SPEC, page)["stage"] == "deciding"


def test_no_signals_is_default_exploring(page):
    r = place({}, SPEC, page)
    assert (r["interest"], r["stage"], r["channel"]) == ("default", "exploring", "none")


def test_stage_only_moves_up(page):
    r = place({"referrer": "https://chatgpt.com/", "stage": "exploring"}, SPEC, page)
    assert r["stage"] == "comparing"
    assert place({"stage": "deciding", "ch": "search"}, SPEC, page)["stage"] == "deciding"


def test_lead_token_is_deciding(page):
    assert place({"lead_token": "abc"}, SPEC, page)["stage"] == "deciding"
    assert place({"lead_token": ""}, SPEC, page)["stage"] == "exploring"


@pytest.mark.parametrize("key", ["intent", "stage", "ch", "choice"])
def test_hostile_values_ignored(page, key):
    raw = "<script>alert(1)</script>"
    r = place({key: raw}, SPEC, page)
    assert (r["interest"], r["stage"]) == ("default", "exploring")
    text = " ".join(r["reasons"])
    assert "<" not in text and "script" not in text and "alert" not in text


def test_non_string_values_ignored(page):
    r = place({"intent": ["cost"], "stage": {"a": 1}, "ch": 5, "profile": "x"}, SPEC, page)
    assert (r["interest"], r["stage"]) == ("default", "exploring")


def test_interest_not_on_page_falls_back(page):
    p = json.loads(json.dumps(page))
    del p["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]
    r = place({"intent": "cost"}, SPEC, p)
    assert r["interest"] == "default"
    assert any("not offered" in x for x in r["reasons"])


def test_referrer_query_not_kept(page):
    url = "https://www.google.com/search?q=secretterm&ei=XYZ123#frag"
    r = place({"referrer": url}, SPEC, page)
    blob = json.dumps(r)
    for part in ("secretterm", "XYZ123", "frag", "search?", "www.google.com", "https"):
        assert part not in blob
    assert r["channel"] == "search"


@pytest.mark.parametrize("ref,cat", [
    ("https://www.google.com/search?q=x", "search"),
    ("https://mail.google.com/mail/u/0", "email"),
    ("https://gemini.google.com/app", "ai_assistant"),
    ("https://dropbox.com/x", "none"),
    ("https://x.com/a", "social"),
    ("https://l.instagram.com/?u=1", "social"),
    ("https://evilgoogle.com/", "none"),
    ("https://google.com.evil.example/", "none"),
    ("https://user:pw@claude.ai:8443/chat", "ai_assistant"),
    ("claude.ai/chat", "ai_assistant"),
    ("javascript:alert(1)", "none"),
    ("http://[bad", "none"),
    ("", "none"), (None, "none"), (42, "none"),
])
def test_referrer_category(ref, cat):
    assert referrer_category(ref, SPEC) == cat

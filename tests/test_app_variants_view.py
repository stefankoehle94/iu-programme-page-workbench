"""E1: the personalisation journey map in the page workspace (app/variants_view.py)."""
import copy
import json
import re
from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from app import variants_view as VV
from app.theme import resolve_nav
from pipeline.build.request import load_page_types
from pipeline.checks.text import CheckResult
from pipeline.personalise import variants as V
from pipeline.personalise.resolve import DEFAULT, reachable_views, resolve
from pipeline.personalise.spec import load_spec
from pipeline.util import read_yaml
from tests.test_sixth_programme import SLUG, root  # noqa: F401

REPO = Path(__file__).resolve().parents[1]
FIX = REPO / "tests" / "fixtures" / "personalise"
MAIN = str(REPO / "app" / "main.py")
BUILD_CFG = read_yaml(REPO / "config" / "build.yaml")
SPEC = load_spec()
PAGE_TYPES = load_page_types()
HOOKS = {i: f"Hook {i}" for i in ("default", "no_abitur", "cost", "first_degree")}   # others: skipped


def make_page():
    facts = json.loads((FIX / "facts.json").read_text())
    p = {"hero": {"hook": {"text": "Hook default"}},
         "sections": [{"key": k, "heading": k, "sentences": []} for k in
                      ("hero", "why", "why_iu", "models", "cost_time", "admission",
                       "content", "recognition", "lead", "faq", "contact")],
         "model_cards": [{"model": "Duales Studium"}, {"model": "Fernstudium"}],
         "interactive": {"kind": "finder", "questions": []},
         "cta": {"label": "Studienplatz sichern", "href": "#", "places": ["hero", "contact"],
                 "secondary": {"label": "Studienbroschüre anfordern", "href": "#brochure",
                               "places": ["hero", "contact"]}}}
    p["variants"] = V.build_variants(p, facts, SPEC, BUILD_CFG, HOOKS, PAGE_TYPES)
    return p


@pytest.fixture()
def page():
    return make_page()


def jm(page, spec=SPEC, results=(), **kw):
    return VV.journey_map(page, spec, list(results), page_types=PAGE_TYPES, **kw)


def cells(m):
    return [c for r in m["rows"] for c in r["cells"]]


# ---------- the map ----------

def test_every_reachable_view_is_a_cell_link_not_a_radio(page):
    m = jm(page, slug="musterfach")
    assert {(c["interest"], c["stage"]) for c in cells(m)} == set(reachable_views(page))
    html = VV.map_html(m)
    assert html.count("<a class='wb-jcell") == len(reachable_views(page))
    assert "type='radio'" not in html and "<input" not in html
    assert "href='?screen=workspace&amp;page=musterfach&amp;view=cost.comparing'" in html


def test_columns_are_the_spec_stages_with_their_secondary_button(page):
    m = jm(page)
    assert [s["key"] for s in m["stages"]] == list(SPEC["stages"])
    assert [s["secondary"] for s in m["stages"]] == [
        PAGE_TYPES["next_steps"]["brochure"]["label"], PAGE_TYPES["next_steps"]["advisor"]["label"], None]


def test_rows_follow_config_order_and_skipped_interest_shows_its_reason(page):
    m = jm(page)
    assert [r["interest"] for r in m["rows"]] == list(SPEC["interests"])
    skipped = {s["interest"]: s["reason"] for s in page["variants"]["skipped"] if s["interest"] != "*"}
    assert skipped                                     # the fixture really skips some
    for r in m["rows"]:
        if r["interest"] in skipped:
            assert r["skipped"] == skipped[r["interest"]] and not r["cells"]
            assert skipped[r["interest"]] in VV.map_html(m) and "wb-jskip" in VV.map_html(m)
        else:
            assert r["skipped"] is None and r["cells"]


def test_interest_missing_from_page_and_log_is_a_gap_not_invented(page):
    page["variants"]["skipped"] = []                  # nothing logged for the unbuilt interests
    m = jm(page)
    row = next(r for r in m["rows"] if r["interest"] == "working_professional")
    assert "no reason was logged" in row["skipped"]


def test_row_header_lists_the_entry_conditions_from_config(page):
    row = {r["interest"]: r for r in jm(page)["rows"]}
    assert row["cost"]["entry"]["intent"] == "?intent=cost"
    assert row["cost"]["entry"]["ads"] == ["topic cost"]
    assert row["no_abitur"]["entry"]["ads"] == ["topic admission + „ohne abitur“"]
    assert row["default"]["entry"]["intent"] is None


def test_selected_cell_is_marked_and_arm_kept_in_links(page):
    m = jm(page, slug="x", selected=("cost", "comparing"), arms={"cta_swap": "swapped"})
    on = [c for c in cells(m) if c["selected"]]
    assert [(c["interest"], c["stage"]) for c in on] == [("cost", "comparing")]
    assert "wb-jon" in VV.map_html(m)
    assert all("arm=cta_swap=swapped" in c["href"] for c in cells(m))


def test_cell_status_from_the_last_report(page):
    base = jm(page)
    assert {c["status"] for c in cells(base)} == {"not_run"}          # no report: never a pass
    ok = [CheckResult("same_facts_every_view", "gate", True)]
    assert {c["status"] for c in cells(jm(page, results=ok))} == {"pass"}
    bad = [CheckResult("same_facts_every_view", "gate", False,
                       issues=["view cost × deciding: section admission is missing",
                               "views cost × deciding, no_abitur × exploring: x: y"]),
           CheckResult("du", "gate", False, issues=["in all views: Sie found"])]
    by = {(c["interest"], c["stage"]): c for c in cells(jm(page, results=bad))}
    assert by[("cost", "deciding")]["status"] == "fail" and by[("cost", "deciding")]["fails"] == 3
    assert by[("no_abitur", "exploring")]["fails"] == 2
    assert by[("default", "exploring")]["fails"] == 1                  # only the all-views issue
    assert "✗ 3" in VV.map_html(jm(page, results=bad))


def test_results_from_report_reads_the_kept_round():
    rep = {"kept_round": 1, "rounds": [{"gates": [
        {"name": "du", "status": "fail", "issues": ["in all views: x"]},
        {"name": "links", "passed": True, "issues": []}]}, {"gates": []}]}
    res = VV.results_from_report(rep)
    assert [(r["name"], r["status"]) for r in res] == [("du", "fail"), ("links", "pass")]
    assert VV.results_from_report({}) == [] and VV.results_from_report(None) == []


def test_stage_explainer_row_comes_from_the_stage_rules(page):
    m = jm(page)
    text = " ".join(m["explainer"])
    for key in SPEC["signals"]["stage_rules"]["start"]:
        assert key.replace("_", " ") in text


# ---------- drift: the config changes, the map changes ----------

def test_drift_rename_a_stage_and_add_an_ad_keyword_row(page):
    spec = copy.deepcopy(SPEC)
    spec["stages"] = {("weighing" if k == "comparing" else k): v for k, v in spec["stages"].items()}
    spec["ad_keyword_interest"].append({"topic": "time_model", "contains": "fernstudium", "interest": "cost"})
    m = jm(page, spec=spec)
    assert "weighing" in [s["key"] for s in m["stages"]]
    assert "comparing" not in [s["key"] for s in m["stages"]]
    cost = next(r for r in m["rows"] if r["interest"] == "cost")
    assert "topic time_model + „fernstudium“" in cost["entry"]["ads"]
    assert "Fernstudium".lower() in VV.map_html(m).lower()
    # conditions follow too
    c = VV.view_conditions(spec, "cost", "weighing", page_types=PAGE_TYPES)
    assert "weighing" in c["when_stage"] and "time_model" in c["when_interest"]


def test_no_hard_coded_interest_or_stage_lists_in_the_module():
    src = (REPO / "app" / "variants_view.py").read_text()
    for word in list(SPEC["interests"]) + list(SPEC["stages"]):
        if word != "default":
            assert not re.search(rf"[\"']{word}[\"']", src), f"{word} is hard-coded"


# ---------- conditions ----------

def test_view_conditions_text_from_config(page):
    c = VV.view_conditions(SPEC, "cost", "comparing", page=page, page_types=PAGE_TYPES)
    assert "?intent=cost" in c["when_interest"] and "topic cost" in c["when_interest"]
    assert "?stage=comparing" in c["when_stage"] and "ai assistant" in c["when_stage"]
    assert c["changes"]["hook"] == "Hook cost"
    assert "cost_time" in c["changes"]["order"] or "Kosten" in c["changes"]["order"]
    assert "calculator" in c["changes"]["tool"]
    assert PAGE_TYPES["next_steps"]["secure_place"]["label"] in c["changes"]["buttons"]
    assert PAGE_TYPES["next_steps"]["advisor"]["label"] in c["changes"]["buttons"]
    assert c["never_changes"]


def test_conditions_change_when_the_config_changes():
    spec = copy.deepcopy(SPEC)
    spec["interests"]["cost"]["move_up"] = "admission"
    spec["interests"]["cost"]["slot"]["kind"] = "boxes"
    spec["stages"]["comparing"]["secondary"] = "apply"
    c = VV.view_conditions(spec, "cost", "comparing", page_types=PAGE_TYPES)
    assert "admission" in c["changes"]["order"] or "Zulassung" in c["changes"]["order"]
    assert "boxes" in c["changes"]["tool"]
    assert PAGE_TYPES["next_steps"]["apply"]["label"] in c["changes"]["buttons"]


def test_default_view_conditions_say_nothing_changes():
    c = VV.view_conditions(SPEC, DEFAULT, "deciding", page_types=PAGE_TYPES)
    assert "no 2nd button" in c["changes"]["buttons"].lower() or "no secondary" in c["changes"]["buttons"].lower()
    assert c["changes"]["order"].startswith("unchanged")


# ---------- arms and choosing a view ----------

def test_arm_links_list_the_test_arms_of_the_page(page):
    arms = VV.arm_links(page)
    pairs = {(a["slot"], a["arm"]) for a in arms}
    assert ("cta_swap", "swapped") in pairs and ("sticky_bar", "on") in pairs
    assert ("lead_form_steps", "1") in pairs
    assert not any(a["arm"] == "standard" for a in arms)


def test_pick_view_validates_against_reachable_views_and_arms(page):
    assert VV.pick_view(page, "cost.comparing", "cta_swap=swapped") == ("cost", "comparing", {"cta_swap": "swapped"})
    for junk in ("evil.comparing", "cost.nope", "cost", "../x", None, "", "working_professional.exploring"):
        assert VV.pick_view(page, junk, None)[:2] == (DEFAULT, "exploring")
    assert VV.pick_view(page, "cost.comparing", "cta_swap=bogus")[2] == {}
    assert VV.pick_view(page, "cost.comparing", "nope=1")[2] == {}


def test_nav_carries_view_and_arm_when_well_formed_and_drops_junk():
    keys, steps = {"workspace", "how"}, set()
    n = resolve_nav({"screen": "workspace", "page": "x", "view": "cost.comparing",
                     "arm": "cta_swap=swapped"}, keys, steps)
    assert n["view"] == "cost.comparing" and n["arm"] == "cta_swap=swapped"
    n = resolve_nav({"screen": "workspace", "page": "x", "view": "<script>", "arm": "a b"}, keys, steps)
    assert n["view"] is None and n["arm"] is None


# ---------- the preview is exactly resolve() ----------

def test_preview_html_is_exactly_the_resolved_view(page):
    from pipeline.build.render import render
    html = VV.preview_html(page, "cost", "comparing", {"cta_swap": "swapped"})
    assert html == render(resolve(page, "cost", "comparing", {"cta_swap": "swapped"}))
    assert "Hook cost" in html and "Hook cost" not in VV.preview_html(page, DEFAULT, "exploring", {})


def test_try_link_path_uses_the_signals_of_the_view():
    assert VV.try_path("musterfach", "cost", "comparing") == "/p/musterfach/?intent=cost&stage=comparing"
    assert VV.try_path("musterfach", DEFAULT, "exploring") == "/p/musterfach/?stage=exploring"


# ---------- escaping ----------

def test_dynamic_text_is_escaped(page):
    spec = copy.deepcopy(SPEC)
    spec["ad_keyword_interest"][0]["contains"] = "<img src=x onerror=1>"
    page["variants"]["skipped"].append({"interest": "career_changer", "reason": "<b>bad</b>"})
    html = VV.map_html(jm(page, spec=spec))
    assert "<img" not in html and "<b>bad" not in html and "&lt;b&gt;bad" in html


# ---------- the app ----------

def _write_page(root, page):          # noqa: F811
    d = root / "data" / "pages" / SLUG
    (d / "page.json").write_text(json.dumps(page, ensure_ascii=False))


def _run(root, **qp):                 # noqa: F811
    at = AppTest.from_file(MAIN, default_timeout=60)
    for k, v in qp.items():
        at.query_params[k] = v
    at.run()
    assert not at.exception, at.exception
    return at


def _html(at) -> str:
    return "\n".join(h.proto.body for h in at.html)


def test_workspace_shows_the_map_for_a_page_with_variants(root, page):   # noqa: F811
    _write_page(root, page)
    at = _run(root, screen="workspace", page=SLUG)
    body = _html(at)
    assert "<table class='wb-jmap'" in body and "<a class='wb-jcell" in body
    assert not at.sidebar.radio and not at.radio


def test_workspace_without_variants_shows_nothing_new(root, page):   # noqa: F811
    page.pop("variants")
    _write_page(root, page)
    at = _run(root, screen="workspace", page=SLUG)
    assert "<table class='wb-jmap'" not in _html(at)
    # no page.json at all: same
    (root / "data" / "pages" / SLUG / "page.json").unlink()
    assert "<table class='wb-jmap'" not in _html(_run(root, screen="workspace", page=SLUG))


def test_view_param_selects_the_cell_and_junk_falls_back(root, page):   # noqa: F811
    _write_page(root, page)
    body = _html(_run(root, screen="workspace", page=SLUG, view="cost.comparing"))
    assert body.count("wb-jcell wb-jon") == 1
    assert "?intent=cost&amp;stage=comparing</code>" in body            # the try-a-link line
    junk = _html(_run(root, screen="workspace", page=SLUG, view="x.y", arm="zz=1"))
    assert junk.count("wb-jcell wb-jon") == 1 and "?stage=exploring</code>" in junk


def test_a_broken_page_json_does_not_crash_the_workspace(root):   # noqa: F811
    (root / "data" / "pages" / SLUG / "page.json").write_text("{not json")
    at = _run(root, screen="workspace", page=SLUG)
    assert "<table class='wb-jmap'" not in _html(at)


def test_a_variants_block_that_cannot_be_resolved_shows_a_card_not_a_crash(root, page):   # noqa: F811
    page["variants"] = {"slots": {"hero_hook": {"alternatives": {"cost": "not a mapping"}}}}
    _write_page(root, page)
    body = _html(_run(root, screen="workspace", page=SLUG, view="cost.exploring"))
    assert "<table class='wb-jmap'" not in body

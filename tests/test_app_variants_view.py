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


ALL_LABELS = [f"view {i} × {s}" for i, s in reachable_views(make_page())]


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
    ok = [CheckResult("same_facts_every_view", "gate", True, input={"view_labels": ALL_LABELS})]
    assert {c["status"] for c in cells(jm(page, results=ok))} == {"pass"}
    bad = [CheckResult("same_facts_every_view", "gate", False,
                       issues=["view cost × deciding: section admission is missing",
                               "views cost × deciding, no_abitur × exploring: x: y"]),
           CheckResult("du", "gate", False, issues=["in all views: Sie found"])]
    by = {(c["interest"], c["stage"]): c for c in cells(jm(page, results=bad))}
    assert by[("cost", "deciding")]["status"] == "fail" and by[("cost", "deciding")]["fails"] == 2   # checks, not issue lines
    assert by[("no_abitur", "exploring")]["fails"] == 2
    assert by[("default", "exploring")]["fails"] == 1                  # only the all-views issue
    assert "✗ 2" in VV.map_html(jm(page, results=bad))


def test_results_from_report_reads_the_kept_round():
    rep = {"kept_round": 1, "rounds": [{"round": 1, "gates": [
        {"name": "du", "status": "fail", "issues": ["in all views: x"]},
        {"name": "links", "passed": True, "issues": []}]}, {"round": 2, "gates": []}]}
    res = VV.results_from_report(rep)
    assert [(r["name"], r["status"]) for r in res] == [("du", "fail"), ("links", "pass")]
    assert VV.results_from_report({}) == [] and VV.results_from_report(None) == []
    assert VV.results_from_report({"rounds": rep["rounds"]}) == []        # no kept round recorded: none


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
    assert "cost_time" in c["changes"]["order"]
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
    from pipeline.personalise.resolve import with_moves
    assert html == render(with_moves(resolve(page, "cost", "comparing", {"cta_swap": "swapped"}), load_spec()))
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


def _selected(at) -> list[str]:
    return [b.key.replace("pzcsel-", "pzc-") for b in at.button if b.key and b.key.startswith("pzcsel-")]


def test_workspace_shows_the_map_for_a_page_with_variants(root, page):   # noqa: F811
    _write_page(root, page)
    at = _run(root, screen="workspace", page=SLUG)
    body = _html(at)
    cells = [b for b in at.button if b.key and b.key.startswith("pzc")]
    assert len(cells) == len(reachable_views(page))                     # one button per view, no link
    assert "<a class='wb-jcell" not in body and not at.sidebar.radio and not at.radio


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
    assert _selected(_run(root, screen="workspace", page=SLUG, view="cost.comparing")) == ["pzc-cost-comparing"]
    assert "?intent=cost&amp;stage=comparing</code>" in body            # the try-a-link line
    junk_at = _run(root, screen="workspace", page=SLUG, view="x.y", arm="zz=1")
    assert _selected(junk_at) == ["pzc-default-exploring"] and "?stage=exploring</code>" in _html(junk_at)


def test_a_broken_page_json_does_not_crash_the_workspace(root):   # noqa: F811
    (root / "data" / "pages" / SLUG / "page.json").write_text("{not json")
    at = _run(root, screen="workspace", page=SLUG)
    assert "<table class='wb-jmap'" not in _html(at)


def test_a_variants_block_that_cannot_be_resolved_shows_a_card_not_a_crash(root, page):   # noqa: F811
    page["variants"] = {"slots": {"hero_hook": {"alternatives": {"cost": "not a mapping"}}}}
    _write_page(root, page)
    body = _html(_run(root, screen="workspace", page=SLUG, view="cost.exploring"))
    assert "<table class='wb-jmap'" not in body


# ---------- fix round 1 ----------

def _res(name, status, *issues):
    return {"name": name, "status": status, "issues": list(issues), "view_labels": ALL_LABELS}


def test_page_wide_not_run_checks_do_not_grey_the_cells(page):
    """Adapted from the old all-grey rule: 13 checks not run on the whole page (inputs missing)
    go in their own line and a marker; the covered, passing views keep their tick."""
    wide = [_res(f"check_{n}", "not_run", "not run: input missing") for n in range(13)]
    m = jm(page, results=[_res("du", "pass")] + wide)
    assert {c["status"] for c in cells(m)} == {"pass"} and len(m["page_not_run"]) == 13
    html = VV.map_html(m)
    assert "13 checks not run on the whole page" in html
    assert html.count("· page-wide: 13 not run") == len(cells(m)) and "✓ pass" in html


def test_a_not_run_naming_a_view_greys_that_cell_only(page):
    r = _res("links", "not_run", "not run: view cost × deciding could not be built (X)")
    by = {(c["interest"], c["stage"]): c["status"] for c in cells(jm(page, results=[_res("du", "pass"), r]))}
    assert by[("cost", "deciding")] == "not_run" and by[("cost", "comparing")] == "pass"


def test_a_view_no_check_covered_is_not_run_never_a_tick(page):
    r = [{"name": "du", "status": "pass", "issues": [], "view_labels": ["view cost × deciding"]}]
    by = {(c["interest"], c["stage"]): c["status"] for c in cells(jm(page, results=r))}
    assert by[("cost", "deciding")] == "pass" and by[("cost", "comparing")] == "not_run"


def test_a_crashed_view_is_not_run_only_in_its_own_cell(page):
    r = _res("links", "not_run", "not run: view cost × deciding could not be built (KeyError: 'x')")
    by = {(c["interest"], c["stage"]): c["status"] for c in cells(jm(page, results=[_res("du", "pass"), r]))}
    assert by[("cost", "deciding")] == "not_run"
    assert by[("cost", "comparing")] == "pass" and by[("default", "exploring")] == "pass"


def test_spec_fit_issue_counts_on_its_interest_row(page):
    r = _res("variant_spec_fits", "fail", "cost: move_up 'x' is not a section of the page")
    by = {(c["interest"], c["stage"]): c for c in cells(jm(page, results=[r]))}
    assert by[("cost", "exploring")]["status"] == "fail" and by[("cost", "exploring")]["fails"] >= 1
    assert by[("no_abitur", "exploring")]["fails"] == 0 or by[("no_abitur", "exploring")]["status"] == "pass"


def test_page_wide_failures_get_a_line_and_no_all_green(page):
    r = [_res("top_facts", "fail", "Abschluss missing"), _res("keyword_fit", "fail", "too low"), _res("du", "pass")]
    m = jm(page, results=r)
    assert m["page_wide"] == ["top_facts", "keyword_fit"]
    assert "2 page-wide checks failing" in VV.map_html(m)
    assert all(c["status"] == "fail" for c in cells(m))


def test_arm_view_failure_shows_on_its_chip(page):
    r = [_res("one_primary_cta", "fail", "view default × exploring [cta_swap=swapped]: two primaries")]
    m = jm(page, results=r)
    assert m["arm_fails"]["cta_swap=swapped"] == 1 and m["arm_fails"]["sticky_bar=on"] == 0
    html = VV.arms_html(page, "x", "default", "exploring", {}, SPEC, m["arm_fails"])
    assert "✗ 1" in html
    assert {c["status"] for c in cells(m)} == {"pass"}                 # arm views are no cells


def test_live_condition_and_try_note(page):
    c = VV.view_conditions(SPEC, "cost", "comparing", page=page, page_types=PAGE_TYPES, live=set())
    assert c["live"] is False and "default page until this interest is live" in c["try_note"]
    assert "Live for this programme: <b>no</b>" in VV.conditions_html(c)
    c = VV.view_conditions(SPEC, "cost", "comparing", page=page, page_types=PAGE_TYPES, live={"cost"})
    assert c["live"] is True and c["try_note"] == ""
    assert VV.view_conditions(SPEC, DEFAULT, "exploring", page_types=PAGE_TYPES, live=set())["live"] is True


def test_workspace_reads_live_from_the_root(root, page):   # noqa: F811
    _write_page(root, page)
    body = _html(_run(root, screen="workspace", page=SLUG, view="cost.comparing"))
    assert "Live for this programme: <b>no</b>" in body and "until this interest is live" in body
    (root / "data" / "pages" / SLUG / "live_variants.json").write_text(json.dumps({"interests": ["cost"]}))
    body = _html(_run(root, screen="workspace", page=SLUG, view="cost.comparing"))
    assert "Live for this programme: <b>yes</b>" in body and "until this interest is live" not in body


def test_a_broken_spec_file_shows_a_not_run_card(root, page):   # noqa: F811
    _write_page(root, page)
    (root / "config" / "personalisation.yaml").write_text("interests: [unclosed\n  - : :")
    body = _html(_run(root, screen="workspace", page=SLUG))
    assert "not run: the variation spec could not be read" in body
    assert "<table class='wb-jmap'" not in body


def test_mockup_texts(page):
    m = jm(page)
    by = {(c["interest"], c["stage"]): c["text"] for c in cells(m)}
    assert by[("cost", "comparing")] == f"cost · {PAGE_TYPES['next_steps']['advisor']['label']}"
    assert by[("default", "deciding")] == "default · no 2nd button"
    html = VV.conditions_html(VV.view_conditions(SPEC, "cost", "comparing", page=page, page_types=PAGE_TYPES))
    assert "Conditions for this version: cost × comparing" in html
    assert "<b>Interest cost</b> when:" in html and "<b>Stage comparing</b> when:" in html
    assert "Test arms" in html


def test_row_header_shows_an_example_keyword_only_when_the_map_has_one(page):
    kw = [{"keyword": "soziale arbeit studium kosten", "topic": "cost"},
          {"keyword": "soziale arbeit ohne abitur", "topic": "admission"}]
    rows = {r["interest"]: r for r in jm(page, keyword_map=kw)["rows"]}
    assert rows["cost"]["entry"]["examples"] == ["soziale arbeit studium kosten"]
    assert rows["no_abitur"]["entry"]["examples"] == ["soziale arbeit ohne abitur"]
    assert "e.g. „soziale arbeit studium kosten“" in VV.map_html(jm(page, keyword_map=kw))
    assert jm(page)["rows"][1]["entry"]["examples"] == []
    assert jm(page, keyword_map=[{"keyword": "x", "topic": "basics"}])["rows"][1]["entry"]["examples"] == []


def test_arm_labels_come_from_config_and_chips_sit_in_the_box(page):
    labels = {(a["slot"], a["arm"]): a["label"] for a in VV.arm_links(page, SPEC)}
    assert labels[("cta_swap", "swapped")] == SPEC["test_slot_labels"]["cta_swap"]["swapped"]
    spec = copy.deepcopy(SPEC)
    spec["test_slot_labels"]["cta_swap"]["swapped"] = "Brochure first"
    assert "Brochure first" in VV.conditions_html(
        VV.view_conditions(spec, "cost", "comparing", page_types=PAGE_TYPES),
        VV.arms_html(page, "x", "cost", "comparing", {}, spec))
    html = VV.conditions_html(VV.view_conditions(SPEC, "cost", "comparing", page_types=PAGE_TYPES),
                              VV.arms_html(page, "x", "cost", "comparing", {}, SPEC))
    assert html.index("wb-jarms") < html.rindex("</div>") and "standard" in html


def test_conditions_follow_the_selected_arm():
    cfg = BUILD_CFG["cta"]
    c = VV.view_conditions(SPEC, "cost", "comparing", page_types=PAGE_TYPES, build_cfg=BUILD_CFG,
                           arms={"cta_swap": "swapped"})
    assert f"Primary: {cfg['secondary']['label']} · Secondary: {cfg['label']}" in c["changes"]["buttons"]
    c = VV.view_conditions(SPEC, "cost", "comparing", page_types=PAGE_TYPES, build_cfg=BUILD_CFG,
                           arms={"slot_tool": "boxes"})
    assert "boxes" in c["changes"]["tool"]


def test_views_not_in_the_spec_get_a_warning(page):
    spec = copy.deepcopy(SPEC)
    del spec["interests"]["cost"]
    m = jm(page, spec=spec)
    assert any(v.startswith("cost × ") for v in m["off_spec"])
    assert "not in config/personalisation.yaml" in VV.map_html(m)


# ---------- fix round 2 ----------

def test_failing_issue_of_a_skipped_row_shows_on_its_not_built_cell_and_in_the_line(page):
    r = _res("variant_spec_fits", "fail", "working_professional: skipped (fact missing) but still served")
    m = jm(page, results=[r])
    row = next(x for x in m["rows"] if x["interest"] == "working_professional")
    assert row["skipped"] and row["skipped_fails"] == 1
    html = VV.map_html(m)
    assert "Not built:" in html and "✗ 1 failing</span></td>" in html
    assert m["page_wide"] == [] and "page-wide checks failing" not in html


def test_cell_shows_own_count_and_page_wide_marker_separately(page):
    r = [_res("same_facts_every_view", "fail", "view cost × deciding: section admission is missing"),
         _res("top_facts", "fail", "Abschluss missing")]
    by = {(c["interest"], c["stage"]): c for c in cells(jm(page, results=r))}
    assert by[("cost", "deciding")]["fails"] == 1 and by[("cost", "deciding")]["wide"]
    html = VV.map_html(jm(page, results=r))
    assert "✗ 1 failing + page-wide" in html and "✗ page-wide" in html
    assert by[("default", "exploring")]["fails"] == 0 and by[("default", "exploring")]["wide"]


def test_not_run_only_in_an_arm_view_marks_the_chip_not_run(page):
    r = [_res("links", "not_run", "not run: view default × exploring [cta_swap=swapped] could not be built (X)"),
         _res("du", "pass")]
    m = jm(page, results=r)
    assert m["arm_fails"]["cta_swap=swapped"] == "not_run" and m["arm_fails"]["sticky_bar=on"] == 0
    assert "not run</span>" in VV.arms_html(page, "x", "default", "exploring", {}, SPEC, m["arm_fails"])
    assert {c["status"] for c in cells(m)} == {"pass"}


# ---------- E2: the trigger tester ----------

KMAP = [{"keyword": "studium ohne abitur", "topic": "admission"},
        {"keyword": "was kostet ein fernstudium", "topic": "cost"}]


def test_try_link_ai_referrer_is_comparing(page):
    r = VV.try_link("/p/x/", "https://chatgpt.com/", page, SPEC)
    assert (r["interest"], r["stage"]) == (DEFAULT, "comparing")
    assert r["label"] == "default · comparing" and r["reasons"]


def test_try_link_ad_keyword_gives_its_interest(page):
    r = VV.try_link("https://iu.de/p/x/?utm_term=Studium%20ohne%20Abitur", None, page, SPEC, keyword_map=KMAP)
    assert r["interest"] == "no_abitur"
    assert any("ad keyword" in x for x in r["reasons"])


def test_try_link_ad_keyword_without_map_says_so(page):
    r = VV.try_link("?keyword=studium ohne abitur", None, page, SPEC, keyword_map=None)
    assert r["interest"] == DEFAULT and any("keyword map missing" in x for x in r["reasons"])


def test_try_link_intent_beats_keyword(page):
    r = VV.try_link("/p/x/?intent=cost&keyword=studium+ohne+abitur", None, page, SPEC, keyword_map=KMAP)
    assert r["interest"] == "cost"


def test_try_link_hostile_params_default_with_reason_never_echoed(page):
    evil = "<script>alert(1)</script>"
    r = VV.try_link(f"/p/x/?intent={evil}&stage={evil}&ch={evil}&lt={evil}", evil, page, SPEC)
    assert (r["interest"], r["stage"]) == (DEFAULT, "exploring")
    assert r["reasons"] and evil not in "".join(r["reasons"]) and "<script" not in VV.try_result_html(r, "x")
    assert any("checked on the server" in x for x in r["reasons"])


@pytest.mark.parametrize("bad", [None, 5, "", "http://[bad", "?" + "a=1&" * 50, "x" * 100000])
def test_try_link_garbage_never_raises(page, bad):
    r = VV.try_link(bad, bad, page, SPEC)
    assert r["interest"] in set(SPEC["interests"]) and r["stage"] in SPEC["stages"]


def test_try_link_not_live_interest_falls_back(page):
    r = VV.try_link("/p/x/?intent=cost", None, page, SPEC, live=set())
    assert r["interest"] == DEFAULT and any("not live" in x for x in r["reasons"])
    assert VV.try_link("/p/x/?intent=cost", None, page, SPEC, live={"cost"})["interest"] == "cost"


def test_try_result_links_to_the_cell_and_escapes(page):
    r = VV.try_link("/p/x/?intent=cost", None, page, SPEC)
    h = VV.try_result_html(r, "a<b")
    assert "view=cost.exploring" in h and "a<b" not in h


def test_map_marks_the_tried_cell(page):
    m = VV.journey_map(page, SPEC, [], slug="x", tried=("cost", "exploring"))
    assert VV.map_html(m).count("wb-jtried") == 1


def test_workspace_try_form_runs_and_highlights(root, page):   # noqa: F811
    _write_page(root, page)
    at = _run(root, screen="workspace", page=SLUG)
    link = next(t for t in at.text_input if t.label == "Link")
    ref = next(t for t in at.text_input if t.label == "Came from (optional)")
    ref.set_value("https://chatgpt.com/")
    link.set_value("<script>x</script>")
    next(b for b in at.button if b.label == "Try").click()
    at.run()
    assert not at.exception, at.exception
    body = _html(at)
    assert "This link shows: default · comparing" in body
    assert "tried" in next(b for b in at.button if b.key == "pzc-default-comparing").label
    assert "<script>x" not in body
    assert at.session_state["pz_tried"] == {SLUG: ("default", "comparing")}      # keyed by page


def test_preview_carries_the_same_moves_as_the_server(page):
    def moves(html):
        return json.loads(re.search(r'id="iu-view"[^>]*>(.*?)</script>', html, re.S).group(1))["moves"]
    spec = load_spec()
    assert moves(VV.preview_html(page, "cost", "comparing", {}, spec)) == \
        spec["signals"]["stage_rules"]["moves_up"]
    spec["signals"]["stage_rules"]["moves_up"]["cost_table_opened"] = "deciding"
    assert moves(VV.preview_html(page, "cost", "comparing", {}, spec))["cost_table_opened"] == "deciding"


def test_a_cell_is_a_tick_only_when_its_view_was_checked(page):
    """An old report (no view labels) or one that lacks this cell's label never shows a tick."""
    old = [{"name": "du", "status": "pass", "issues": []}]
    assert {c["status"] for c in cells(jm(page, results=old))} == {"not_run"}
    some = [{**_res("du", "pass"), "view_labels": ["view cost × deciding"]}]
    by = {(c["interest"], c["stage"]): c["status"] for c in cells(jm(page, results=some))}
    assert by[("cost", "deciding")] == "pass" and by[("default", "exploring")] == "not_run"
    assert "✓" not in VV.map_html(jm(page, results=old))


def test_results_from_report_keeps_the_checked_view_labels():
    rep = {"kept_round": 1, "rounds": [{"round": 1, "gates": [
        {"name": "du", "status": "pass", "issues": [], "view_labels": ["view default × exploring"]}]}]}
    assert VV.results_from_report(rep)[0]["view_labels"] == ["view default × exploring"]


def test_skipped_row_failure_is_on_its_row_only_and_counts_checks(page):
    rs = [_res("variant_spec_fits", "fail", "working_professional: a", "working_professional: b")]
    m = jm(page, results=rs)
    row = next(x for x in m["rows"] if x["interest"] == "working_professional")
    assert row["skipped_fails"] == 1 and m["page_wide"] == []


# ---------- E1b: mark an interest live (local test only) ----------

from pipeline.decisions import load_decisions  # noqa: E402
from pipeline.personalise.live import live_segments, set_live  # noqa: E402


def _live_file(root):                 # noqa: F811
    return root / "data" / "pages" / SLUG / "live_variants.json"


def test_row_header_has_mark_and_unmark_links_only_for_offered_interests(page):
    m = jm(page, slug="musterfach", live={"cost"})
    rows = {r["interest"]: r for r in m["rows"]}
    assert rows["cost"]["live"] is True and rows["no_abitur"]["live"] is False
    assert rows["default"]["live"] is None and rows["career_changer"]["live"] is None and rows["first_degree"]["live"] is None   # skipped row
    html = VV.map_html(m)
    assert "href='?screen=workspace&amp;page=musterfach&amp;pz_unlive=cost'" in html and ">Unmark<" in html
    assert "pz_live=no_abitur" in html and ">Mark live (local test only)<" in html
    assert "pz_live=default" not in html and "pz_live=career_changer" not in html
    assert "Live: yes" in html and "Live: no" in html and "<button" not in html
    assert "pz_live" not in VV.map_html(jm(page, slug="musterfach"))     # live unknown: no link


def test_set_live_writes_sorted_keeps_other_keys_and_refuses_bad_input(root, page):   # noqa: F811
    _write_page(root, page)
    _live_file(root).write_text(json.dumps({"interests": ["no_abitur"], "note": "keep"}))
    assert set_live(root, SLUG, "cost", True) == {"cost", "no_abitur"}
    doc = json.loads(_live_file(root).read_text())
    assert doc["interests"] == ["cost", "no_abitur"] and doc["note"] == "keep"
    assert set(doc["approved"]) == {"cost"}          # the hash of what was approved (task F A)
    assert not list(_live_file(root).parent.glob("*.tmp"))
    assert set_live(root, SLUG, "cost", False) == {"no_abitur"}
    before = _live_file(root).read_text()
    for slug, interest in [(SLUG, "../x"), (SLUG, "default"), (SLUG, "career_changer"),   # skipped: no hook
                           (SLUG, "<b>"), (SLUG, "nope"), ("../x", "cost"), ("a/b", "cost")]:
        with pytest.raises(ValueError):
            set_live(root, slug, interest, True)
    assert _live_file(root).read_text() == before and not (root / "data" / "x").exists()


def test_set_live_creates_the_file_when_missing(root, page):   # noqa: F811
    _write_page(root, page)
    _live_file(root).unlink(missing_ok=True)
    assert set_live(root, SLUG, "cost", True) == {"cost"} and live_segments(root, SLUG) == {"cost"}


def test_live_link_marks_logs_and_a_reload_does_not_toggle(root, page):   # noqa: F811
    _write_page(root, page)
    _live_file(root).unlink(missing_ok=True)
    at = _run(root, screen="workspace", page=SLUG, pz_live="cost")
    assert live_segments(root, SLUG) == {"cost"}
    body = _html(at)
    assert "Live: yes" in body and ">Unmark<" in body and "cost is now live (local test only)" in body
    assert "pz_live" not in "".join(f"{k}={v}" for k, v in at.query_params.items())
    log = load_decisions(root / "data" / "decisions", SLUG)
    assert log[-1]["subject"] == "live:cost" and log[-1]["who"] == "user" \
        and log[-1]["reason"] == "local test: marked cost live by the user"
    n = len(log)
    # a plain reload of the URL the app now shows changes nothing and logs nothing
    _run(root, **{k: v for k, v in at.query_params.items()})
    assert live_segments(root, SLUG) == {"cost"} and len(load_decisions(root / "data" / "decisions", SLUG)) == n
    # the unmark link
    _run(root, screen="workspace", page=SLUG, pz_unlive="cost")
    assert live_segments(root, SLUG) == set()
    assert load_decisions(root / "data" / "decisions", SLUG)[-1]["action"] == "unmark_live"


def test_live_link_for_an_interest_the_page_does_not_offer_is_refused(root, page):   # noqa: F811
    _write_page(root, page)
    _live_file(root).unlink(missing_ok=True)
    for bad in ("career_changer", "default", "nope"):
        body = _html(_run(root, screen="workspace", page=SLUG, pz_live=bad))
        assert "not run: mark live" in body
    assert not _live_file(root).exists()
    assert not any(d["subject"].startswith("live:") for d in load_decisions(root / "data" / "decisions", SLUG))


def test_a_hostile_live_param_is_ignored(root, page):   # noqa: F811
    _write_page(root, page)
    _live_file(root).unlink(missing_ok=True)
    body = _html(_run(root, screen="workspace", page=SLUG, pz_live="<script>x</script>"))
    assert "<script>x" not in body and not _live_file(root).exists()
    assert resolve_nav({"pz_live": "../x", "pz_unlive": "a b"}, {"how": 1}, set())["live"] is None


# ---------- Task F 3: the layout gate reaches the journey map ----------

def _kept(passing=True):
    return {"kept_round": 1, "rounds": [{"round": 1, "gates": [
        {"name": "du", "status": "pass", "issues": [], "view_labels": ALL_LABELS}]}]}


def _by(page, rep, recheck=None):
    res = VV.results_from_report(rep, recheck)
    return {(c["interest"], c["stage"]): c["status"] for c in cells(jm(page, results=res))}


def test_layout_shift_in_one_view_marks_that_cell_failed(page):
    rep = {**_kept(), "lighthouse": {"at": "2026-12-07T10:00:00+00:00", "no_layout_shift": {
        "status": "fail", "issues": ["view cost × deciding (mobile): layout shift 0.3 is above 0.1"]}}}
    by = _by(page, rep)
    assert by[("cost", "deciding")] == "fail"          # RED before: the map never read the gate
    assert by[("cost", "exploring")] == "pass"


def test_a_newer_passing_recheck_clears_the_cell_and_an_older_one_does_not(page):
    rep = {**_kept(), "lighthouse": {"at": "2026-12-07T10:00:00+00:00", "no_layout_shift": {
        "status": "fail", "issues": ["view cost × deciding (mobile): layout shift 0.3 is above 0.1"]}}}
    newer = {"checked_at": "2026-12-07T11:00:00+00:00",
             "checks": [{"name": "no_layout_shift", "status": "pass", "issues": []}]}
    older = {**newer, "checked_at": "2026-12-07T09:00:00+00:00"}
    assert _by(page, rep, newer)[("cost", "deciding")] == "pass"
    assert _by(page, rep, older)[("cost", "deciding")] == "fail"
    # a newer failing recheck turns a passing report's cell red
    ok = {**_kept(), "lighthouse": {"at": "2026-12-07T08:00:00+00:00",
                                    "no_layout_shift": {"status": "pass", "issues": []}}}
    bad = {"checked_at": "2026-12-07T09:00:00+00:00", "checks": [{
        "name": "no_layout_shift", "status": "fail",
        "issues": ["view cost × deciding (desktop): layout shift 0.4 is above 0.1"]}]}
    assert _by(page, ok, bad)[("cost", "deciding")] == "fail"


def test_a_layout_gate_that_did_not_run_never_turns_a_cell_into_a_pass_or_a_fail(page):
    rep = {**_kept(), "lighthouse": {"no_layout_shift": {"status": "not_run", "issues": []}},}
    assert set(_by(page, rep).values()) == {"pass"}     # other checks decide; not_run is no tick
    bad_recheck = {"checked_at": "x", "checks": "oops"}
    assert VV.results_from_report(_kept(), bad_recheck) == VV.results_from_report(_kept())


# ---------- feedback F5: one preview, and it shows the selected version ----------

def _srcdocs(at) -> list[str]:
    return [i.proto.srcdoc for i in at.get("iframe")]


def test_one_preview_that_follows_the_selected_version(root, page):   # noqa: F811
    _write_page(root, page)
    default = _srcdocs(_run(root, screen="workspace", page=SLUG))
    cost = _srcdocs(_run(root, screen="workspace", page=SLUG, view="cost.comparing"))
    assert len(default) == 1 and len(cost) == 1                   # never a second preview
    assert "Hook cost" in cost[0] and "Hook cost" not in default[0]


def test_a_page_without_variants_keeps_its_one_plain_preview(root, page):   # noqa: F811
    page.pop("variants")
    _write_page(root, page)
    assert len(_srcdocs(_run(root, screen="workspace", page=SLUG))) == 1


# ---------- feedback F6: picking a version updates in place, no reload ----------

def test_clicking_a_cell_changes_the_preview_without_a_navigation(root, page):   # noqa: F811
    _write_page(root, page)
    at = _run(root, screen="workspace", page=SLUG)
    assert "Hook cost" not in _srcdocs(at)[0]
    next(b for b in at.button if b.key == "pzc-cost-comparing").click()
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["pz_view"] == "cost.comparing"              # same session: no new page load
    assert at.query_params["view"] == "cost.comparing"                   # a shared link opens it
    assert _selected(at) == ["pzc-cost-comparing"]
    assert len(_srcdocs(at)) == 1 and "Hook cost" in _srcdocs(at)[0]


def test_clicking_an_arm_chip_keeps_the_view_and_sets_the_arm(root, page):   # noqa: F811
    _write_page(root, page)
    at = _run(root, screen="workspace", page=SLUG, view="cost.comparing")
    chip = next(b for b in at.button if b.key and b.key.startswith("pza-") and b.key != "pza--")
    chip.click()
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["pz_view"] == "cost.comparing" and "=" in at.session_state["pz_arm"]
    assert at.query_params["arm"] == at.session_state["pz_arm"]

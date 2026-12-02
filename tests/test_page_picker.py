"""'Our page' shows every generated page of the tree, each with its own status and score, paired
with its iu.de 'Before' page (the user, 2026-12-02); hidden snapshot content is readable without
scripts ("components are not interactable under those there is a lot of content we need to
read")."""
import json
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from app.data import preview_html
from app.page_picker import our_pages, status_line

LAYERS = [
    {"layer": "programme", "scope": "", "url": "https://www.iu.de/bachelor/x/",
     "label": "Bachelor X"},
    {"layer": "study_model", "scope": "duales-studium", "model": "Duales Studium",
     "url": "https://www.iu.de/bachelor/x/duales-studium/", "label": "Duales Studium Bachelor X"},
    {"layer": "variant", "scope": "duales-studium/dms", "model": "Duales Studium",
     "url": "https://www.iu.de/bachelor/x/duales-studium/dms/",
     "label": "Duales myStudium Bachelor X"},
    {"layer": "study_model", "scope": "fernstudium", "model": "Fernstudium",
     "url": "https://www.iu.de/bachelor/x/fernstudium/"},
]
SOURCES = [{"id": "src_hub", "url": "https://www.iu.de/bachelor/x/", "status": "ok"},
           {"id": "src_ds", "url": "https://www.iu.de/bachelor/x/duales-studium", "status": "ok"},
           {"id": "src_other", "url": "https://www.iu.de/bachelor/y/", "status": "ok"}]
PT = {"layer_pages": ["study_model", "variant"], "request_defaults": {"shape": "layered"},
      "page_types": {}}


def _page(root, rel, status="auto_released", total=87.9):
    d = root / "data" / "pages" / "x" / rel
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.html").write_text("<html><body>p</body></html>")
    (d / "report.json").write_text(json.dumps({
        "status": status, "passed_round": 1,
        "decision": {"status": status, "reason": "score 70 < 80" if status != "auto_released" else "ok"},
        "rounds": [{"score": {"total": total}}]}))


@pytest.fixture
def root(tmp_path):
    _page(tmp_path, "")
    _page(tmp_path, "study_model/duales-studium", status="exception", total=70.0)
    return tmp_path


def test_lists_overview_then_tree_pages_with_readable_names(root):
    pages = our_pages("x", root, LAYERS, SOURCES, PT)
    assert [p["label"] for p in pages][:3] == ["Overview", "Duales Studium", "Duales myStudium"]


def test_each_page_has_its_own_status_and_score(root):
    pages = {p["scope"]: p for p in our_pages("x", root, LAYERS, SOURCES, PT)}
    assert pages[""]["status"] == "auto_released" and pages[""]["score"] == 87.9
    assert pages["duales-studium"]["status"] == "exception" and pages["duales-studium"]["score"] == 70.0


def test_plant_unbuilt_page_is_listed_as_not_built_never_hidden(root):
    """PLANT: a tree page the run hasn't written yet must say so, not vanish."""
    pages = {p["scope"]: p for p in our_pages("x", root, LAYERS, SOURCES, PT)}
    assert pages["duales-studium/dms"]["built"] is False
    assert pages["fernstudium"]["built"] is False and pages["fernstudium"]["label"] == "Fernstudium"


def test_pairs_with_the_iu_page_ignoring_the_trailing_slash(root):
    pages = {p["scope"]: p for p in our_pages("x", root, LAYERS, SOURCES, PT)}
    assert pages[""]["before"] == "src_hub" and pages["duales-studium"]["before"] == "src_ds"
    assert pages["fernstudium"]["before"] is None                      # no snapshot saved


def test_no_layers_gives_the_overview_only(root):
    pages = our_pages("x", root, None, SOURCES, PT)
    assert [p["label"] for p in pages] == ["Overview"]


@pytest.mark.parametrize("page,shown", [
    ({"built": True, "status": "auto_released", "score": 87.9}, "Released · score 87.9"),
    ({"built": True, "status": "exception", "score": 70.0, "reason": "score 70 < 80"},
     "Held back · score 70.0 · score 70 < 80"),
    ({"built": True, "status": None, "score": None}, "Built · no report yet"),
    ({"built": False}, "Not built yet")])
def test_status_line(page, shown):
    assert status_line(page) == shown


# ---- 2. hidden content readable without scripts ----

RECKA = """<html><body><div data-slot="accordion">
<div data-slot="accordion-item" data-state="closed" title="Soziale Arbeit (180 ECTS, de)">
  <h3><button type="button" aria-expanded="false" data-state="closed" id="trig-1"
     data-slot="accordion-trigger">Soziale Arbeit (180 ECTS, de)</button></h3>
  <div role="region" aria-labelledby="trig-1" data-state="closed" data-slot="accordion-content"
     hidden="until-found" style="--reka-collapsible-content-height:0px;">Modul ECTS-Punkte 5</div>
</div></div><nav hidden>mobile menu</nav></body></html>"""


def test_plant_closed_accordion_becomes_an_open_native_details():
    """PLANT: the 180-ECTS module list was hidden and needed a script to open."""
    soup = BeautifulSoup(preview_html(RECKA, "https://www.iu.de/", []), "html.parser")
    det = soup.find("details")
    assert det is not None and det.has_attr("open")
    assert det.find("summary").get_text(strip=True) == "Soziale Arbeit (180 ECTS, de)"
    region = det.find(attrs={"role": "region"})
    assert not region.has_attr("hidden") and region.get("data-state") == "open"
    assert "Modul ECTS-Punkte" in det.get_text()


def test_summary_holds_no_button_so_the_native_toggle_works():
    soup = BeautifulSoup(preview_html(RECKA, "https://www.iu.de/", []), "html.parser")
    assert soup.find("summary").find("button") is None


def test_only_collapsible_panels_are_opened_not_other_hidden_parts():
    soup = BeautifulSoup(preview_html(RECKA, "https://www.iu.de/", []), "html.parser")
    assert soup.find("nav").has_attr("hidden")                 # menus etc. stay as they were


def test_hidden_tab_panel_is_shown():
    html = "<html><body><div role='tabpanel' hidden>Tab two text</div></body></html>"
    soup = BeautifulSoup(preview_html(html, "https://x/", []), "html.parser")
    assert not soup.find(attrs={"role": "tabpanel"}).has_attr("hidden")


def test_scripts_stay_stripped():
    html = RECKA.replace("</body>", "<script>alert(1)</script></body>")
    assert "<script" not in preview_html(html, "https://x/", [])


ROOT = Path(__file__).parent.parent


@pytest.mark.skipif(not list((ROOT / "data" / "pages").glob("*/default.html")),
                    reason="no generated page yet")
def test_our_generated_pages_need_no_script_for_their_accordions():
    """Our pages: no scripts, nothing hidden, accordions are native <details>."""
    for p in (ROOT / "data" / "pages").glob("**/default.html"):
        soup = BeautifulSoup(p.read_text(encoding="utf-8"), "html.parser")
        assert not soup.find_all("script"), p
        assert not soup.find_all(attrs={"aria-expanded": True}), p
        assert not soup.find_all(attrs={"hidden": True}), p


# ---- review 2026-12-02 ----

def test_plant_panel_hidden_by_inline_display_none_is_shown():
    """PLANT: details was built but the answer stayed invisible (style display:none)."""
    html = RECKA.replace('hidden="until-found" style="--reka-collapsible-content-height:0px;"',
                         'hidden style="display:none; color:red; visibility: hidden"')
    soup = BeautifulSoup(preview_html(html, "https://x/", []), "html.parser")
    style = soup.find(attrs={"role": "region"})["style"].replace(" ", "")
    assert "display:none" not in style and "visibility:hidden" not in style and "color:red" in style


def test_plant_hidden_landmark_region_without_a_toggle_stays_hidden():
    """PLANT: a cookie banner region labelled by a heading is not an accordion."""
    html = ("<html><body><h2 id='c'>Cookies</h2>"
            "<div role='region' aria-labelledby='c' hidden>banner</div></body></html>")
    soup = BeautifulSoup(preview_html(html, "https://x/", []), "html.parser")
    assert soup.find(attrs={"role": "region"}).has_attr("hidden")


def test_several_label_ids_still_find_the_trigger():
    html = RECKA.replace('aria-labelledby="trig-1"', 'aria-labelledby="nope trig-1"')
    soup = BeautifulSoup(preview_html(html, "https://x/", []), "html.parser")
    assert soup.find("details") and soup.find("summary").get_text(strip=True).startswith("Soziale")


@pytest.mark.parametrize("layers", [{"scope": ""}, ["junk", 5], [{"layer": "variant"}]])
def test_odd_layers_file_never_crashes(root, layers):
    pages = our_pages("x", root, layers, SOURCES, PT)
    assert pages[0]["label"] == "Overview"


@pytest.mark.parametrize("rounds", [{"a": 1}, ["text"], [None], [{"score": "x"}]])
def test_odd_report_rounds_give_no_score(tmp_path, rounds):
    _page(tmp_path, "")
    p = tmp_path / "data/pages/x/report.json"
    rep = json.loads(p.read_text())
    rep["rounds"] = rounds
    p.write_text(json.dumps(rep))
    assert our_pages("x", tmp_path, None, SOURCES, PT)[0]["score"] is None


# ---- page switches (pipeline/page_selection.py) ----

def test_each_page_carries_its_switch_state(root):
    from pipeline.page_selection import seed, set_switch
    seed("x", LAYERS, root)
    set_switch("x", "variant", "duales-studium/dms", False, "", root, root / "dec")
    pages = {p["scope"]: p for p in our_pages("x", root, LAYERS, SOURCES, PT)}
    assert pages[""]["switch"] is None                               # overview: no switch
    assert pages["duales-studium"]["switch"] == "on"
    assert pages["duales-studium/dms"]["switch"] == "off"


def test_plant_page_found_after_the_seed_shows_waits(root):
    from pipeline.page_selection import seed
    seed("x", LAYERS[:2], root)                                       # dms found later
    pages = {p["scope"]: p for p in our_pages("x", root, LAYERS, SOURCES, PT)}
    assert pages["duales-studium/dms"]["switch"] == "waits"


@pytest.mark.parametrize("page,shown", [
    ({"built": False, "switch": "off"}, "Removed by you: not built"),
    ({"built": False, "switch": "waits"},
     "Waits for your decision: found on iu.de later; not built until you add it")])
def test_status_line_for_switched_pages(page, shown):
    assert status_line(page) == shown


from app.page_picker import option_label  # noqa: E402


@pytest.mark.parametrize("page,shown", [
    ({"label": "Overview", "switch": None, "built": True}, "Overview"),
    ({"label": "Overview", "switch": None, "built": False}, "Overview (not built yet)"),
    ({"label": "Duales Studium", "switch": "on", "built": True}, "Duales Studium"),
    ({"label": "Duales Studium", "switch": "on", "built": False},
     "Duales Studium (not built yet)"),
    ({"label": "Duales myStudium", "switch": "off", "built": False}, "Duales myStudium · removed"),
    ({"label": "Fernstudium", "switch": "waits", "built": False},
     "Fernstudium · waits for your decision")])
def test_option_label_shows_the_switch_state(page, shown):
    assert option_label(page) == shown


# ---- tree.json from the Page builder (main 15057f5) ----

def _tree(root, pages):
    d = root / "data" / "pages" / "x"
    d.mkdir(parents=True, exist_ok=True)
    (d / "tree.json").write_text(json.dumps({"programme": "x", "pages": pages}))


TREE = [
    {"request_id": "x__overview", "page_type": "overview", "scope": "", "label": "Bachelor X",
     "path": "data/pages/x/default.html", "built": True, "status": "auto_released", "score": 91.0},
    {"request_id": "x__variant__duales-studium--dms", "page_type": "variant",
     "scope": "duales-studium/dms", "label": "Duales myStudium Bachelor X",
     "path": "data/pages/x/variant/duales-studium--dms/default.html", "built": True,
     "status": "exception", "score": 66.0},
    {"request_id": "x__study_model__fernstudium", "page_type": "study_model",
     "scope": "fernstudium", "label": "Fernstudium Bachelor X",
     "path": "data/pages/x/study_model/fernstudium/default.html", "built": False,
     "status": None, "score": None}]


def test_tree_index_is_used_for_order_status_score_and_path(root):
    _tree(root, TREE)
    pages = our_pages("x", root, LAYERS, SOURCES, PT)
    assert [p["label"] for p in pages] == ["Overview", "Duales myStudium", "Fernstudium"]
    dms = pages[1]
    assert dms["score"] == 66.0 and dms["status"] == "exception"
    assert dms["path"] == root / "data/pages/x/variant/duales-studium--dms/default.html"
    assert pages[2]["built"] is False and pages[0]["before"] == "src_hub"


def test_plant_tree_says_built_but_the_file_is_gone(root):
    """PLANT: an index that claims a page exists must not open a missing file."""
    _tree(root, TREE)
    assert our_pages("x", root, LAYERS, SOURCES, PT)[1]["built"] is False


def test_tree_labels_are_shortened_without_a_layers_file(root):
    _tree(root, TREE)
    assert [p["label"] for p in our_pages("x", root, None, SOURCES, PT)][1] == "Duales myStudium"


@pytest.mark.parametrize("bad", ["{", "[]", '{"pages": 3}', '{"pages": [5, {"scope": 1}]}'])
def test_broken_tree_index_falls_back_to_our_own_list(root, bad):
    d = root / "data" / "pages" / "x"
    (d / "tree.json").write_text(bad)
    assert our_pages("x", root, LAYERS, SOURCES, PT)[0]["label"] == "Overview"


def test_tree_path_outside_the_pages_folder_is_ignored(root):
    _tree(root, [{**TREE[0], "path": "../../etc/passwd"}])
    assert our_pages("x", root, LAYERS, SOURCES, PT)[0]["built"] is False


@pytest.mark.parametrize("path", ["data/pages/x/\x00bad", "a" * 5000])
def test_odd_tree_path_never_crashes(root, path):
    _tree(root, [{**TREE[0], "path": path}])
    assert our_pages("x", root, LAYERS, SOURCES, PT)[0]["built"] is False


def test_nan_score_in_the_index_is_ignored(root):
    d = root / "data" / "pages" / "x"
    (d / "tree.json").write_text('{"pages": [{"page_type": "overview", "scope": "", '
                                 '"path": "data/pages/x/default.html", "score": NaN}]}')
    assert our_pages("x", root, LAYERS, SOURCES, PT)[0]["score"] == 87.9   # from the report

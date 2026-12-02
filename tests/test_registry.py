"""Page registry (pipeline/registry.py), tests first. The module does not exist yet: until it
does, collection fails with ImportError ("No module named pipeline.registry"); that is the
expected red state. Offline only, no model calls.
Plants: tests/planted_errors/registry/*.py (first line '# PLANTS: ... Must ...'); each defines
result(tmp_path) -> True when the registry WRONGLY accepts the situation; the tests need False.

Assumptions where the contract is open (the coder: tell me if one is wrong):
 A1 parent of a page = the entry with the longest proper scope prefix that exists; a study_model
    or a variant whose study model is not in the tree falls back to the overview.
 A2 the overview of a programme without any layers (no layers file, no brief pages) is origin
    {"kind": "request", "url": None}; with a layers file the programme entry (it has a url) is "iu.de".
 A3 the overview's switch is {"build": "on", ...}; who/at/reason are not pinned for it.
 A4 a request whose request.label is not given gets the label requests_for gives variants
    (last scope segment, hyphens to spaces); entry["label"] for non-variants is not pinned
    beyond being a non-empty string.
 A5 DEPTH 3: validate() today wants exactly 2 slug segments for a variant, so add_page(<variant>,
    "variant", "x") (scope with 3 segments) fails validate(). The contract says "any depth", so
    the coder must relax validate()/SEGMENTS for it (or add a page type); test_depth_three_*
    pins this and will tell. Other tests stay at depth 1-2.
 A6 sync does not need to call page_selection.seed itself in a specific way; only the result is
    pinned (first discovery: on/pipeline, later new pages: waits, user switches never touched).
 A7 switch/built/status/score are compared with a fresh write_tree_index on the copy (the
    shipped tree.json can be older than page_selection); ids/type/scope with the shipped one too.
 A8 build.status/score/path/stale/stale_reason/stale_sources equal tree.json's; built_at equals
    report.json's "built_at".
 A9 a failed add_page (ValueError) leaves registry file, page_selection and decision log unchanged.
"""
import json
import runpy
import shutil
from pathlib import Path

import pytest
import yaml

from pipeline import page_selection as ps
from pipeline import registry
from pipeline.build import request as R
from pipeline.build.request import request_id
from tests.registry_support import (ID1, ID2, ID3, OVERVIEW, SM, TFERN, TREE_LAYERS, TSLUG, V1, V2,
                                    V3, decisions, ids, make_troot, synced)
from tests.test_page_tree import PT, _layers_file
from tests.test_phase5_offline import EchoRunner, make_root

ROOT = Path(__file__).resolve().parents[1]
PLANT_DIR = ROOT / "tests" / "planted_errors" / "registry"
ENTRY_KEYS = {"id", "programme", "page_type", "parent", "scope", "label", "origin", "request",
              "switch", "build", "tracking",
              # added by the coder: where the page came from ("discovery" | "intake") and whether
              # discovery still lists it (False = kept for history, never built; None = intake)
              "added_by", "in_discovery"}
BUILD_KEYS = {"status", "score", "path", "built_at", "stale", "stale_reason", "stale_sources",
              "rounds", "report_path"}       # IU · 1–3: the check rows read the report directly
EXPECTED_PLANTS = {
    "orphan_parent", "unknown_page_type", "duplicate_id", "bad_segment_space",
    "bad_segment_traversal", "bad_segment_empty", "bad_segment_slash", "bad_segment_underscore",
    "rediscovery_switches_on", "sync_deletes_gone_page", "sync_deletes_added_page",
    "unknown_request_key", "bad_request_value", "overview_switch", "unknown_programme",
    "new_page_after_first_sync_goes_on", "set_switch_registry_only",
    "record_builds_off_page_built", "add_page_unlogged", "wrong_parent_for_variant",
    "model_not_inherited"}


# ---------- plants ----------

@pytest.mark.parametrize("path", sorted(PLANT_DIR.glob("*.py")), ids=lambda p: p.stem)
def test_plant_files_say_what_they_plant(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and "Must" in first


def test_the_minimum_plant_list_is_there():
    assert EXPECTED_PLANTS <= {p.stem for p in PLANT_DIR.glob("*.py")}


@pytest.mark.parametrize("path", sorted(PLANT_DIR.glob("*.py")), ids=lambda p: p.stem)
def test_plant_is_rejected_by_the_registry(path, tmp_path):
    assert runpy.run_path(str(path))["result"](tmp_path) is False


# ---------- 1. schema, order, parents ----------

def test_schema_order_parents_on_the_tree_layers(tmp_path):
    root, reg = synced(tmp_path)
    got = reg.pages(TSLUG, root=root)
    assert ids(got) == [OVERVIEW, SM, ID1, ID2]
    assert [e["parent"] for e in got] == [None, OVERVIEW, SM, SM]
    for e, req in zip(got, R.requests_for(TSLUG, TREE_LAYERS, PT)):
        assert set(e) == ENTRY_KEYS
        assert e["id"] == request_id(req)
        assert (e["programme"], e["page_type"], e["scope"]) == (TSLUG, req["page_type"], req["scope"])
        assert e["request"] == req
        assert isinstance(e["label"], str) and e["label"]
        assert e["tracking"] == {"data-page-type": req["page_type"], "data-request-id": e["id"],
                                 "data-shape": req["shape"]}
        assert e["build"] is None                              # nothing built yet
        assert set(e["switch"]) == {"build", "who", "at", "reason"}


def test_ids_equal_requests_for_ids_and_requests_default_to_on_pages(tmp_path):
    root, reg = synced(tmp_path)
    want = [request_id(r) for r in R.requests_for(TSLUG, TREE_LAYERS, PT)]
    assert ids(reg.pages(TSLUG, root=root)) == want
    assert [request_id(r) for r in reg.requests(TSLUG, root=root)] == want


def test_first_discovery_is_on_by_pipeline_overview_on(tmp_path):
    root, reg = synced(tmp_path)
    got = {e["id"]: e["switch"] for e in reg.pages(TSLUG, root=root)}
    assert got[OVERVIEW]["build"] == "on"
    for i in (SM, ID1, ID2):
        assert got[i]["build"] == "on" and got[i]["who"] == "pipeline"


def test_origin_from_layers_file_is_iu_de_with_url(tmp_path):
    root, reg = synced(tmp_path)
    by = {e["id"]: e for e in reg.pages(TSLUG, root=root)}
    assert by[SM]["origin"] == {"kind": "iu.de", "url": TREE_LAYERS[1]["url"]}
    assert by[ID1]["origin"] == {"kind": "iu.de", "url": TREE_LAYERS[2]["url"]}
    prog = next(p for p in reg.programmes(root=root) if p["slug"] == TSLUG)
    assert prog == {"slug": TSLUG, "name": "Baumtest", "degree": "B.A.", "origin": "iu.de",
                    "synced": True, "broken": False}


def test_sync_writes_the_file_and_returns_it(tmp_path):
    root, reg = synced(tmp_path)
    doc = reg.sync(TSLUG, root=root)
    on_disk = json.loads((root / "data/registry" / f"{TSLUG}.json").read_text(encoding="utf-8"))
    assert doc == on_disk
    assert set(doc) == {"programme", "pages"}
    assert doc["programme"] == {"slug": TSLUG, "name": "Baumtest", "degree": "B.A.", "origin": "iu.de"}


def test_sync_twice_is_stable(tmp_path):
    root, reg = synced(tmp_path)
    first = reg.pages(TSLUG, root=root)
    reg.sync(TSLUG, root=root)
    assert reg.pages(TSLUG, root=root) == first


def test_tree_order_with_add_pages_is_depth_first_in_insert_order(tmp_path):
    root, reg = synced(tmp_path)
    v3 = reg.add_page(SM, "variant", "60-ects-de", root=root)
    dual = reg.add_page(OVERVIEW, "study_model", "duales-studium", model="Duales Studium", root=root)
    dv = reg.add_page(dual["id"], "variant", "dms", root=root)
    late = reg.add_page(SM, "variant", "90-ects-de", root=root)      # after the sibling subtree started
    want = [OVERVIEW, SM, ID1, ID2, v3["id"], late["id"], dual["id"], dv["id"]]
    assert ids(reg.pages(TSLUG, root=root)) == want
    reg.sync(TSLUG, root=root)
    assert ids(reg.pages(TSLUG, root=root)) == want
    assert [e["id"] for e in reg.children(SM, root=root)] == [ID1, ID2, v3["id"], late["id"]]
    assert [e["id"] for e in reg.children(OVERVIEW, root=root)] == [SM, dual["id"]]
    assert reg.children(ID1, root=root) == []
    assert dv["parent"] == dual["id"] and dv["request"]["model"] == "Duales Studium"


def test_depth_three_add_page_under_a_variant_keeps_tree_order(tmp_path):
    """Assumption A5: needs validate() to accept a 3-segment variant scope."""
    root, reg = synced(tmp_path)
    deep = reg.add_page(ID1, "variant", "detail", root=root)
    assert deep["scope"] == f"{V1}/detail" and deep["parent"] == ID1
    assert ids(reg.pages(TSLUG, root=root)) == [OVERVIEW, SM, ID1, deep["id"], ID2]
    assert request_id(deep["request"]) == deep["id"] == f"{TSLUG}__variant__fernstudium--180-ects-de--detail"
    assert R.validate(deep["request"], PT, [{"slug": TSLUG}]) == []


def test_pages_filters_by_page_type(tmp_path):
    root, reg = synced(tmp_path)
    assert ids(reg.pages(TSLUG, "variant", root=root)) == [ID1, ID2]
    assert ids(reg.pages(TSLUG, "overview", root=root)) == [OVERVIEW]


# ---------- 2. migration from today's real data ----------

REAL = [p["slug"] for p in yaml.safe_load(
    (ROOT / "config/programmes.yaml").read_text(encoding="utf-8"))["programmes"]]


def _copy_real(tmp_path, slug):
    root = tmp_path / "real"
    shutil.copytree(ROOT / "config", root / "config")
    for rel in (f"data/sources/layers_{slug}.json", f"data/page_selection/{slug}.json",
                f"data/briefs/{slug}.yaml", f"data/facts/{slug}.json"):
        if (ROOT / rel).is_file():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, root / rel)
    base = ROOT / "data/pages" / slug
    for name in ("report.json", "default.html", "tree.json"):
        for f in base.rglob(name) if base.is_dir() else []:
            dst = root / f.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, dst)
    return root


def _switch_from(status):
    return {"switched off": "off", "waits for the user's switch": "waits"}.get(status, "on")


def test_the_five_real_programmes_are_the_ones_in_config():
    assert len(REAL) == 5


@pytest.mark.parametrize("slug", REAL)
def test_migration_matches_todays_tree_json(tmp_path, slug):
    from pipeline.build.command import write_tree_index
    root = _copy_real(tmp_path, slug)
    tj = root / "data/pages" / slug / "tree.json"
    shipped = json.loads(tj.read_text(encoding="utf-8")) if tj.is_file() else None
    # A7: the shipped tree.json can be older than page_selection (a switch changed after the
    # build), so switch/built/status/score are compared with a fresh write_tree_index on the
    # copy (computed before sync); ids/page_type/scope also with the shipped file.
    today = write_tree_index(slug, root=root)
    if shipped is not None:
        assert [(p["request_id"], p["page_type"], p["scope"]) for p in today["pages"]] == [
            (p["request_id"], p["page_type"], p["scope"]) for p in shipped["pages"]]
    reg = registry.sync(slug, root=root)
    got = reg["pages"]
    assert ids(got) == [p["request_id"] for p in today["pages"]]
    for e, t in zip(got, today["pages"]):
        assert (e["page_type"], e["scope"]) == (t["page_type"], t["scope"])
        if not t["built"]:
            assert e["switch"]["build"] == _switch_from(t["status"]) or t["status"] == "not built"
        if t["built"]:
            assert e["switch"]["build"] == "on"
            assert e["build"] is not None
            assert (e["build"]["status"], e["build"]["score"], e["build"]["path"]) == (
                t["status"], t["score"], t["path"])
        else:
            assert e["build"] is None
    sel = ps.load(slug, root)
    layers = R.load_layers(slug, root)
    want = [request_id(r) for r in R.requests_for(slug, layers, PT, selection=sel)]
    assert [request_id(r) for r in registry.requests(slug, root=root)] == want
    assert registry.programmes(root=root)[REAL.index(slug)]["origin"] == (
        "iu.de" if (root / f"data/sources/layers_{slug}.json").is_file() else "request")


# ---------- 3. rules, with a good case each (the plants are the bad ones) ----------

def test_add_page_good_case_study_model_under_overview(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(OVERVIEW, "study_model", "duales-studium", model="Duales Studium",
                     reason="new model", root=root)
    assert set(e) == ENTRY_KEYS
    assert e["id"] == f"{TSLUG}__study_model__duales-studium"
    assert e["parent"] == OVERVIEW and e["scope"] == "duales-studium"
    assert e["origin"] == {"kind": "request", "url": None}
    assert e["switch"]["build"] == "on" and e["switch"]["who"] == "user"
    assert e["build"] is None
    assert e["request"] == R.make_request(TSLUG, "study_model", scope="duales-studium",
                                          page_types=PT, model="Duales Studium")
    assert e["tracking"] == {"data-page-type": "study_model", "data-request-id": e["id"],
                             "data-shape": "layered"}
    assert reg.get(e["id"], root=root) == e


def test_add_page_variant_inherits_model_and_labels_like_requests_for(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", root=root)
    assert e["request"]["model"] == TFERN
    assert e["request"]["label"] == "60 ects de"                  # A4: same default as requests_for
    assert e["parent"] == SM and e["scope"] == V3
    e2 = reg.add_page(SM, "variant", "90-ects-de", label="90 ECTS", root=root)
    assert e2["label"] == "90 ECTS" and e2["request"]["label"] == "90 ECTS"


def test_add_page_request_overrides_are_applied_and_validated(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", goal="capture_lead", market="AT", root=root)
    assert (e["request"]["goal"], e["request"]["market"]) == ("capture_lead", "AT")
    assert R.validate(e["request"], PT, [{"slug": TSLUG}]) == []


def test_add_page_writes_page_selection_so_todays_readers_see_it(tmp_path):
    root, reg = synced(tmp_path)
    reg.add_page(SM, "variant", "60-ects-de", root=root)
    assert ps.state(ps.load(TSLUG, root), "variant", V3) == "on"
    assert ps.load(TSLUG, root)["pages"][ps.key("variant", V3)]["who"] == "user"


def test_add_page_survives_sync_and_keeps_its_switch(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", root=root)
    reg.sync(TSLUG, root=root)
    again = reg.get(e["id"], root=root)
    assert again is not None and again["switch"]["who"] == "user" and again["switch"]["build"] == "on"
    assert again["origin"]["kind"] == "request"


def test_failed_add_page_writes_nothing(tmp_path):
    root, reg = synced(tmp_path)
    before = ((root / "data/registry" / f"{TSLUG}.json").read_text(encoding="utf-8"),
              ps.load(TSLUG, root), len(decisions(root)))
    for args, kw in (((SM, "variant", "Foo Bar"), {}), ((SM, "nope", "x"), {}),
                     ((SM, "variant", "60-ects-de"), {"colour": "red"}),
                     ((SM, "variant", "60-ects-de"), {"market": "XX"}),
                     (("x__variant__y", "variant", "z"), {}),
                     ((SM, "variant", "120-ects-de"), {})):        # last: duplicate of ID2
        with pytest.raises(ValueError):
            reg.add_page(*args, root=root, **kw)
    after = ((root / "data/registry" / f"{TSLUG}.json").read_text(encoding="utf-8"),
             ps.load(TSLUG, root), len(decisions(root)))
    assert after == before


def test_user_switch_survives_rediscovery_and_new_pages_wait(tmp_path):
    root, reg = synced(tmp_path)
    reg.set_switch(ID1, False, "no", root=root)
    extra = {"layer": "variant", "scope": V3, "url": "https://www.iu.de/x/", "model": None}
    _layers_file(root, TSLUG, TREE_LAYERS + [extra])
    reg.sync(TSLUG, root=root)
    assert reg.get(ID1, root=root)["switch"]["build"] == "off"
    assert reg.get(ID1, root=root)["switch"]["who"] == "user"
    new = reg.get(ID3, root=root)
    assert new["switch"]["build"] == "waits" and new["origin"]["kind"] == "iu.de"
    assert [request_id(r) for r in reg.requests(TSLUG, root=root)] == [OVERVIEW, SM, ID2]
    assert [request_id(r) for r in reg.requests(TSLUG, only_on=False, root=root)] == [
        OVERVIEW, SM, ID1, ID2, ID3]


def test_gone_page_keeps_its_entry_but_is_not_rebuilt_from_layers(tmp_path):
    root, reg = synced(tmp_path)
    _layers_file(root, TSLUG, TREE_LAYERS[:3])
    reg.sync(TSLUG, root=root)
    assert ids(reg.pages(TSLUG, root=root)) == [OVERVIEW, SM, ID1, ID2]


def test_set_switch_updates_registry_page_selection_and_log(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.set_switch(ID1, False, "not now", root=root)
    assert e["id"] == ID1 and e["switch"]["build"] == "off" and e["switch"]["who"] == "user"
    assert e["switch"]["reason"] == "not now" and e["switch"]["at"]
    assert reg.get(ID1, root=root)["switch"] == e["switch"]
    assert ps.state(ps.load(TSLUG, root), "variant", V1) == "off"
    assert any(d["subject"] == f"page:variant:{V1}" and d["action"] == "skip" and d["who"] == "user"
               for d in decisions(root))
    e = reg.set_switch(ID1, True, "back", root=root)
    assert e["switch"]["build"] == "on"
    assert ps.state(ps.load(TSLUG, root), "variant", V1) == "on"


def test_set_switch_unknown_id_raises(tmp_path):
    root, reg = synced(tmp_path)
    with pytest.raises(ValueError):
        reg.set_switch(f"{TSLUG}__variant__nope", True, "x", root=root)


def test_set_switch_on_an_added_page(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", root=root)
    reg.set_switch(e["id"], False, "later", root=root)
    assert [request_id(r) for r in reg.requests(TSLUG, root=root)] == [OVERVIEW, SM, ID1, ID2]


def test_sync_of_a_programme_not_in_config_raises_and_writes_nothing(tmp_path):
    root = make_troot(tmp_path)
    with pytest.raises(ValueError):
        registry.sync("not-a-programme", root=root)
    assert not (root / "data/registry/not-a-programme.json").exists()


# ---------- 4. programme without iu.de pages ----------

NEW = {"slug": "brieftest", "name": "Brieftest", "degree": "M.A.",
       "hub_url": "https://www.iu.de/master/brieftest/"}


def _new_root(tmp_path, brief_text=None):
    root = make_root(tmp_path, [], extra_programme=NEW)
    if brief_text is not None:
        (root / "data/briefs").mkdir(parents=True, exist_ok=True)
        (root / "data/briefs/brieftest.yaml").write_text(brief_text, encoding="utf-8")
    return root


def test_programme_without_iu_pages_has_only_the_overview_then_add_page(tmp_path):
    root = _new_root(tmp_path, "programme: brieftest\nname: Brieftest\n")      # no `pages:`
    doc = registry.sync("brieftest", root=root)
    assert doc["programme"] == {"slug": "brieftest", "name": "Brieftest", "degree": "M.A.",
                                "origin": "request"}
    assert ids(doc["pages"]) == ["brieftest__overview"]
    assert doc["pages"][0]["parent"] is None and doc["pages"][0]["origin"] == {"kind": "request", "url": None}
    e = registry.add_page("brieftest__overview", "study_model", "fernstudium", model="Fernstudium",
                          root=root)
    assert e["parent"] == "brieftest__overview"
    got = registry.requests("brieftest", root=root)
    assert [(r["page_type"], r["scope"], r.get("model")) for r in got] == [
        ("overview", "", None), ("study_model", "fernstudium", "Fernstudium")]
    registry.sync("brieftest", root=root)                                       # kept
    assert ids(registry.pages("brieftest", root=root)) == ["brieftest__overview",
                                                           "brieftest__study_model__fernstudium"]


def test_programme_with_no_brief_at_all_also_gets_only_the_overview(tmp_path):
    root = _new_root(tmp_path)
    assert ids(registry.sync("brieftest", root=root)["pages"]) == ["brieftest__overview"]


def test_brief_pages_give_request_origin_without_url(tmp_path):
    brief = yaml.safe_dump({"programme": "brieftest", "pages": [
        {"layer": "study_model", "scope": "fernstudium", "model": "Fernstudium"},
        {"layer": "variant", "scope": "fernstudium/180-ects-de", "model": None}]})
    root = _new_root(tmp_path, brief)
    doc = registry.sync("brieftest", root=root)
    assert doc["programme"]["origin"] == "request"
    assert ids(doc["pages"]) == ["brieftest__overview", "brieftest__study_model__fernstudium",
                                 "brieftest__variant__fernstudium--180-ects-de"]
    assert [e["origin"] for e in doc["pages"][1:]] == [{"kind": "request", "url": None}] * 2
    assert doc["pages"][2]["parent"] == "brieftest__study_model__fernstudium"


# ---------- 5. build_tree end to end ----------

def test_build_tree_builds_an_added_page_and_records_it(tmp_path):
    from pipeline.build.command import build_tree
    layers = [e for e in TREE_LAYERS if e["scope"] != V2]          # V2 is not discovered ...
    root, reg = synced(tmp_path, layers)
    added = reg.add_page(SM, "variant", "120-ects-de", root=root)  # ... but added by the user
    assert added["id"] == ID2 and added["scope"] == V2
    rows = build_tree(TSLUG, EchoRunner(), root=root)
    assert ID2 in [r["request_id"] for r in rows] and not any(r.get("error") for r in rows)
    assert (R.output_dir(added["request"], root) / "default.html").exists()
    got = reg.get(ID2, root=root)
    assert got["build"] is not None and set(got["build"]) == BUILD_KEYS
    assert all(reg.get(i, root=root)["build"] is not None for i in (OVERVIEW, SM, ID1))
    tree = json.loads((root / "data/pages" / TSLUG / "tree.json").read_text(encoding="utf-8"))
    assert ID2 in [p["request_id"] for p in tree["pages"]]
    assert [p["request_id"] for p in tree["pages"]] == ids(reg.pages(TSLUG, root=root))
    assert ps.state(ps.load(TSLUG, root), "variant", V2) == "on"


def test_record_builds_equals_tree_json_values(tmp_path):
    from pipeline.build.command import build_tree
    root, reg = synced(tmp_path)
    build_tree(TSLUG, EchoRunner(), root=root)
    tree = json.loads((root / "data/pages" / TSLUG / "tree.json").read_text(encoding="utf-8"))
    for e, t in zip(reg.pages(TSLUG, root=root), tree["pages"]):
        assert e["id"] == t["request_id"] and t["built"] is True
        assert e["build"] == {"status": t["status"], "score": t["score"], "path": t["path"],
                              "built_at": e["build"]["built_at"], "stale": t["stale"],
                              "stale_reason": t["stale_reason"], "stale_sources": t["stale_sources"],
                              "rounds": e["build"]["rounds"], "report_path": e["build"]["report_path"]}
        folder = root / Path(t["path"]).parent
        rep = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        assert e["build"]["built_at"] == rep.get("built_at")                  # A8


def test_record_builds_page_without_report_stays_none(tmp_path):
    root, reg = synced(tmp_path)
    reg.record_builds(TSLUG, root=root)
    assert all(e["build"] is None for e in reg.pages(TSLUG, root=root))


def test_build_tree_skips_a_switched_off_page_and_it_has_no_build(tmp_path):
    from pipeline.build.command import build_tree
    root, reg = synced(tmp_path)
    reg.set_switch(ID1, False, "off", root=root)
    build_tree(TSLUG, EchoRunner(), root=root)
    assert reg.get(ID1, root=root)["build"] is None
    assert reg.get(ID2, root=root)["build"] is not None


# ---------- 6. decision log ----------

def test_add_page_logs_one_define_add_decision_with_evidence(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", reason="user wants it", who="user", root=root)
    hits = [d for d in decisions(root) if d["subject"] == f"page:{e['id']}" and d["action"] == "add"]
    assert len(hits) == 1
    d = hits[0]
    assert (d["step"], d["who"]) == ("define", "user")
    assert d["evidence"] == {"request_id": e["id"], "parent": SM}
    assert "user wants it" in d["reason"] or d["reason"]


# ---------- 7. read API ----------

def test_read_api_returns_plain_json(tmp_path):
    root, reg = synced(tmp_path)
    reg.add_page(SM, "variant", "60-ects-de", root=root)
    for obj in (reg.pages(TSLUG, root=root), reg.programmes(root=root),
                reg.requests(TSLUG, root=root), reg.children(SM, root=root),
                reg.get(SM, root=root), reg.sync(TSLUG, root=root)):
        assert json.loads(json.dumps(obj)) == obj


def test_read_api_returns_copies_not_the_stored_state(tmp_path):
    root, reg = synced(tmp_path)
    reg.get(SM, root=root)["scope"] = "hacked"
    reg.pages(TSLUG, root=root)[0]["id"] = "hacked"
    assert reg.get(SM, root=root)["scope"] == "fernstudium"
    assert reg.pages(TSLUG, root=root)[0]["id"] == OVERVIEW


def test_missing_registry_file_reads_as_empty(tmp_path):
    root = make_troot(tmp_path)
    assert registry.pages(TSLUG, root=root) == []
    assert registry.get(OVERVIEW, root=root) is None
    assert registry.get("never__heard", root=root) is None
    assert registry.children(OVERVIEW, root=root) == []
    assert not (root / "data/registry").exists()


def test_programmes_lists_all_config_programmes_and_writes_nothing(tmp_path):
    root = make_troot(tmp_path)
    got = registry.programmes(root=root)
    cfg = yaml.safe_load((root / "config/programmes.yaml").read_text(encoding="utf-8"))["programmes"]
    assert [(p["slug"], p["name"], p["degree"]) for p in got] == [
        (p["slug"], p["name"], p["degree"]) for p in cfg]
    assert all(set(p) == {"slug", "name", "degree", "origin", "synced", "broken"}
               and p["origin"] is None and p["synced"] is False for p in got)
    assert not (root / "data/registry").exists()
    registry.sync(TSLUG, root=root)
    assert {p["slug"]: p["origin"] for p in registry.programmes(root=root)}[TSLUG] == "iu.de"


def test_no_tree_gives_only_the_overview(tmp_path):
    root = make_troot(tmp_path, layers=None)
    doc = registry.sync(TSLUG, root=root)
    assert ids(doc["pages"]) == [OVERVIEW] and doc["programme"]["origin"] == "request"


def test_a_page_gone_from_discovery_is_kept_but_not_built(tmp_path):
    """Plant-style: a variant drops out of the layers file. The entry stays (history, decisions
    join on its id) but requests() and build_tree must not build it."""
    import json as _json
    from pipeline import registry
    from tests import registry_support as rs
    root = rs.make_troot(tmp_path)
    registry.sync(rs.TSLUG, root)
    path = root / f"data/sources/layers_{rs.TSLUG}.json"
    layers = _json.loads(path.read_text(encoding="utf-8"))
    gone = layers[-1]["scope"]
    path.write_text(_json.dumps(layers[:-1]), encoding="utf-8")
    data = registry.sync(rs.TSLUG, root)
    entry = next(e for e in data["pages"] if e["scope"] == gone)
    assert entry["in_discovery"] is False
    assert all(r["scope"] != gone for r in registry.requests(rs.TSLUG, root=root))


# ---------- IU · 1–3's additions: a broken file is never "no pages" ----------

def test_plant_a_broken_registry_file_never_reads_as_no_pages(tmp_path):
    from pipeline import registry
    from tests import registry_support as rs
    root = rs.make_troot(tmp_path)
    registry.sync(rs.TSLUG, root)
    (root / f"data/registry/{rs.TSLUG}.json").write_text("{not json", encoding="utf-8")
    for call in (lambda: registry.pages(rs.TSLUG, root=root),
                 lambda: registry.get(rs.OVERVIEW, root=root),
                 lambda: registry.children(rs.OVERVIEW, root=root),
                 lambda: registry.sync(rs.TSLUG, root)):
        with pytest.raises(registry.RegistryBroken):
            call()
    assert (root / f"data/registry/{rs.TSLUG}.json").read_text(encoding="utf-8") == "{not json"
    row = next(p for p in registry.programmes(root) if p["slug"] == rs.TSLUG)
    assert row["broken"] is True and row["synced"] is False


def test_build_carries_rounds_and_report_path(tmp_path):
    from pipeline import registry
    from pipeline.build.command import build_tree
    from tests import registry_support as rs
    from tests.test_phase5_offline import EchoRunner
    root = rs.make_troot(tmp_path)
    build_tree(rs.TSLUG, EchoRunner(), root=root)
    b = registry.get(rs.OVERVIEW, root=root)["build"]
    assert b["rounds"] >= 1 and (root / b["report_path"]).is_file()


# ---------- code review fixes ----------

def test_an_intake_page_found_by_discovery_stays_the_users(tmp_path):
    """Plant: sync re-labels a user-added page as discovery, so when discovery later drops
    it the page would silently stop building."""
    import json as _json
    from pipeline import registry
    from tests import registry_support as rs
    root = rs.make_troot(tmp_path)
    registry.sync(rs.TSLUG, root)
    e = registry.add_page(rs.SM, "variant", "neu-x", root=root)
    path = root / f"data/sources/layers_{rs.TSLUG}.json"
    layers = _json.loads(path.read_text(encoding="utf-8"))
    path.write_text(_json.dumps(layers + [{"layer": "variant", "scope": e["scope"],
                                           "url": "https://example.test/x/", "model": None}]),
                    encoding="utf-8")
    registry.sync(rs.TSLUG, root)
    path.write_text(_json.dumps(layers), encoding="utf-8")       # discovery drops it again
    registry.sync(rs.TSLUG, root)
    got = registry.get(e["id"], root=root)
    assert got["added_by"] == "intake" and registry.buildable(got)


def test_add_page_is_undone_when_logging_fails(tmp_path, monkeypatch):
    from pipeline import registry
    from tests import registry_support as rs
    root = rs.make_troot(tmp_path)
    registry.sync(rs.TSLUG, root)
    before = (root / f"data/registry/{rs.TSLUG}.json").read_bytes()
    import pipeline.decisions as d

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(d, "append_decision", boom)
    with pytest.raises(OSError):
        registry.add_page(rs.SM, "variant", "neu-y", root=root)
    assert (root / f"data/registry/{rs.TSLUG}.json").read_bytes() == before


def test_tree_json_shows_a_page_gone_from_discovery_as_gone_not_built(tmp_path):
    import json as _json
    from pipeline import registry
    from pipeline.build.command import build_tree, write_tree_index
    from tests import registry_support as rs
    from tests.test_phase5_offline import EchoRunner
    root = rs.make_troot(tmp_path)
    build_tree(rs.TSLUG, EchoRunner(), root=root)
    path = root / f"data/sources/layers_{rs.TSLUG}.json"
    layers = _json.loads(path.read_text(encoding="utf-8"))
    gone = layers[-1]["scope"]
    path.write_text(_json.dumps(layers[:-1]), encoding="utf-8")
    row = next(p for p in write_tree_index(rs.TSLUG, root=root)["pages"] if p["scope"] == gone)
    assert row["built"] is False and "no longer" in row["status"]


def test_the_registry_lock_serialises_writers(tmp_path):
    import threading
    import time
    from pipeline import registry
    from tests import registry_support as rs
    root = rs.make_troot(tmp_path)
    registry.sync(rs.TSLUG, root)
    order = []

    def hold():
        with registry._locked(rs.TSLUG, root):
            order.append("hold")
            time.sleep(0.3)
            order.append("release")
    t = threading.Thread(target=hold)
    t.start()
    time.sleep(0.05)
    registry.add_page(rs.SM, "variant", "neu-z", root=root)
    order.append("added")
    t.join()
    assert order == ["hold", "release", "added"]
    assert registry.get(f"{rs.TSLUG}__variant__fernstudium--neu-z", root=root)

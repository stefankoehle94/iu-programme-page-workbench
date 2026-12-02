"""Per-page switches in the tree build (the user approved 2026-12-02). Tests first.

Pinned (storage and state() live in pipeline/page_selection.py, tested in test_page_selection.py):
 B1 command.build_tree calls page_selection.seed(slug, layers, root) before planning (only when
    layers is not None), then builds the overview plus pages whose state is "on".
 B2 request.requests_for(slug, layers, page_types, *, shape="layered", selection=None):
    None = every page; a selection dict keeps the overview and pages whose state is "on".
    Pure: writes nothing.
 B3 links_for runs on the kept set only.
 B4 skipped pages are no error (no row with "error"/"broken_links"); one decision per build_tree
    call (step write, action skip, who pipeline, subject "pages", reason
    "skipped: <keys> (switched off / waits for the user's switch)",
    evidence {"off": [keys], "waits": [keys]}), only when something was skipped.
 B5 write_tree_index lists every page of the tree; skipped ones: built False, score None, status
    "switched off" / "waits for the user's switch".
 B6 a layer found after the seed waits. B7 exit code of `build --tree` stays 0.
 C  command.build summary starts with f"{request_id(req)}: " for a request.
Plants: tests/planted_errors/tree_switches/*.py define OFF and WAITS (page_selection keys).
"""
import copy
import json
import runpy
from pathlib import Path

import pytest

from pipeline import page_selection as ps
from pipeline.build import request as R
from pipeline.build.request import output_dir, request_id
from pipeline.decisions import load_decisions
from tests.test_page_tree import (PT, TFERN, TREE_LAYERS, TSLUG, V1, V2, _layers_file,  # noqa: F401
                                  _read, troot)
from tests.test_phase5_offline import EchoRunner

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "tree_switches"
K1, K2 = ps.key("variant", V1), ps.key("variant", V2)
KSM = ps.key("study_model", "fernstudium")
OFF_MSG = "switched off"
WAITS_MSG = "waits for the user's switch"


def _plant(name):
    return runpy.run_path(str(PLANT_DIR / f"{name}.py"))


@pytest.mark.parametrize("path", sorted(PLANT_DIR.glob("*.py")), ids=lambda p: p.stem)
def test_plant_files_say_what_they_plant(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and "Must" in first


def _skip_decisions(root):
    return [d for d in load_decisions(root / "data" / "decisions", TSLUG)
            if d.get("action") == "skip" and d.get("who") == "pipeline"]


def _ids(rows):
    return [e["request_id"] for e in rows if e["request_id"]]


def _built(root, scope_req):
    return (output_dir(scope_req, root) / "default.html").exists()


def _reqs():
    return R.requests_for(TSLUG, TREE_LAYERS, PT)


def _run(troot, layers=TREE_LAYERS, off=(), seed_layers=None):
    """Seed the selection (default: the layers as they are), switch pages off, build the tree."""
    from pipeline.build.command import build_tree
    _layers_file(troot, TSLUG, layers)
    ps.seed(TSLUG, TREE_LAYERS if seed_layers is None else seed_layers, troot)
    for k in off:
        t, scope = k.split(":", 1)
        ps.set_switch(TSLUG, t, scope, False, "test", troot, troot / "data" / "decisions")
    return build_tree(TSLUG, EchoRunner(), root=troot)


def _scenario(troot, name):
    p = _plant(name)
    if p["WAITS"]:     # the layers file has a page the seed has not seen
        return _run(troot, seed_layers=[x for x in TREE_LAYERS if x["scope"] != V2])
    return _run(troot, off=p["OFF"])


# ---------- B1 seeding and the default ----------

def test_build_tree_seeds_and_builds_every_page_when_all_are_on(troot):
    from pipeline.build.command import build_tree
    _layers_file(troot, TSLUG, TREE_LAYERS)
    rows = build_tree(TSLUG, EchoRunner(), root=troot)
    sel = ps.load(TSLUG, troot)
    assert set(sel["pages"]) == {KSM, K1, K2}
    assert all(v["build"] and v["who"] == "pipeline" for v in sel["pages"].values())
    assert _ids(rows) == [request_id(r) for r in _reqs()]
    assert all(_built(troot, r) for r in _reqs())
    assert _skip_decisions(troot) == []                 # nothing skipped: no decision


def test_build_tree_without_layers_does_not_seed(troot):
    from pipeline.build.command import build_tree
    build_tree(TSLUG, EchoRunner(), root=troot)
    assert not (troot / "data/page_selection" / f"{TSLUG}.json").exists()


# ---------- B1/B3/B4 a switched-off page ----------

def test_plant_switched_off_page_is_not_built_not_linked_no_error(troot):
    rows = _scenario(troot, "switched_off_page_is_built")
    by = {r["scope"]: r for r in _reqs()}
    assert not _built(troot, by[V2])
    assert all(_built(troot, by[s]) for s in ("", "fernstudium", V1))
    assert [e for e in rows if e.get("error") or e.get("broken_links")] == []
    assert request_id(by[V2]) not in _ids(rows)
    for s in ("fernstudium", V1):                      # nobody links the skipped page
        links = _read(output_dir(by[s], troot) / "page.json").get("links") or []
        assert request_id(by[V2]) not in [l["target"] for l in links]
        assert not any(V2.split("/")[-1] in l["href"] for l in links)
    ov = (troot / "data/pages" / TSLUG / "default.html").read_text(encoding="utf-8")
    assert V2.split("/")[-1] not in ov


def test_switched_off_logs_one_decision_with_keys(troot):
    _scenario(troot, "switched_off_page_is_built")
    (d,) = _skip_decisions(troot)
    assert d["step"] == "write" and d["subject"] == "pages"
    assert d["reason"].startswith("skipped: ") and K2 in d["reason"]
    assert d["reason"].endswith("(switched off / waits for the user's switch)")
    assert {k: d["evidence"][k] for k in ("off", "waits")} == {"off": [K2], "waits": []}
    assert d["evidence"]["request_ids"]  # STEP 7: every write decision names its pages


def test_a_second_build_tree_logs_its_own_single_decision(troot):
    from pipeline.build.command import build_tree
    _scenario(troot, "switched_off_page_is_built")
    build_tree(TSLUG, EchoRunner(), root=troot)
    assert len(_skip_decisions(troot)) == 2


def test_exit_code_is_0_when_pages_are_only_skipped(troot, monkeypatch):
    import pipeline.build.command as command
    import pipeline.llm as llm
    from pipeline.run import main
    _layers_file(troot, TSLUG, TREE_LAYERS)
    ps.seed(TSLUG, TREE_LAYERS, troot)
    ps.set_switch(TSLUG, "variant", V2, False, "t", troot, troot / "data/decisions")
    real = command.build_tree
    rows = []
    monkeypatch.setattr(command, "build_tree", lambda slug, runner, **k: rows.extend(
        real(slug, EchoRunner(), root=troot)) or rows)
    monkeypatch.setattr(llm, "cached_runner", lambda *a, **k: (lambda **kw: {}))
    assert main(["build", "--programme", TSLUG, "--tree"]) == 0
    assert [r for r in rows if r.get("error") or r.get("broken_links")] == []


# ---------- B6 a layer found after the seed waits ----------

def test_plant_layer_found_after_the_seed_waits_and_is_not_built(troot):
    rows = _scenario(troot, "new_layer_after_seed")
    by = {r["scope"]: r for r in _reqs()}
    assert not _built(troot, by[V2])
    assert request_id(by[V2]) not in _ids(rows)
    assert [e for e in rows if e.get("error")] == []
    (d,) = _skip_decisions(troot)
    assert {k: d["evidence"][k] for k in ("off", "waits")} == {"off": [], "waits": [K2]}
    assert d["evidence"]["request_ids"]  # STEP 7: every write decision names its pages
    assert ps.state(ps.load(TSLUG, troot), "variant", V2) == "waits"   # seed never turns it on


def test_off_and_waits_are_told_apart_in_one_decision(troot):
    layers = TREE_LAYERS + [{"layer": "variant", "scope": "fernstudium/90-ects-de",
                             "url": "https://x.test/9", "model": None}]
    _run(troot, layers=layers, off=[K1], seed_layers=TREE_LAYERS)
    (d,) = _skip_decisions(troot)
    assert {k: d["evidence"][k] for k in ("off", "waits")} == {"off": [K1], "waits": [ps.key("variant", "fernstudium/90-ects-de")]}
    assert d["evidence"]["request_ids"]  # STEP 7: every write decision names its pages


# ---------- B5 tree.json lists every page ----------

def test_tree_index_lists_all_pages_and_marks_the_skipped(troot):
    _scenario(troot, "switched_off_page_is_built")
    pages = {p["scope"]: p for p in _read(troot / "data/pages" / TSLUG / "tree.json")["pages"]}
    assert set(pages) == {"", "fernstudium", V1, V2}
    assert pages[V2]["built"] is False and pages[V2]["score"] is None
    assert pages[V2]["status"] == OFF_MSG
    for s in ("", "fernstudium", V1):
        assert pages[s]["built"] is True and pages[s]["score"] is not None


def test_tree_index_marks_a_waiting_page(troot):
    _scenario(troot, "new_layer_after_seed")
    pages = {p["scope"]: p for p in _read(troot / "data/pages" / TSLUG / "tree.json")["pages"]}
    assert pages[V2]["built"] is False and pages[V2]["score"] is None
    assert pages[V2]["status"] == WAITS_MSG


def test_tree_index_stale_report_of_a_switched_off_page_is_not_shown_as_built(troot):
    from pipeline.build.command import build_tree
    _run(troot)                                              # everything built once
    ps.set_switch(TSLUG, "variant", V2, False, "t", troot, troot / "data/decisions")
    build_tree(TSLUG, EchoRunner(), root=troot)
    pages = {p["scope"]: p for p in _read(troot / "data/pages" / TSLUG / "tree.json")["pages"]}
    assert pages[V2]["built"] is False and pages[V2]["score"] is None
    assert pages[V2]["status"] == OFF_MSG


def test_write_tree_index_alone_reads_the_selection(troot):
    from pipeline.build.command import write_tree_index
    _layers_file(troot, TSLUG, TREE_LAYERS)
    ps.seed(TSLUG, TREE_LAYERS, troot)
    ps.set_switch(TSLUG, "variant", V1, False, "t", troot, troot / "data/decisions")
    idx = write_tree_index(TSLUG, root=troot)
    st = {p["scope"]: p["status"] for p in idx["pages"]}
    assert st[V1] == OFF_MSG and len(idx["pages"]) == 4


# ---------- B2/B3 requests_for with a selection ----------

def _sel(**states):
    return {"pages": {k: {"build": v, "who": "user", "at": "x", "reason": ""}
                      for k, v in states.items()}}


def test_requests_for_without_selection_is_every_page():
    assert len(R.requests_for(TSLUG, TREE_LAYERS, PT)) == 4
    assert R.requests_for(TSLUG, TREE_LAYERS, PT, selection=None) == R.requests_for(
        TSLUG, TREE_LAYERS, PT)


def test_requests_for_keeps_overview_and_on_pages_only():
    sel = _sel(**{KSM: True, K1: True, K2: False})
    reqs = R.requests_for(TSLUG, TREE_LAYERS, PT, selection=sel)
    assert [(r["page_type"], r["scope"]) for r in reqs] == [
        ("overview", ""), ("study_model", "fernstudium"), ("variant", V1)]


def test_requests_for_page_without_entry_waits_and_overview_stays():
    reqs = R.requests_for(TSLUG, TREE_LAYERS, PT, selection={"pages": {}})
    assert [r["page_type"] for r in reqs] == ["overview"]


def test_requests_for_is_pure_and_does_not_mutate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    layers, sel = copy.deepcopy(TREE_LAYERS), _sel(**{KSM: True, K1: False, K2: True})
    before = copy.deepcopy(sel)
    R.requests_for(TSLUG, layers, PT, selection=sel)
    assert layers == TREE_LAYERS and sel == before
    assert list(tmp_path.iterdir()) == []


def test_links_for_on_the_kept_set_has_no_link_to_a_skipped_page():
    reqs = R.requests_for(TSLUG, TREE_LAYERS, PT, selection=_sel(**{KSM: True, K1: True, K2: False}))
    links = R.links_for(reqs, "Baumtest")
    skipped = request_id(next(r for r in R.requests_for(TSLUG, TREE_LAYERS, PT)
                              if r["scope"] == V2))
    assert skipped not in links
    assert all(l["target"] != skipped for ls in links.values() for l in ls)


# ---------- C summary line names the page ----------

def test_build_summary_starts_with_the_request_id_for_a_request(troot):
    from pipeline.build.command import build
    req = next(r for r in _reqs() if r["scope"] == V1)
    _, summary = build(TSLUG, EchoRunner(), root=troot, request=req)
    assert summary.startswith(f"{request_id(req)}: ")


def test_build_summary_of_the_overview_keeps_the_slug(troot):
    from pipeline.build.command import build
    _, summary = build(TSLUG, EchoRunner(), root=troot)
    assert summary.startswith(f"{TSLUG}: ")

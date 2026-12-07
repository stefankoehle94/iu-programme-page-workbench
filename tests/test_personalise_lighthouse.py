"""Personalisation Part B3: no layout shift on resolved views (pipeline/lighthouse.py views,
pipeline/checks/lighthouse.py check_no_layout_shift). Lighthouse is always a stub: no real Chrome.
Fixtures only (tests/planted_errors), page files in tmp_path."""
import json
import re
from pathlib import Path

import pytest

from pipeline.checks.lighthouse import check_no_layout_shift, load_result
from pipeline.checks.text import status
from pipeline.lighthouse import (audit_pages, built_pages, load_lighthouse_config,
                                 lighthouse_views)
from tests.evals.check_cases import good_page
from tests.test_personalise_view_checks import with_variants

GOOD = json.loads((Path(__file__).parent / "planted_errors" / "lighthouse" / "good.json")
                  .read_text(encoding="utf-8"))
NOW = "2026-12-06T10:00:00Z"


@pytest.fixture(scope="module")
def cfg():
    return load_lighthouse_config()


def _lhr(cls):
    out = json.loads(json.dumps(GOOD))
    out["audits"]["cumulative-layout-shift"]["numericValue"] = cls
    return out


def stub(cls_by_view=None, default=0.0):
    """A `run` stub: CLS by view file name in the URL (e.g. 'cost-comparing'), else `default`."""
    calls = []

    def run(args, timeout, chrome):
        url = args[0]
        calls.append(url)
        m = re.search(r"/\.views/([^/]+)\.html$", url)
        name = m.group(1) if m else "page"
        return 0, json.dumps(_lhr((cls_by_view or {}).get(name, default)))
    run.calls = calls
    return run


def build(tmp_path, page, rel=""):
    folder = tmp_path / "data" / "pages" / "prog-a" / rel
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "page.json").write_text(json.dumps(page), encoding="utf-8")
    (folder / "default.html").write_text("<html>default</html>", encoding="utf-8")
    return folder


def audit(tmp_path, cfg, run):
    return audit_pages(tmp_path, cfg, pages=built_pages(tmp_path), base_url="http://h",
                       run=run, chrome="c", now=NOW)[0]


def variants_page(interests=("default", "cost", "no_abitur")):
    return with_variants(good_page(), arms=False, interests=interests)


# ---- which views ------------------------------------------------------------

def test_picks_three_spread_views(cfg):
    assert lighthouse_views(variants_page(), 3, cfg) == [
        ("default", "exploring"), ("cost", "comparing"), ("no_abitur", "deciding")]


def test_no_served_interest_uses_default_for_all_three(cfg):
    page = variants_page(interests=("default",))
    assert lighthouse_views(page, 3, cfg) == [
        ("default", "exploring"), ("default", "comparing"), ("default", "deciding")]


def test_one_served_interest_is_first_and_last(cfg):
    page = variants_page(interests=("default", "cost"))
    assert lighthouse_views(page, 3, cfg) == [
        ("default", "exploring"), ("cost", "comparing"), ("cost", "deciding")]


def test_page_without_variants_is_only_its_own_view(cfg):
    assert lighthouse_views(good_page(), 3, cfg) == [("default", "exploring")]


def test_n_limits_the_views(cfg):
    assert lighthouse_views(variants_page(), 1, cfg) == [("default", "exploring")]


# ---- the audit ----------------------------------------------------------------

def test_audit_writes_cls_per_view_and_form_factor(tmp_path, cfg):
    build(tmp_path, variants_page())
    doc = audit(tmp_path, cfg, stub({"cost-comparing": 0.05}))
    assert set(doc["views"]) == {"default-exploring", "cost-comparing", "no_abitur-deciding"}
    for v in doc["views"].values():
        assert set(v["results"]) == {"mobile", "desktop"}
    assert doc["views"]["cost-comparing"]["results"]["mobile"]["metrics"]["cls"] == 0.05
    on_disk = json.loads((tmp_path / "data/pages/prog-a/lighthouse.json").read_text("utf-8"))
    assert on_disk["views"].keys() == doc["views"].keys()


def test_extra_views_are_rendered_into_a_dot_folder_next_to_the_page(tmp_path, cfg):
    folder = build(tmp_path, variants_page())
    run = stub()
    audit(tmp_path, cfg, run)
    assert (folder / ".views" / "cost-comparing.html").is_file()
    assert (folder / ".views" / "no_abitur-deciding.html").is_file()
    assert any("/.views/cost-comparing.html" in u for u in run.calls)
    assert built_pages(tmp_path) == built_pages(tmp_path)     # the dot folder is never a page
    assert [p["rel"] for p in built_pages(tmp_path)] == [""]
    # nothing written outside the page's own folder
    written = {p for p in tmp_path.rglob("*") if p.is_file()}
    assert all(folder in p.parents for p in written)


def test_page_without_variants_is_audited_as_before(tmp_path, cfg):
    folder = build(tmp_path, good_page())
    run = stub()
    doc = audit(tmp_path, cfg, run)
    assert "views" not in doc and not (folder / ".views").exists()
    assert len(run.calls) == len(cfg["form_factors"])


def test_a_view_that_cannot_be_rendered_is_an_error_not_a_score(tmp_path, cfg, monkeypatch):
    build(tmp_path, variants_page())
    import pipeline.personalise.resolve as rs
    real = rs.resolve

    def boom(page, interest, stage, arms=None):
        if interest == "cost":
            raise ValueError("no")
        return real(page, interest, stage, arms)
    monkeypatch.setattr(rs, "resolve", boom)
    doc = audit(tmp_path, cfg, stub())
    assert "error" in doc["views"]["cost-comparing"]["results"]["mobile"]
    assert status(check_no_layout_shift(doc | {"current_page_sha256": doc["page_sha256"]}, cfg)) \
        == "not_run"


# ---- the check ----------------------------------------------------------------

def _doc(tmp_path, cfg, cls_by_view=None):
    folder = build(tmp_path, variants_page())
    audit(tmp_path, cfg, stub(cls_by_view))
    return load_result(folder)


def test_cls_over_threshold_fails_and_names_view_and_form_factor(tmp_path, cfg):
    r = check_no_layout_shift(_doc(tmp_path, cfg, {"cost-comparing": 0.2}), cfg)
    assert status(r) == "fail" and r.kind == "gate" and r.name == "no_layout_shift"
    text = " ".join(r.issues)
    assert "cost" in text and "comparing" in text and "mobile" in text and "0.2" in text
    assert "no_abitur" not in text


def test_all_views_at_or_below_threshold_pass(tmp_path, cfg):
    r = check_no_layout_shift(_doc(tmp_path, cfg, {"cost-comparing": 0.1}), cfg)
    assert status(r) == "pass" and r.input["views"] == 3


def test_threshold_comes_from_config(tmp_path, cfg):
    doc = _doc(tmp_path, cfg, {"cost-comparing": 0.05})
    strict = {**cfg, "thresholds": {**cfg["thresholds"], "cls": 0.01}}
    assert status(check_no_layout_shift(doc, strict)) == "fail"


def test_missing_cls_is_not_run(tmp_path, cfg):
    doc = _doc(tmp_path, cfg)
    doc["views"]["cost-comparing"]["results"]["desktop"]["metrics"]["cls"] = None
    r = check_no_layout_shift(doc, cfg)
    assert status(r) == "not_run" and "cost" in r.issues[0]


def test_lighthouse_error_in_a_view_is_not_run(tmp_path, cfg):
    doc = _doc(tmp_path, cfg)
    doc["views"]["no_abitur-deciding"]["results"]["mobile"] = {"form_factor": "mobile",
                                                               "error": "Lighthouse exited with 1"}
    assert status(check_no_layout_shift(doc, cfg)) == "not_run"


def test_no_result_or_no_views_or_no_threshold_is_not_run(tmp_path, cfg):
    doc = _doc(tmp_path, cfg)
    assert status(check_no_layout_shift(None, cfg)) == "not_run"
    assert status(check_no_layout_shift({**doc, "views": {}}, cfg)) == "not_run"
    no_views = {k: v for k, v in doc.items() if k != "views"}
    assert status(check_no_layout_shift(no_views, cfg)) == "not_run"
    assert status(check_no_layout_shift(doc, {**cfg, "thresholds": {}})) == "not_run"


def test_stale_result_is_not_run(tmp_path, cfg):
    folder = tmp_path / "data/pages/prog-a"
    doc = _doc(tmp_path, cfg)
    (folder / "default.html").write_text("<html>changed</html>", encoding="utf-8")
    assert status(check_no_layout_shift(load_result(folder), cfg)) == "not_run"
    assert doc  # the earlier result existed


def test_lighthouse_scores_stay_score_kind(cfg):
    assert cfg["check_kind"] == "score"


# ---- the audit server serves the views ---------------------------------------

def _get(url):
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, ""


def test_server_serves_rendered_views_and_nothing_else(tmp_path):
    from pipeline.lighthouse import _LocalServer
    folder = tmp_path / "data/pages/abc"
    (folder / ".views").mkdir(parents=True)
    (folder / ".views" / "cost-comparing.html").write_text("view", encoding="utf-8")
    (folder / ".views" / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "secret.html").write_text("secret", encoding="utf-8")
    with _LocalServer(tmp_path) as base:
        assert _get(f"{base}/audit/abc/.views/cost-comparing.html") == (200, "view")
        for bad in ("/audit/abc/.views/notes.txt", "/audit/abc/.views/..%2F..%2Fsecret.html",
                    "/audit/abc/.views/../../../secret.html", "/audit/abc/.views/nope-x.html",
                    "/audit/abc/.hidden/cost-comparing.html"):
            assert _get(base + bad)[0] == 404, bad


# ---- wiring: the build report and the Workbench -------------------------------


# ---- fix round 1 ---------------------------------------------------------------

def test_unsafe_interest_or_stage_is_an_error_and_writes_nothing_outside_dot_views(tmp_path, cfg):
    page = variants_page()
    page["variants"]["slots"]["hero_hook"]["alternatives"]["../../x"] = {"text": "evil"}
    folder = build(tmp_path, page)
    doc = audit(tmp_path, cfg, stub())
    bad = [v for v in doc["views"].values() if v["interest"] == "../../x"]
    assert bad and all("error" in r for v in bad for r in v["results"].values())
    written = {p for p in tmp_path.rglob("*") if p.is_file()}
    assert all(folder in p.parents for p in written)
    assert not list(tmp_path.glob("**/x*.html")) and not (tmp_path / "x-comparing.html").exists()
    assert status(check_no_layout_shift({**doc, "current_page_sha256": doc["page_sha256"]}, cfg)) \
        == "not_run"


def test_corrupt_view_entry_is_not_run_not_a_crash(tmp_path, cfg):
    doc = _doc(tmp_path, cfg)
    doc["views"]["cost-comparing"] = "garbage"
    doc["views"]["no_abitur-deciding"] = {"results": 5}
    r = check_no_layout_shift(doc, cfg)
    assert status(r) == "not_run" and "unreadable" in " ".join(r.issues)


def test_changed_variants_make_the_result_stale(tmp_path, cfg):
    folder = tmp_path / "data/pages/prog-a"
    _doc(tmp_path, cfg)
    page = json.loads((folder / "page.json").read_text("utf-8"))
    page["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]["text"] = "A much longer hook"
    (folder / "page.json").write_text(json.dumps(page), encoding="utf-8")
    r = check_no_layout_shift(load_result(folder), cfg)
    assert status(r) == "not_run" and "stale" in r.issues[0]


def test_workbench_row_maps_an_unknown_status_to_not_run_and_follows_the_catalogue(tmp_path, cfg):
    from app.page_checks import check_rows, collapse
    from pipeline.build.inputs import load_build_config
    doc = _doc(tmp_path, cfg)
    bcfg = load_build_config()
    cfg = {**cfg, "enabled": True}           # the shipped config has Lighthouse switched off
    rows = collapse([r for r in check_rows({}, doc, cfg, has_variants=True)
                     if r["name"] != "build_checks"], bcfg)
    assert not [r for r in rows if r.get("name") == "no_layout_shift"]        # passes: hidden
    bad = json.loads(json.dumps(doc))
    bad["views"]["cost-comparing"]["results"]["mobile"]["metrics"]["cls"] = 0.2
    shown = [r for r in collapse([r for r in check_rows({}, bad, cfg, has_variants=True)
                                  if r["name"] != "build_checks"], bcfg)
             if r.get("name") == "no_layout_shift"]
    assert shown and shown[0]["status"] == "fail"


# the release gate: wired through recheck_page and lighthouse_fix on the demo page

def _variants_demo(tmp_path):
    from tests.fixtures import demo_root as demo
    root = demo.build_demo_root(tmp_path / "root")
    pid = f"{demo.SLUG}__overview"
    folder = root / "data" / "pages" / demo.SLUG
    page = json.loads((folder / "page.json").read_text("utf-8"))
    page = with_variants(page, arms=False)
    (folder / "page.json").write_text(json.dumps(page), encoding="utf-8")
    return root, pid, folder, demo.SLUG


def _fake_audit(cls_by_view):
    def audit(root, slug, rel, cfg):
        folder = root / "data/pages" / slug / rel if rel else root / "data/pages" / slug
        audit_pages(root, cfg, pages=[{"slug": slug, "rel": rel}], base_url="http://h",
                    run=stub(cls_by_view), chrome="c", now=NOW)
    return audit


def _open_blocks(root, slug):
    from pipeline.decisions import load_decisions, open_exceptions
    return [e for e in open_exceptions(load_decisions(root / "data" / "decisions", slug))
            if e.get("exception_kind") == "release_blocked"]


def test_recheck_with_layout_shift_turns_the_page_into_an_exception(tmp_path):
    from pipeline.build import command
    root, pid, folder, slug = _variants_demo(tmp_path)
    assert json.loads((folder / "report.json").read_text("utf-8"))["status"] == "auto_released"
    out = command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    assert "no_layout_shift" in out["failed"]
    rep = json.loads((folder / "report.json").read_text("utf-8"))
    assert rep["status"] == "exception" and rep["decision"]["blocked_by"] == "no_layout_shift"
    item = next(i for i in rep["open_checks"] if i["name"] == "no_layout_shift")
    assert "cost" in item["why_not_fixed"] and "mobile" in item["why_not_fixed"]
    assert item["user_action"]["button"] == "run_lighthouse"
    card = _open_blocks(root, slug)
    assert len(card) == 1 and "cost" in card[0]["reason"] and "mobile" in card[0]["reason"]
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    assert len(_open_blocks(root, slug)) == 1               # no duplicate card


def test_publish_refuses_a_layout_shift_exception(tmp_path):
    from app.refresh_view import version_ready
    from pipeline.build import command
    from pipeline.decisions import load_decisions, open_exceptions
    root, pid, folder, slug = _variants_demo(tmp_path)
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    version = folder / "versions" / "v1"
    version.mkdir(parents=True)
    (version / "report.json").write_text(json.dumps({"status": "auto_released"}), encoding="utf-8")
    exc = open_exceptions(load_decisions(root / "data" / "decisions", slug))
    ok, reasons = version_ready(root, slug, "v1", exc, {"id": "none"})
    assert not ok and any("layout shift" in r.lower() for r in reasons)


def test_recheck_with_all_views_ok_stays_released_and_a_pass_lifts_a_block(tmp_path):
    from pipeline.build import command
    root, pid, folder, slug = _variants_demo(tmp_path)
    command.recheck_page(pid, root=root, audit=_fake_audit({}))
    assert json.loads((folder / "report.json").read_text("utf-8"))["status"] == "auto_released"
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.05}))
    rep = json.loads((folder / "report.json").read_text("utf-8"))
    assert rep["status"] == "auto_released" and "blocked_by" not in rep["decision"]
    assert not _open_blocks(root, slug)


def test_not_run_does_not_block_and_does_not_release(tmp_path):
    from pipeline.build import command

    def no_chrome(root, slug, rel, cfg):
        raise RuntimeError("Chrome not found")
    root, pid, folder, slug = _variants_demo(tmp_path)
    out = command.recheck_page(pid, root=root, audit=no_chrome)
    assert "no_layout_shift" in out["not_run"]
    assert json.loads((folder / "report.json").read_text("utf-8"))["status"] == "auto_released"


def test_recheck_of_a_page_without_variations_has_no_layout_shift_check(tmp_path):
    from pipeline.build import command
    from tests.fixtures import demo_root as demo
    root = demo.build_demo_root(tmp_path / "root")
    pj = root / "data" / "pages" / demo.SLUG / "page.json"
    page = json.loads(pj.read_text("utf-8"))
    page.pop("variants", None)
    pj.write_text(json.dumps(page), encoding="utf-8")
    out = command.recheck_page(f"{demo.SLUG}__overview", root=root, audit=_fake_audit({}))
    assert "no_layout_shift" not in {c["name"] for c in out["checks"]}


def test_lighthouse_fix_with_layout_shift_blocks_the_release(tmp_path):
    from pipeline.build import command
    from tests.test_phase5_offline import EchoRunner
    root, pid, folder, slug = _variants_demo(tmp_path)
    out = command.lighthouse_fix(pid, EchoRunner(), root=root,
                                 audit=_fake_audit({"cost-comparing": 0.2}))
    rep = json.loads((folder / "report.json").read_text("utf-8"))
    assert rep["lighthouse"]["no_layout_shift"]["status"] == "fail"
    assert rep["status"] == "exception" and rep["decision"]["blocked_by"] == "no_layout_shift"
    assert len(_open_blocks(root, slug)) == 1 and out["request_id"] == pid


def test_layout_row_follows_the_variants_block_not_the_lighthouse_result():
    """The gate has a row on every page with a variants block (not run when it was never audited
    on its views, also with no Lighthouse result at all), and none on a page without."""
    from app.page_checks import check_rows
    cfg = load_lighthouse_config()
    for lh in (None, {"results": {}}, {"results": {}, "views": {}}):
        row = next(r for r in check_rows({}, lh, cfg, has_variants=True) if r["name"] == "no_layout_shift")
        assert row["status"] == "not_run"
    assert "no_layout_shift" not in [r["name"] for r in check_rows({}, {"results": {}}, cfg)]


# ---- fix round 2: the gate restores the earlier decision -----------------------

def _set_report(folder, **kw):
    rp = folder / "report.json"
    rep = json.loads(rp.read_text("utf-8"))
    rep.update(kw)
    rp.write_text(json.dumps(rep), encoding="utf-8")


def test_layout_pass_does_not_release_a_page_blocked_for_another_reason(tmp_path):
    from pipeline.build import command
    root, pid, folder, slug = _variants_demo(tmp_path)
    other = {"status": "exception", "blocked_by": ["tone_voice"], "reason": "tone failed"}
    _set_report(folder, status="exception", decision=other)
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    rep = json.loads((folder / "report.json").read_text("utf-8"))
    assert rep["status"] == "exception" and rep["decision"] == other      # not overwritten
    assert any(i["name"] == "no_layout_shift" for i in rep["open_checks"])
    assert len(_open_blocks(root, slug)) == 1
    command.recheck_page(pid, root=root, audit=_fake_audit({}))
    rep = json.loads((folder / "report.json").read_text("utf-8"))
    assert rep["status"] == "exception" and rep["decision"] == other
    assert "layout_shift_block" not in rep and not _open_blocks(root, slug)


def test_layout_pass_restores_the_whole_released_decision(tmp_path):
    from pipeline.build import command
    root, pid, folder, slug = _variants_demo(tmp_path)
    before = json.loads((folder / "report.json").read_text("utf-8"))
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    command.recheck_page(pid, root=root, audit=_fake_audit({}))
    after = json.loads((folder / "report.json").read_text("utf-8"))
    assert after["status"] == before["status"] == "auto_released"
    assert after.get("decision") == before.get("decision")


def test_a_changed_finding_replaces_the_card_never_piles_up(tmp_path):
    from pipeline.build import command
    root, pid, folder, slug = _variants_demo(tmp_path)
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.4}))
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.3}))
    cards = _open_blocks(root, slug)
    assert len(cards) == 1 and "0.3" in cards[0]["reason"]


def test_malformed_report_and_decision_entries_do_not_crash(tmp_path):
    from pipeline.build.command import apply_layout_shift_gate
    from pipeline.build.gates import not_run
    from pipeline.checks.text import CheckResult
    from pipeline.decisions import append_decision
    d = tmp_path / "dec"
    append_decision(d, "s", step="write", subject="run:write", action="exception",
                    exception_kind="release_blocked", reason="x", evidence={})
    fail = CheckResult("no_layout_shift", "gate", False, None, ["view cost × comparing (mobile): 0.2"])
    rep = {"status": "auto_released", "decision": "oops", "open_checks": ["junk", None, {"x": 1}],
           "layout_shift_block": "junk"}
    assert apply_layout_shift_gate(rep, fail, "s", "pid", "r.json", d, {}) is True
    assert rep["status"] == "exception" and "junk" in rep["open_checks"]
    ok = CheckResult("no_layout_shift", "gate", True, None, [])
    assert apply_layout_shift_gate(rep, ok, "s", "pid", "r.json", d, {}) is True
    assert rep["status"] == "auto_released"
    nr = not_run("no_layout_shift", "gate", "no data", {"views": 0})
    # not run (task F B): the page keeps its status; the "Layout not checked" line and card say so
    rep2 = {"status": "auto_released"}
    assert apply_layout_shift_gate(rep2, nr, "s", "pid", "r.json", d, {}) is True
    assert rep2["status"] == "auto_released" and "layout_shift_block" not in rep2
    assert apply_layout_shift_gate(rep2, nr, "s", "pid", "r.json", d, {}) is False   # nothing new


def test_a_layout_pass_after_a_rebuild_resolves_the_orphan_card_and_publish_is_allowed(tmp_path):
    """A rebuild writes a fresh report without layout_shift_block; the card it left must still
    be resolved by the next passing audit, or publish stays refused."""
    from app.refresh_view import version_ready
    from pipeline.build import command
    from pipeline.decisions import load_decisions, open_exceptions
    root, pid, folder, slug = _variants_demo(tmp_path)
    command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    assert len(_open_blocks(root, slug)) == 1
    rep = json.loads((folder / "report.json").read_text("utf-8"))
    for k in ("layout_shift_block", "open_checks"):          # what build() writes: none of the block
        rep.pop(k, None)
    rep["status"] = "auto_released"
    rep["decision"] = {"status": "auto_released"}
    (folder / "report.json").write_text(json.dumps(rep), encoding="utf-8")
    command.recheck_page(pid, root=root, audit=_fake_audit({}))
    assert not _open_blocks(root, slug)
    version = folder / "versions" / "v1"
    version.mkdir(parents=True)
    (version / "report.json").write_text(json.dumps({"status": "auto_released"}), encoding="utf-8")
    exc = open_exceptions(load_decisions(root / "data" / "decisions", slug))
    assert version_ready(root, slug, "v1", exc, {"id": "none"})[0]
    assert json.loads((folder / "report.json").read_text("utf-8"))["status"] == "auto_released"


def test_audit_decides_the_layout_row_over_the_not_run_member_the_build_wrote():
    """The build writes a not_run no_layout_shift member into its Variations group; a per-view
    audit of the page replaces it: pass collapses hidden, fail shows as fail."""
    from app.page_checks import check_rows, collapse
    from pipeline.build.inputs import load_build_config
    cfg, bcfg = load_lighthouse_config(), load_build_config()
    rep = {"kept_round": 1, "rounds": [{"gates": [{"name": "du", "status": "pass"}], "groups": [
        {"key": "variations", "checks": [{"name": "no_layout_shift", "members": [
            {"name": "no_layout_shift", "status": "not_run"}]}]}]}]}
    views = lambda cls: {"cost-comparing": {"interest": "cost", "stage": "comparing", "results": {
        ff: {"metrics": {"cls": cls}} for ff in cfg["form_factors"]}}}
    ok = {"results": {}, "views": views(0.0)}
    bad = {"results": {}, "views": views(0.5)}
    def shown(lh):
        rows = check_rows(rep, lh, cfg, has_variants=True)
        assert [r["status"] for r in rows if r["name"] == "no_layout_shift"].__len__() == 1
        return [r for r in collapse(rows, bcfg) if r.get("name") == "no_layout_shift"]
    assert shown(ok) == []                                     # pass: hidden, not "not run"
    assert shown(bad)[0]["status"] == "fail"


def test_lighthouse_views_are_rendered_with_the_server_moves(tmp_path, cfg, monkeypatch):
    import pipeline.build.render as R
    seen = []
    real = R.render
    monkeypatch.setattr(R, "render", lambda v, *a, **k: seen.append(v["view"].get("moves")) or real(v, *a, **k))
    build(tmp_path, variants_page())
    audit(tmp_path, cfg, stub())
    assert seen and all(m for m in seen)

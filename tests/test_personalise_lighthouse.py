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

def test_recheck_runs_the_gate_only_for_a_page_with_variants():
    from app.page_checks import check_rows
    cfg = load_lighthouse_config()
    res = {"results": {}, "views": {}}
    names = [r["name"] for r in check_rows({}, res, cfg)]
    assert "no_layout_shift" in names                    # present (not run), never silently absent
    row = next(r for r in check_rows({}, res, cfg) if r["name"] == "no_layout_shift")
    assert row["status"] == "not_run"
    assert "no_layout_shift" not in [r["name"] for r in check_rows({}, {"results": {}}, cfg)]

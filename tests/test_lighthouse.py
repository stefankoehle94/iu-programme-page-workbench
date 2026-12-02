"""Lighthouse support: config, Chrome lookup, page discovery, summary, runner, check."""
import json
from pathlib import Path

import pytest

from pipeline.checks.lighthouse import check_lighthouse, load_result
from pipeline.checks.text import status
from pipeline.lighthouse import (audit_one, audit_pages, built_pages, find_chrome,
                                 load_lighthouse_config, summarize)

FIX = Path(__file__).resolve().parent / "planted_errors" / "lighthouse"
NOW = "2026-12-02T10:00:00Z"


@pytest.fixture(scope="module")
def cfg():
    return load_lighthouse_config()


def lhr(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def summary(name, cfg, ff="mobile"):
    s = summarize(lhr(name), cfg)
    s["form_factor"] = ff
    return s


def result_of(cfg, **by_ff):
    return {"page": {"slug": "prog-a", "rel": ""}, "audited_at": NOW, "label": "built page",
            "results": by_ff}


def good_result(cfg):
    return result_of(cfg, mobile=summary("good.json", cfg), desktop=summary("good.json", cfg, "desktop"))


# ---- config ---------------------------------------------------------------

def test_config_loads_expected_keys(cfg):
    """The shipped config has form factors, categories, thresholds and check kind."""
    assert cfg["form_factors"] == ["mobile", "desktop"]
    assert set(cfg["thresholds"]) >= {"performance", "accessibility", "best-practices", "seo",
                                      "lcp_ms", "cls", "tbt_ms"}
    assert cfg["check_kind"] in ("gate", "score")


def test_config_loads_from_given_path(tmp_path):
    """load_lighthouse_config reads the path it is given."""
    p = tmp_path / "l.yaml"
    p.write_text("form_factors: [mobile]\ncategories: [seo]\n", encoding="utf-8")
    assert load_lighthouse_config(p)["categories"] == ["seo"]


# ---- find_chrome ----------------------------------------------------------

def test_find_chrome_env_wins(tmp_path, cfg):
    """CHROME_PATH is used when the file exists."""
    exe = tmp_path / "chrome"
    exe.write_text("x")
    assert find_chrome({**cfg, "chrome_globs": []}, env={"CHROME_PATH": str(exe)}) == str(exe)


def test_find_chrome_env_missing_file_falls_back_to_glob(tmp_path, cfg):
    """A CHROME_PATH that does not exist is ignored; the glob is used."""
    exe = tmp_path / "pw" / "chromium-1" / "chrome"
    exe.parent.mkdir(parents=True)
    exe.write_text("x")
    c = {**cfg, "chrome_globs": [str(tmp_path / "pw" / "chromium-*" / "chrome")]}
    assert find_chrome(c, env={"CHROME_PATH": str(tmp_path / "nope")}) == str(exe)


def test_find_chrome_none_when_nothing_found(tmp_path, cfg):
    """No env and no glob match gives None."""
    c = {**cfg, "chrome_globs": [str(tmp_path / "none-*" / "chrome")]}
    assert find_chrome(c, env={}) is None


def test_find_chrome_expands_tilde(tmp_path, monkeypatch, cfg):
    """A ~ in a glob is expanded to the home folder."""
    monkeypatch.setenv("HOME", str(tmp_path))
    exe = tmp_path / ".cache" / "chromium-9" / "chrome"
    exe.parent.mkdir(parents=True)
    exe.write_text("x")
    assert find_chrome({**cfg, "chrome_globs": ["~/.cache/chromium-*/chrome"]}, env={}) == str(exe)


# ---- built_pages ----------------------------------------------------------

def make_page(root, slug, rel=""):
    d = root / "data" / "pages" / slug / rel
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.html").write_text("<html></html>", encoding="utf-8")
    return d


def test_built_pages_finds_top_and_nested_sorted(tmp_path):
    """Top page has rel '' and nested pages a posix rel; result is sorted."""
    make_page(tmp_path, "prog-b")
    make_page(tmp_path, "prog-a", "kosten/detail")
    make_page(tmp_path, "prog-a")
    got = built_pages(tmp_path)
    assert [(p["slug"], p["rel"]) for p in got] == [
        ("prog-a", ""), ("prog-a", "kosten/detail"), ("prog-b", "")]
    assert got[0]["html"] == tmp_path / "data" / "pages" / "prog-a" / "default.html"


def test_built_pages_skips_versions_and_dot_folders(tmp_path):
    """Old versions and dot folders are not audited."""
    make_page(tmp_path, "prog-a")
    make_page(tmp_path, "prog-a", "versions/v1")
    make_page(tmp_path, "prog-a", "kosten/versions/v2")
    make_page(tmp_path, "prog-a", ".hidden")
    assert [p["rel"] for p in built_pages(tmp_path)] == [""]


def test_built_pages_slug_filter(tmp_path):
    """The slug filter returns only that programme."""
    make_page(tmp_path, "prog-a")
    make_page(tmp_path, "prog-b")
    assert [p["slug"] for p in built_pages(tmp_path, "prog-b")] == ["prog-b"]


def test_built_pages_empty_without_data(tmp_path):
    """No data folder gives an empty list, not an error."""
    assert built_pages(tmp_path) == []


# ---- summarize ------------------------------------------------------------

def test_summarize_good(cfg):
    """A perfect report gives scores 1.0, the metrics and no failing audits."""
    s = summarize(lhr("good.json"), cfg)
    assert s["form_factor"] == "mobile" and s["lighthouse_version"] == "13.0.1"
    assert s["scores"] == {c: 1.0 for c in cfg["categories"]}
    assert s["metrics"] == {"lcp_ms": 1200, "cls": 0.01, "tbt_ms": 50}
    assert s["failing"] == [] and s["runtime_error"] is None


def test_summarize_failing_audits_filtered_and_sorted(cfg):
    """Only scored binary/numeric audits under 0.9 are listed, fixable first, with plain text."""
    s = summarize(lhr("seo_low.json"), cfg)
    ids = [f["id"] for f in s["failing"]]
    assert ids == ["image-alt", "meta-description", "crawlable-anchors"]
    first = s["failing"][0]
    assert first["plain"] == cfg["fixable_audits"]["image-alt"] and first["fixable"] is True
    last = s["failing"][-1]
    assert last["plain"] == "Links are not crawlable" and last["fixable"] is False


def test_summarize_missing_score_is_none(cfg):
    """A category with score null stays None."""
    assert summarize(lhr("score_missing.json"), cfg)["scores"]["performance"] is None


def test_summarize_missing_metric_is_none(cfg):
    """A report without the metric audits gives None metrics."""
    r = lhr("good.json")
    r["audits"] = {}
    assert summarize(r, cfg)["metrics"] == {"lcp_ms": None, "cls": None, "tbt_ms": None}


def test_summarize_runtime_error_message(cfg):
    """runtimeError message is carried into the summary."""
    assert "did not paint" in summarize(lhr("runtime_error.json"), cfg)["runtime_error"]


# ---- audit_one ------------------------------------------------------------

def fake_run(text, code=0, calls=None):
    def run(args, timeout, chrome):
        if calls is not None:
            calls.append((args, timeout, chrome))
        return code, text
    return run


def test_audit_one_builds_args_and_summarizes(cfg):
    """audit_one passes the right flags and returns the summary."""
    calls = []
    out = audit_one("http://x/audit/prog-a/", "desktop", cfg, chrome="/c/chrome",
                    run=fake_run(json.dumps(lhr("good.json")), calls=calls))
    args, timeout, chrome = calls[0]
    assert {"--output=json", "--quiet", "--form-factor=desktop", "--preset=desktop",
            "--chrome-flags=--headless=new", "http://x/audit/prog-a/"} <= set(args)
    assert "--only-categories=" + ",".join(cfg["categories"]) in args
    assert chrome == "/c/chrome" and timeout == cfg["timeout_seconds"]
    assert out["scores"]["seo"] == 1.0


def test_audit_one_mobile_has_no_desktop_preset(cfg):
    """Mobile runs use form-factor=mobile and no desktop preset."""
    calls = []
    audit_one("http://x/", "mobile", cfg, chrome="c",
              run=fake_run(json.dumps(lhr("good.json")), calls=calls))
    assert "--form-factor=mobile" in calls[0][0] and "--preset=desktop" not in calls[0][0]


@pytest.mark.parametrize("code,text", [(1, "{}"), (0, "not json {"), (0, json.dumps(lhr("runtime_error.json")))])
def test_audit_one_failure_modes_give_error(cfg, code, text):
    """Non-zero exit, broken JSON and runtimeError all give an error entry, no scores."""
    out = audit_one("http://x/", "mobile", cfg, chrome="c", run=fake_run(text, code))
    assert out["form_factor"] == "mobile" and out["error"] and "scores" not in out


# ---- audit_pages ----------------------------------------------------------

def test_audit_pages_writes_files_with_urls(tmp_path, cfg):
    """Each page is audited for every form factor at its /audit/ URL and saved."""
    make_page(tmp_path, "prog-a")
    make_page(tmp_path, "prog-a", "kosten")
    seen = []

    def run(args, timeout, chrome):
        seen.append(args[-1] if not args[-1].startswith("--") else [a for a in args if a.startswith("http")][0])
        return 0, json.dumps(lhr("good.json"))

    out = audit_pages(tmp_path, cfg, pages=built_pages(tmp_path), base_url="http://127.0.0.1:1",
                      run=run, chrome="c", now=NOW)
    assert len(out) == 2
    assert sorted(set(seen)) == ["http://127.0.0.1:1/audit/prog-a/", "http://127.0.0.1:1/audit/prog-a/kosten/"]
    assert len(seen) == 2 * len(cfg["form_factors"])
    written = json.loads((tmp_path / "data" / "pages" / "prog-a" / "kosten" / "lighthouse.json").read_text("utf-8"))
    assert written["page"] == {"slug": "prog-a", "rel": "kosten"}
    assert written["audited_at"] == NOW and written["label"] == "built page"
    assert set(written["results"]) == set(cfg["form_factors"])
    assert (tmp_path / "data" / "pages" / "prog-a" / "lighthouse.json").is_file()


def test_audit_pages_records_error_per_form_factor(tmp_path, cfg):
    """A failing run is stored as an error for that form factor, not dropped."""
    make_page(tmp_path, "prog-a")
    out = audit_pages(tmp_path, cfg, pages=built_pages(tmp_path), base_url="http://h",
                      run=fake_run("", 1), chrome="c", now=NOW)
    assert all("error" in v for v in out[0]["results"].values())


# ---- check ----------------------------------------------------------------

def test_check_good_passes(cfg):
    """Known-good: all scores 1.0 and small metrics pass."""
    r = check_lighthouse(good_result(cfg), cfg)
    assert r.name == "lighthouse" and r.kind == cfg["check_kind"]
    assert status(r) == "pass" and r.score == 1.0 and r.issues == []
    assert r.input == {"form_factors": ["mobile", "desktop"]}
    assert "2" in r.checked and "4" in r.checked


def test_check_planted_missing_file_is_not_run(cfg):
    """Planted: no lighthouse.json gives not_run, never pass."""
    r = check_lighthouse(None, cfg)
    assert status(r) == "not_run" and r.issues[0].startswith("not run:")


def test_check_planted_one_form_factor_errored_is_not_run(cfg):
    """Planted: desktop errored, so the check is not_run with the reason shown."""
    res = result_of(cfg, mobile=summary("good.json", cfg),
                    desktop={"form_factor": "desktop", "error": "Chrome crashed"})
    r = check_lighthouse(res, cfg)
    assert status(r) == "not_run" and "Chrome crashed" in " ".join(r.issues)


def test_check_planted_missing_form_factor_is_not_run(cfg):
    """Planted: desktop absent entirely is not_run, never pass."""
    assert status(check_lighthouse(result_of(cfg, mobile=summary("good.json", cfg)), cfg)) == "not_run"


def test_check_planted_seo_below_threshold_fails(cfg):
    """Planted: seo 0.6 under 0.95 fails, names mobile, seo, value, threshold, and failing audits."""
    res = result_of(cfg, mobile=summary("seo_low.json", cfg), desktop=summary("good.json", cfg, "desktop"))
    r = check_lighthouse(res, cfg)
    text = " ".join(r.issues).lower()
    assert status(r) == "fail" and r.score == 0.6
    assert "mobile" in text and "seo" in text and "0.6" in text and "0.95" in text
    assert cfg["fixable_audits"]["image-alt"] in r.issues


def test_check_failing_audit_lines_capped_at_five(cfg):
    """No more than 5 failing-audit lines are added."""
    s = summary("seo_low.json", cfg)
    s["failing"] = [{"id": f"a{i}", "title": f"Audit line {i}", "score": 0, "plain": f"Audit line {i}",
                     "fixable": False} for i in range(9)]
    r = check_lighthouse(result_of(cfg, mobile=s, desktop=summary("good.json", cfg, "desktop")), cfg)
    assert sum(1 for i in r.issues if i.startswith("Audit line")) == 5


def test_check_planted_tbt_over_threshold_fails(cfg):
    """Planted: total blocking time 2900 ms over 200 ms fails and names both."""
    res = result_of(cfg, mobile=summary("tbt_high.json", cfg), desktop=summary("good.json", cfg, "desktop"))
    r = check_lighthouse(res, cfg)
    text = " ".join(r.issues)
    assert status(r) == "fail" and "2900" in text and "200" in text


def test_check_planted_missing_score_fails_saying_missing(cfg):
    """Planted: a None category score fails and says it is missing."""
    res = result_of(cfg, mobile=summary("score_missing.json", cfg), desktop=summary("good.json", cfg, "desktop"))
    r = check_lighthouse(res, cfg)
    assert status(r) == "fail" and "missing" in " ".join(r.issues).lower()


def test_check_missing_metric_fails(cfg):
    """A None metric fails and says it is missing."""
    s = summary("good.json", cfg)
    s["metrics"]["lcp_ms"] = None
    r = check_lighthouse(result_of(cfg, mobile=s, desktop=summary("good.json", cfg, "desktop")), cfg)
    assert status(r) == "fail" and "missing" in " ".join(r.issues).lower()


def test_check_exactly_at_threshold_passes(cfg):
    """A value equal to its threshold passes (>= for scores, <= for metrics)."""
    t = cfg["thresholds"]
    s = summary("good.json", cfg)
    s["scores"] = {c: t[c] for c in cfg["categories"]}
    s["metrics"] = {"lcp_ms": t["lcp_ms"], "cls": t["cls"], "tbt_ms": t["tbt_ms"]}
    r = check_lighthouse(result_of(cfg, mobile=s, desktop=dict(s, form_factor="desktop")), cfg)
    assert status(r) == "pass"


def test_check_thresholds_come_from_config(cfg):
    """A stricter threshold in the config makes a good page fail."""
    strict = {**cfg, "thresholds": {**cfg["thresholds"], "lcp_ms": 100}}
    assert status(check_lighthouse(good_result(cfg), strict)) == "fail"


# ---- load_result ----------------------------------------------------------

def test_load_result_reads_file(tmp_path, cfg):
    """load_result returns the saved dict."""
    (tmp_path / "lighthouse.json").write_text(json.dumps(good_result(cfg)), encoding="utf-8")
    assert load_result(tmp_path)["label"] == "built page"


def test_load_result_missing_file_is_none(tmp_path):
    """No file gives None."""
    assert load_result(tmp_path) is None


def test_load_result_broken_json_is_none(tmp_path):
    """Broken JSON gives None, so the check reports not_run."""
    (tmp_path / "lighthouse.json").write_text("{oops", encoding="utf-8")
    assert load_result(tmp_path) is None


def test_summary_has_hosting_independent_weight_and_requests(cfg):
    """Page weight (KB) and request count are kept: they compare fairly between local and live."""
    report = lhr("good.json")
    report["audits"]["total-byte-weight"] = {"id": "total-byte-weight", "score": 1,
                                             "scoreDisplayMode": "informative", "numericValue": 102400}
    report["audits"]["network-requests"] = {"id": "network-requests", "score": None,
                                            "scoreDisplayMode": "informative",
                                            "details": {"items": [{}, {}, {}]}}
    s = summarize(report, cfg)
    assert s["weight_kb"] == 100.0 and s["requests"] == 3


def test_result_file_explains_lab_vs_real(tmp_path, cfg):
    """Every result file says the numbers are a local lab estimate and what a real setup would measure."""
    page = tmp_path / "data" / "pages" / "prog-a"
    page.mkdir(parents=True)
    (page / "default.html").write_text("<html></html>", encoding="utf-8")
    out = audit_pages(tmp_path, cfg, pages=built_pages(tmp_path), base_url="http://h",
                      run=fake_run(json.dumps(lhr("good.json"))), chrome="c", now=NOW)
    m = out[0]["measurement"]
    assert m["kind"] == "lab estimate, local" and "actual readings" in m["real"]


def test_page_size_audits_are_not_for_the_reviser(cfg):
    """Planted: image/CSS/page-size audits get a plain line naming the owner, but fixable is False."""
    report = lhr("good.json")
    for aid in ("uses-optimized-images", "unused-css-rules", "total-blocking-time"):
        report["audits"][aid] = {"id": aid, "title": aid, "score": 0.3,
                                 "scoreDisplayMode": "metricSavings"}
    report["audits"]["image-alt"] = {"id": "image-alt", "title": "alt", "score": 0,
                                     "scoreDisplayMode": "binary"}
    failing = {f["id"]: f for f in summarize(report, cfg)["failing"]}
    assert failing["image-alt"]["fixable"] is True
    for aid in ("uses-optimized-images", "unused-css-rules", "total-blocking-time"):
        assert failing[aid]["fixable"] is False
    assert "image pipeline" in failing["uses-optimized-images"]["plain"]
    assert "design system" in failing["unused-css-rules"]["plain"]


# ---- review fixes (code-reviewer 2026-12-02) ------------------------------

def _page_with_result(tmp_path, cfg, html="<html>v1</html>"):
    page = tmp_path / "data" / "pages" / "prog-a"
    page.mkdir(parents=True, exist_ok=True)
    (page / "default.html").write_text(html, encoding="utf-8")
    audit_pages(tmp_path, cfg, pages=built_pages(tmp_path), base_url="http://h",
                run=fake_run(json.dumps(lhr("good.json"))), chrome="c", now=NOW)
    return page


def test_fresh_result_on_same_page_passes(tmp_path, cfg):
    """A result made on the current page counts."""
    page = _page_with_result(tmp_path, cfg)
    assert status(check_lighthouse(load_result(page), cfg)) == "pass"


def test_stale_result_after_page_change_is_not_run(tmp_path, cfg):
    """Planted: the page is rebuilt after the audit -> the old good result no longer counts."""
    page = _page_with_result(tmp_path, cfg)
    (page / "default.html").write_text("<html>v2, worse</html>", encoding="utf-8")
    r = check_lighthouse(load_result(page), cfg)
    assert status(r) == "not_run" and "older version" in r.issues[0]


def test_unexpected_error_in_one_page_does_not_stop_the_batch(tmp_path, cfg):
    """Planted: Lighthouse raises an unexpected error on page 1 -> page 2 is still audited."""
    for rel in ("", "kosten"):
        d = tmp_path / "data" / "pages" / "prog-a" / rel
        d.mkdir(parents=True, exist_ok=True)
        (d / "default.html").write_text("<html></html>", encoding="utf-8")
    good = json.dumps(lhr("good.json"))

    def run(args, timeout, chrome):
        if not any("kosten" in a for a in args):
            raise ValueError("boom")
        return 0, good
    out = audit_pages(tmp_path, cfg, pages=built_pages(tmp_path), base_url="http://h",
                      run=run, chrome="c", now=NOW)
    assert "error" in out[0]["results"]["mobile"] and "scores" in out[1]["results"]["mobile"]


def test_time_budget_used_up_marks_rest_not_audited(tmp_path, cfg):
    """Once the run's time budget is gone, remaining pages are 'not audited', not waited for."""
    page = tmp_path / "data" / "pages" / "prog-a"
    page.mkdir(parents=True)
    (page / "default.html").write_text("<html></html>", encoding="utf-8")
    calls = []
    out = audit_pages(tmp_path, cfg, pages=built_pages(tmp_path), base_url="http://h",
                      run=fake_run(json.dumps(lhr("good.json")), calls=calls), chrome="c",
                      now=NOW, deadline=0.0)
    assert calls == [] and "time budget" in out[0]["results"]["mobile"]["error"]
    assert status(check_lighthouse(out[0], cfg)) == "not_run"


@pytest.mark.parametrize("key", ["form_factors", "categories"])
def test_empty_config_list_is_not_run(cfg, key):
    """Planted: an empty form_factors/categories list must not give a vacuous pass."""
    assert status(check_lighthouse(good_result(cfg), {**cfg, key: []})) == "not_run"


def test_missing_threshold_is_not_run(cfg):
    """Planted: a threshold missing from config gives not_run with a clear reason, not a crash."""
    th = dict(cfg["thresholds"])
    th.pop("seo")
    r = check_lighthouse(good_result(cfg), {**cfg, "thresholds": th})
    assert status(r) == "not_run" and "seo" in r.issues[0]


def test_find_chrome_prefers_newest_revision(tmp_path, cfg):
    """chromium-1255 is chosen over chromium-999 (numeric, not alphabetical)."""
    for rev in ("999", "1255"):
        p = tmp_path / f"chromium-{rev}" / "chrome"
        p.parent.mkdir()
        p.write_text("x")
    got = find_chrome({"chrome_globs": [str(tmp_path / "chromium-*" / "chrome")]}, env={})
    assert "chromium-1255" in got


# ---------- the audit server (RESET 2026-12-02: the old test server was removed) ----------

def _get(url):
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, ""


def test_the_audit_server_serves_the_built_overview_as_built(tmp_path):
    from pipeline.lighthouse import _LocalServer
    page = tmp_path / "data/pages/abc"
    page.mkdir(parents=True)
    (page / "default.html").write_text("<html>built page</html>", encoding="utf-8")
    with _LocalServer(tmp_path) as base:
        assert base.startswith("http://127.0.0.1:")
        assert _get(f"{base}/audit/abc/") == (200, "<html>built page</html>")


@pytest.mark.parametrize("path", ["/audit/nope/", "/audit/../config/", "/audit/abc/..%2F..%2F",
                                  "/audit/abc/versions/", "/", "/audit/"])
def test_plant_the_audit_server_serves_nothing_else(tmp_path, path):
    from pipeline.lighthouse import _LocalServer
    (tmp_path / "data/pages/abc").mkdir(parents=True)
    (tmp_path / "data/pages/abc/default.html").write_text("x", encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config/default.html").write_text("secret", encoding="utf-8")
    with _LocalServer(tmp_path) as base:
        assert _get(base + path)[0] == 404


def test_the_audit_server_answers_the_favicon_empty(tmp_path):
    """No 404 in the browser console (Lighthouse best-practices), as a real host has an icon."""
    from pipeline.lighthouse import _LocalServer
    (tmp_path / "data/pages").mkdir(parents=True)
    with _LocalServer(tmp_path) as base:
        assert _get(f"{base}/favicon.ico") == (204, "")

"""E5: a saved page that is a cookie wall, an error page, too short or without main content
does not count. It is fetched once more with the browser; still bad -> not saved (the earlier
snapshot stays) and logged. Written BEFORE the code. No network: fake HTTP and fake browser."""
import json

import httpx
import pytest
import yaml

from pipeline.fetch import fetch_all, write_snapshot
from pipeline.snapshot_quality import load_quality, quality_problems

from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
URL = "https://www.iu.de/hochschule/faq/"
TEXT = " ".join(["Keiner unserer Studiengänge ist mit NC belegt."] * 20)
GOOD = f"<html><head><title>FAQ</title></head><body><main><h1>FAQ</h1><p>{TEXT}</p></main></body></html>"
ERROR = ("<html><head><title>404 Seite nicht gefunden</title></head><body><main><h1>Seite nicht "
         f"gefunden</h1><p>{TEXT}</p></main></body></html>")
COOKIE = ('<html><head><title>FAQ</title></head><body><div id="usercentrics-root">'
          + "<p>Wir verwenden Cookies. Bitte stimme der Einwilligung zu. Akzeptieren</p>" * 10
          + "</div><main><h1>FAQ</h1></main></body></html>")
SHORT = "<html><head><title>FAQ</title></head><body><main><h1>FAQ</h1><p>Kurz.</p></main></body></html>"
NOMAIN = f"<html><head><title>FAQ</title></head><body><div><p>{TEXT}</p></div></body></html>"


@pytest.mark.parametrize("html,problem", [(ERROR, "error_page"), (COOKIE, "cookie_wall"),
                                          (SHORT, "too_short"), (NOMAIN, "no_main_content")])
def test_planted_bad_pages_are_found(html, problem):
    assert problem in [p["check"] for p in quality_problems(html, load_quality())]


def test_good_page_passes():
    assert quality_problems(GOOD, load_quality()) == []


def test_every_check_has_a_description():
    q = load_quality()
    assert [c["id"] for c in q["checks"]] == ["error_page", "cookie_wall", "too_short",
                                              "no_main_content"]
    assert all(len(c["description"]) > 20 for c in q["checks"])


def test_check_removed_from_config_is_off():
    q = load_quality()
    q = {**q, "checks": [c for c in q["checks"] if c["id"] != "too_short"]}
    assert quality_problems(SHORT, q) == []


def _transport(html):
    def handler(req):
        if str(req.url).endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text=html)
    return httpx.MockTransport(handler)


def _fetch(tmp_path, html, renderer=None, quality="config"):
    return fetch_all([], [{"url": URL}], CFG, tmp_path, transport=_transport(html),
                     renderer=renderer, pause_seconds=0, backoff_seconds=0,
                     quality=load_quality() if quality == "config" else quality)


def test_bad_page_is_refetched_with_the_browser(tmp_path):
    calls = []

    def browser(url, ua, allow):
        calls.append(url)
        return url, GOOD, 200
    m = _fetch(tmp_path, COOKIE, browser)
    sid = m["iu_wide"][0]["id"]
    assert sid and calls == [URL] and m["failures"] == []
    meta = json.loads((tmp_path / sid / "meta.json").read_text(encoding="utf-8"))
    assert meta["fetch_method"] == "browser" and "cookie_wall" in meta["quality_refetch"]


def test_still_bad_is_not_saved_and_keeps_the_old_snapshot(tmp_path):
    old = write_snapshot(tmp_path, URL, GOOD, "2026-12-01T00:00:00Z", 1, {"role": "iu_wide"})
    m = _fetch(tmp_path, ERROR, lambda url, ua, allow: (url, ERROR, 200))
    assert m["iu_wide"][0]["id"] is None
    assert any("snapshot quality" in f["reason"] and "error_page" in f["reason"]
               for f in m["failures"])
    assert (old / "snapshot.html").read_text(encoding="utf-8") == GOOD


def test_no_browser_means_not_saved(tmp_path):
    m = _fetch(tmp_path, SHORT, None)
    assert m["iu_wide"][0]["id"] is None and "too_short" in m["failures"][0]["reason"]


def test_quality_off_by_default_for_old_callers(tmp_path):
    m = _fetch(tmp_path, SHORT, None, quality=None)
    assert m["iu_wide"][0]["id"]


def test_main_fetch_command_uses_the_quality_config(monkeypatch, tmp_path):
    from pipeline import run
    seen = {}
    monkeypatch.setattr(run, "fetch_all", lambda *a, **k: seen.update(k) or {
        "programmes": {}, "iu_wide": [], "independent": [], "failures": [], "changed": [],
        "reused": []})
    monkeypatch.setattr(run, "playwright_renderer", lambda: None)
    monkeypatch.setattr(run, "SOURCES_DIR", tmp_path)
    run.main(["fetch"])
    assert seen["quality"] and seen["quality"]["checks"]


# ---- code review 2026-12-04 ----

def test_body_class_with_consent_word_is_not_a_cookie_wall():
    html = GOOD.replace("<body>", '<body class="cookie-banner-open cmp-container">')
    assert quality_problems(html, load_quality()) == []


def test_wrapper_with_consent_class_holding_the_page_is_kept():
    html = GOOD.replace("<main>", '<div class="cmp-wrapper"><main>').replace("</main>",
                                                                             "</main></div>")
    assert quality_problems(html, load_quality()) == []


def test_number_in_a_normal_title_is_no_error_page():
    html = GOOD.replace("<title>FAQ</title>", "<title>Über 500 Partner</title>")
    assert quality_problems(html, load_quality()) == []


def test_exempt_host_is_not_checked(tmp_path):
    q = {**load_quality(), "exempt_hosts": ["www.iu.de"]}
    m = _fetch(tmp_path, SHORT, None, quality=q)
    assert m["iu_wide"][0]["id"]

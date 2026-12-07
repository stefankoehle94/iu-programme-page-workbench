"""Proof by link (the user 2026-12-07, via the feedback desk: "why upload HTML link should be
enough"). The page address alone is fetched with the pipeline's own safe fetcher (allowlist,
tier 2 only, robots.txt, every redirect hop re-checked, snapshot quality). The saved-page
upload is only the fallback, and the user is told which one was used. Written before the code.
No network: httpx.MockTransport."""
import json

import httpx
import pytest

from app import exception_view as ev
from pipeline.fetch import fetch_source
from pipeline.snapshot_quality import load_quality

SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]},
                     2: {"domains": ["akkreditierungsrat.de", "antrag.akkreditierungsrat.de",
                                     "zfu.de", "www.hochschulkompass.de"]}},
           "blocked": {"domains": []},
           "hand_saved_only_hosts": ["antrag.akkreditierungsrat.de", "zfu.de"]}
GOOD = ("<html><head><title>Studiengang</title></head><body><main><h1>Soziale Arbeit</h1><p>"
        + "Der Studiengang ist akkreditiert bis 2030. " * 20 + "</p></main></body></html>")
SCRIPT_ONLY = "<html><body><div id='app'></div><script>render()</script></body></html>"
QUALITY = load_quality()          # the shipped config/snapshot_quality.yaml (no live data)


def _fetch(tmp_path, handler, url, **kw):
    calls = []

    def record(request):
        calls.append(str(request.url))
        return handler(request)

    out = fetch_source(url, SOURCES, tmp_path, programme="soziale-arbeit",
                       transport=httpx.MockTransport(record), pause_seconds=0,
                       backoff_seconds=0, **kw)
    return out, calls


def _robots_ok_then(page):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow:\n")
        return page(request)
    return handler


# ---- the fetcher ----

def test_known_good_link_is_fetched_and_saved_as_independent_user_source(tmp_path):
    url = "https://www.hochschulkompass.de/studium/x.html"
    (sid, why), _ = _fetch(tmp_path, _robots_ok_then(lambda r: httpx.Response(200, text=GOOD)),
                           url, quality=QUALITY)
    assert sid and why is None
    meta = json.loads((tmp_path / sid / "meta.json").read_text(encoding="utf-8"))
    assert meta["role"] == "independent" and meta["for_programme"] == "soziale-arbeit"
    assert meta["added_by"] == "user" and meta["tier"] == 2


def test_plant_hand_saved_only_host_is_never_requested(tmp_path):
    url = "https://antrag.akkreditierungsrat.de/akkrstudiengaenge/?hochschule=1"
    (sid, why), calls = _fetch(tmp_path, lambda r: httpx.Response(200, text=GOOD), url)
    assert sid is None and "hand-saved only" in why and calls == []


def test_plant_robots_disallow_is_not_fetched(tmp_path):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        return httpx.Response(200, text=GOOD)
    (sid, why), calls = _fetch(tmp_path, handler, "https://www.hochschulkompass.de/x.html")
    assert sid is None and "robots.txt disallows" in why
    assert all(c.endswith("/robots.txt") for c in calls)


def test_plant_iu_page_is_no_independent_proof(tmp_path):
    (sid, why), calls = _fetch(tmp_path, _robots_ok_then(lambda r: httpx.Response(200, text=GOOD)),
                               "https://www.iu.de/bachelor/soziale-arbeit/")
    assert sid is None and "tier-2" in why and calls == []


def test_plant_unknown_host_is_never_requested(tmp_path):
    (sid, why), calls = _fetch(tmp_path, lambda r: httpx.Response(200, text=GOOD),
                               "https://evil.example.com/x")
    assert sid is None and calls == []


def test_plant_redirect_to_unknown_host_is_refused(tmp_path):
    def page(request):
        return httpx.Response(302, headers={"location": "https://evil.example.com/x"})
    (sid, why), _ = _fetch(tmp_path, _robots_ok_then(page), "https://www.hochschulkompass.de/x")
    assert sid is None and "redirected to" in why


def test_plant_script_rendered_page_fails_quality(tmp_path):
    (sid, why), _ = _fetch(tmp_path, _robots_ok_then(lambda r: httpx.Response(200, text=SCRIPT_ONLY)),
                           "https://www.hochschulkompass.de/x", quality=QUALITY)
    assert sid is None and "snapshot quality" in why
    assert not [d for d in tmp_path.iterdir() if d.is_dir()]


# ---- link first, upload only as the fallback ----

def _ok_fetch(url):
    return "src-fetched", None


def _bad_fetch(url):
    return None, "robots.txt disallows"


def _import(url, body, name):
    return "src-uploaded"


def test_known_good_link_alone_is_enough():
    out = ev.add_proof("https://zfu.de/x", None, "", fetch=_ok_fetch, import_upload=_import)
    assert out["source"] == "src-fetched" and out["method"] == "fetched"


def test_link_wins_over_upload_and_says_so():
    out = ev.add_proof("https://zfu.de/x", b"<html>x</html>", "p.html", fetch=_ok_fetch,
                       import_upload=_import)
    assert out["method"] == "fetched" and "upload" in out["message"].lower()


def test_failed_fetch_falls_back_to_upload_and_names_the_reason():
    out = ev.add_proof("https://zfu.de/x", b"<html>x</html>", "p.html", fetch=_bad_fetch,
                       import_upload=_import)
    assert out["method"] == "uploaded" and out["source"] == "src-uploaded"
    assert "robots.txt disallows" in out["message"]


def test_plant_failed_fetch_without_upload_asks_for_the_saved_page():
    with pytest.raises(ValueError) as err:
        ev.add_proof("https://zfu.de/x", None, "", fetch=_bad_fetch, import_upload=_import)
    assert "robots.txt disallows" in str(err.value) and "upload" in str(err.value).lower()


def test_plant_empty_upload_counts_as_no_upload():
    with pytest.raises(ValueError):
        ev.add_proof("https://zfu.de/x", b"  ", "p.html", fetch=_bad_fetch, import_upload=_import)


def test_plant_empty_link_is_refused_before_any_fetch():
    def boom(url):
        raise AssertionError("fetched without a link")
    with pytest.raises(ValueError):
        ev.add_proof("  ", b"<html>x</html>", "p.html", fetch=boom, import_upload=_import)


# ---- the host list shown on the form ----

def test_plant_form_without_a_field_never_lists_only_iu():
    hosts = ev.independent_hosts(SOURCES)
    assert "www.iu.de" not in hosts
    assert {"akkreditierungsrat.de", "antrag.akkreditierungsrat.de", "zfu.de",
            "www.hochschulkompass.de"} <= set(hosts)


def test_upload_needed_marks_hand_saved_hosts():
    assert ev.upload_needed("https://antrag.akkreditierungsrat.de/x?hochschule=1", SOURCES)
    assert not ev.upload_needed("https://www.hochschulkompass.de/x", SOURCES)


def test_plant_server_text_cannot_inject_a_markdown_link():
    def evil(url):
        return None, "redirected to [click](https://evil.example.com/): host not allowed"
    with pytest.raises(ValueError) as err:
        ev.add_proof("https://zfu.de/x", None, "", fetch=evil, import_upload=_import)
    assert "[click](" not in str(err.value)


def test_plant_non_http_address_is_refused_before_any_fetch():
    def boom(url):
        raise AssertionError("fetched")
    with pytest.raises(ValueError):
        ev.add_proof("file:///etc/passwd", None, "", fetch=boom, import_upload=_import)


def test_upload_needed_ignores_port_and_case():
    assert ev.upload_needed("https://ZFU.de:443/x", SOURCES)

"""Independent official sources (Stefan, 2026-12-02): fetched with the same safety rules as
iu.de (allowlist, robots.txt, hash, date), stored with role "independent"."""
import json

import httpx

from pipeline.fetch import fetch_all, verify_snapshot

SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["akkreditierungsrat.de"]}},
           "blocked": {"domains": []}}
IND = "https://akkreditierungsrat.de/x/"


def _run(tmp_path, handler, pages, only=None):
    calls = []

    def record(request):
        calls.append(str(request.url))
        return handler(request)

    m = fetch_all([], [], SOURCES, tmp_path, only=only, independent=pages,
                  transport=httpx.MockTransport(record), pause_seconds=0)
    return m, calls


def ok(r):
    if r.url.path == "/robots.txt":
        return httpx.Response(200, text="User-agent: *\nDisallow: /intern/\n")
    return httpx.Response(200, text="<html><body><p>Der Studiengang ist akkreditiert.</p></body></html>")


def test_known_good_independent_page_is_saved_with_meta(tmp_path):
    m, _ = _run(tmp_path, ok, [{"url": IND, "programme": "x"}])
    sid = m["independent"][0]["id"]
    assert sid and not verify_snapshot(tmp_path / sid)
    meta = json.loads((tmp_path / sid / "meta.json").read_text(encoding="utf-8"))
    assert meta["tier"] == 2 and meta["role"] == "independent"
    assert meta["for_programme"] == "x" and "programme" not in meta   # not a programme page
    assert meta["hash"].startswith("sha256:") and meta["fetched_at"]


def test_unknown_host_is_not_requested(tmp_path):
    """PLANT: an independent page on an unlisted host is never requested."""
    m, calls = _run(tmp_path, ok, [{"url": "https://blog.example/x/", "programme": None}])
    assert not any("blog.example" in c for c in calls)
    assert m["failures"] and not m["independent"][0]["id"]


def test_iu_page_cannot_be_listed_as_independent(tmp_path):
    """PLANT: an iu.de page listed as 'independent' is refused (IU is not independent)."""
    m, calls = _run(tmp_path, ok, [{"url": "https://www.iu.de/hochschule/", "programme": None}])
    assert not m["independent"][0]["id"] and m["failures"]
    assert not any("iu.de/hochschule" in c for c in calls)


def test_robots_disallow_is_respected(tmp_path):
    """PLANT: robots.txt disallows the path -> not fetched."""
    m, calls = _run(tmp_path, ok, [{"url": "https://akkreditierungsrat.de/intern/a/",
                                    "programme": None}])
    assert calls == ["https://akkreditierungsrat.de/robots.txt"]
    assert "robots" in m["failures"][0]["reason"]


def test_only_programme_keeps_general_and_own_pages(tmp_path):
    pages = [{"url": IND, "programme": "x"},
             {"url": "https://akkreditierungsrat.de/y/", "programme": "other"},
             {"url": "https://akkreditierungsrat.de/z/", "programme": None}]
    m, calls = _run(tmp_path, ok, pages, only="x")
    fetched = {c for c in calls if not c.endswith("robots.txt")}
    assert fetched == {IND, "https://akkreditierungsrat.de/z/"}

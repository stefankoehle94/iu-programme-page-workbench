"""fetch_all safety rules, tested offline with a fake network (code review, Phase 1)."""
import httpx

from pipeline.fetch import fetch_all, verify_snapshot, write_snapshot

SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []}}
HUB = "https://www.iu.de/bachelor/x/"


def _run(tmp_path, handler, hub=HUB):
    calls = []

    def record(request):
        calls.append(str(request.url))
        return handler(request)

    m = fetch_all([{"slug": "x", "hub_url": hub}], [], SOURCES, tmp_path,
                  transport=httpx.MockTransport(record), pause_seconds=0)
    return m, calls


def test_unknown_host_is_not_downloaded(tmp_path):
    """PLANT: a hub on an unknown host is never requested or saved."""
    m, calls = _run(tmp_path, lambda r: httpx.Response(200, text="<p>x</p>"),
                    hub="https://example.com/bachelor/x/")
    assert not any("example.com/bachelor" in c for c in calls)
    assert m["failures"] and not m["programmes"]["x"]["hub"]


def test_robots_server_error_means_do_not_fetch(tmp_path):
    """PLANT: robots.txt answers 500 -> page is not fetched, failure is logged."""
    def handler(r):
        return httpx.Response(500) if r.url.path == "/robots.txt" else httpx.Response(200, text="x")
    m, calls = _run(tmp_path, handler)
    assert calls == ["https://www.iu.de/robots.txt"]
    assert m["failures"]


def test_robots_network_error_does_not_crash(tmp_path):
    """PLANT: robots.txt request raises a network error -> logged, no crash."""
    def handler(r):
        raise httpx.ConnectError("down")
    m, _ = _run(tmp_path, handler)
    assert m["failures"]


def test_redirect_to_unknown_host_is_not_saved(tmp_path):
    """PLANT: page redirects to an unknown host -> not saved as tier 1."""
    def handler(r):
        if r.url.path == "/robots.txt":
            return httpx.Response(404)
        if r.url.host == "www.iu.de":
            return httpx.Response(301, headers={"Location": "https://evil.example/x/"})
        return httpx.Response(200, text="<p>evil</p>")
    m, _ = _run(tmp_path, handler)
    assert m["failures"] and not m["programmes"]["x"]["hub"]
    assert not any(p.is_dir() for p in tmp_path.iterdir())


def test_known_good_run_saves_hub_and_model(tmp_path):
    """A normal hub with one model link is saved and verifies clean."""
    def handler(r):
        if r.url.path == "/robots.txt":
            return httpx.Response(404)
        if r.url.path == "/bachelor/x/":
            return httpx.Response(200, text='<a href="/bachelor/x/fernstudium/">f</a>')
        return httpx.Response(200, text="<p>Modell</p>")
    m, _ = _run(tmp_path, handler)
    assert m["failures"] == []
    assert list(m["programmes"]["x"]["models"]) == ["fernstudium"]
    assert all(verify_snapshot(p) == [] for p in tmp_path.iterdir() if p.is_dir())


def test_verify_accepts_crlf_html(tmp_path):
    """A page with Windows line endings (CRLF) still verifies (hash on bytes)."""
    d = write_snapshot(tmp_path, HUB, "<p>a</p>\r\n<p>b</p>\r\n", "2026-12-01", 1)
    assert verify_snapshot(d) == []

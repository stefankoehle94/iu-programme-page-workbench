"""Browser rendering and retries for fetch_all (Stefan, 2026-12-02). Written BEFORE the code.
Fake network via httpx.MockTransport; the renderer is a recording fake. Planted errors live in
tests/planted_errors/fetch_*.py."""
import json
import runpy
from pathlib import Path

import httpx

from pipeline.fetch import fetch_all, verify_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["akkreditierungsrat.de"]}},
           "blocked": {"domains": []}}
IND = "https://akkreditierungsrat.de/js/app/"
HTML = "<html><body><p>Der Studiengang ist akkreditiert.</p></body></html>"


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


class Renderer:
    def __init__(self, final_url=None, html=HTML):
        self.calls, self.final_url, self.html = [], final_url, html

    def __call__(self, url, user_agent, allow_host):
        self.calls.append((url, user_agent))
        return (self.final_url or url, self.html, 200)


def robots_ok(request):
    return httpx.Response(200, text="User-agent: *\nDisallow: /intern/\n")


def _run(tmp_path, handler, pages, **kw):
    calls = []

    def record(request):
        calls.append(str(request.url))
        return handler(request)

    m = fetch_all([], [], SOURCES, tmp_path, independent=pages,
                  transport=httpx.MockTransport(record), pause_seconds=0, backoff_seconds=0, **kw)
    return m, calls


# ---- A: render pages ----

def test_known_good_render_page_is_saved_with_browser_meta(tmp_path):
    r = Renderer()
    m, calls = _run(tmp_path, robots_ok, [{"url": IND, "programme": "x", "render": True}],
                    renderer=r)
    sid = m["independent"][0]["id"]
    assert sid and not verify_snapshot(tmp_path / sid)
    meta = json.loads((tmp_path / sid / "meta.json").read_text(encoding="utf-8"))
    assert meta["tier"] == 2 and meta["role"] == "independent"
    assert meta["fetch_method"] == "browser" and meta["for_programme"] == "x"
    assert meta["hash"].startswith("sha256:") and meta["fetched_at"]
    assert len(r.calls) == 1 and r.calls[0][0] == IND and r.calls[0][1]
    assert calls == ["https://akkreditierungsrat.de/robots.txt"]   # page itself NOT via httpx


def test_plant_render_robots_disallow_never_calls_renderer(tmp_path):
    """PLANT: robots.txt 'Disallow: /' -> the browser is never started."""
    p = planted("fetch_render_robots_disallow")
    r = Renderer()
    m, _ = _run(tmp_path, lambda req: httpx.Response(200, text=p["ROBOTS"]),
                [{"url": p["URL"], "programme": None, "render": True}], renderer=r)
    assert r.calls == [] and not m["independent"][0]["id"]
    assert "robots" in m["failures"][0]["reason"]


def test_plant_render_unlisted_host_never_calls_renderer(tmp_path):
    """PLANT: render page on an unlisted host."""
    p = planted("fetch_render_unlisted_host")
    r = Renderer()
    m, calls = _run(tmp_path, robots_ok, [{"url": p["URL"], "programme": None, "render": True}],
                    renderer=r)
    assert r.calls == [] and not any("blog.example" in c for c in calls)
    assert m["failures"] and not m["independent"][0]["id"]


def test_plant_render_final_url_on_other_host_is_not_saved(tmp_path):
    """PLANT: the browser ended on another host."""
    p = planted("fetch_render_redirect_other_host")
    r = Renderer(final_url=p["FINAL_URL"])
    m, _ = _run(tmp_path, robots_ok, [{"url": p["URL"], "programme": None, "render": True}],
                renderer=r)
    assert not m["independent"][0]["id"] and m["failures"]
    assert not [d for d in tmp_path.iterdir() if d.is_dir()]


def test_plant_render_iu_page_listed_as_independent_is_refused(tmp_path):
    """PLANT: iu.de page as independent with render."""
    p = planted("fetch_render_iu_page")
    r = Renderer()
    m, calls = _run(tmp_path, robots_ok, [{"url": p["URL"], "programme": None, "render": True}],
                    renderer=r)
    assert r.calls == [] and not m["independent"][0]["id"] and m["failures"]
    assert not any("iu.de" in c for c in calls)


def test_plant_render_page_without_renderer_is_a_failure(tmp_path):
    """PLANT: render page but no renderer given -> failure, nothing saved."""
    m, _ = _run(tmp_path, robots_ok, [{"url": IND, "programme": None, "render": True}],
                renderer=None)
    assert not m["independent"][0]["id"]
    assert "needs a browser renderer" in m["failures"][0]["reason"]
    assert not [d for d in tmp_path.iterdir() if d.is_dir()]


# ---- B: retries ----

def _flaky(statuses, robots_statuses=()):
    """Page answers statuses in order (then the last one); same for robots.txt."""
    state = {"page": 0, "robots": 0}

    def handler(request):
        if request.url.path == "/robots.txt":
            seq, key = list(robots_statuses), "robots"
            if not seq:
                return httpx.Response(200, text="User-agent: *\nDisallow:\n")
        else:
            seq, key = list(statuses), "page"
        status = seq[min(state[key], len(seq) - 1)]
        state[key] += 1
        return httpx.Response(status, text=HTML if status == 200 else "busy")
    return handler


def _page_calls(calls):
    return [c for c in calls if not c.endswith("robots.txt")]


def test_known_good_page_succeeds_on_a_later_try(tmp_path):
    m, calls = _run(tmp_path, _flaky([429, 503, 200]), [{"url": IND, "programme": None}],
                    retries=2)
    assert m["independent"][0]["id"] and not m["failures"]
    assert len(_page_calls(calls)) == 3


def test_plant_still_503_after_retries_is_logged_and_not_saved(tmp_path):
    """PLANT: the page never recovers: 1 + retries calls, failure with the status."""
    status = planted("fetch_retry_still_503")["STATUS"]
    m, calls = _run(tmp_path, _flaky([status]), [{"url": IND, "programme": None}], retries=2)
    assert len(_page_calls(calls)) == 3
    assert not m["independent"][0]["id"] and str(status) in m["failures"][0]["reason"]
    assert not [d for d in tmp_path.iterdir() if d.is_dir()]


def test_retries_zero_means_one_attempt(tmp_path):
    m, calls = _run(tmp_path, _flaky([503]), [{"url": IND, "programme": None}], retries=0)
    assert len(_page_calls(calls)) == 1 and m["failures"]


def test_robots_txt_503_is_retried_too(tmp_path):
    m, calls = _run(tmp_path, _flaky([200], robots_statuses=[503, 200]),
                    [{"url": IND, "programme": None}], retries=2)
    assert m["independent"][0]["id"]
    assert len([c for c in calls if c.endswith("robots.txt")]) == 2


def test_plant_404_page_is_not_retried(tmp_path):
    """PLANT: a 404 is final, one call only."""
    m, calls = _run(tmp_path, _flaky([404]), [{"url": IND, "programme": None}], retries=2)
    assert len(_page_calls(calls)) == 1
    assert "404" in m["failures"][0]["reason"] and not m["independent"][0]["id"]


def _robots_network_errors(n):
    """robots.txt raises a network error n times, then answers; the page always answers."""
    state = {"robots": 0}

    def handler(request):
        if request.url.path == "/robots.txt":
            state["robots"] += 1
            if state["robots"] <= n:
                raise httpx.ConnectTimeout("timed out", request=request)
            return httpx.Response(200, text="User-agent: *\nDisallow:\n")
        return httpx.Response(200, text=HTML)
    return handler


def test_known_good_robots_network_error_is_retried(tmp_path):
    """A one-off timeout on robots.txt (seen on kmk.org, 2026-12-02) must not lose the page."""
    m, calls = _run(tmp_path, _robots_network_errors(1), [{"url": IND, "programme": None}],
                    retries=2)
    assert m["independent"][0]["id"] and not m["failures"]


def test_plant_robots_network_error_every_time_fails_closed(tmp_path):
    """PLANT: robots.txt never answers -> the page is NOT requested (fail closed)."""
    m, calls = _run(tmp_path, _robots_network_errors(99), [{"url": IND, "programme": None}],
                    retries=2)
    assert not m["independent"][0]["id"] and "robots.txt" in m["failures"][0]["reason"]
    assert not _page_calls(calls)

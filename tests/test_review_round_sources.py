"""Review round on sources (2026-12-02). Written BEFORE the code. No network.
Planted errors live in tests/planted_errors/ (fetch_redirect_*, fetch_render_http_404,
fact_time_expired_variants, fact_value_names_other_institution, fetch_hand_saved_empty_file)."""
import builtins
import json
import runpy
from pathlib import Path

import httpx
import pytest

import pipeline.browser as browser
import pipeline.facts as facts
import pipeline.fetch as fetch
from pipeline.fact_decide import proof
from pipeline.facts import load_fields
from pipeline.fetch import fetch_all, write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
TODAY = "2026-12-02"
HTML = "<html><body><p>Der Studiengang ist akkreditiert bis 2030.</p></body></html>"
SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]},
                     2: {"domains": ["www.kmk.org", "antrag.akkreditierungsrat.de",
                                     "www.wissenschaftsrat.de", "akkreditierungsrat.de",
                                     "web.arbeitsagentur.de"]}},
           "blocked": {"domains": []},
           "hand_saved_only_hosts": ["antrag.akkreditierungsrat.de"]}


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def _run(tmp_path, handler, url, **kw):
    calls = []

    def record(request):
        calls.append(str(request.url))
        return handler(request)

    m = fetch_all([], [], SOURCES, tmp_path, independent=[{"url": url, "programme": None}],
                  transport=httpx.MockTransport(record), pause_seconds=0, backoff_seconds=0, **kw)
    return m, calls


def _ok_robots(request):
    return httpx.Response(200, text="User-agent: *\nDisallow:\n")


def _saved_dirs(tmp_path):
    return [d for d in tmp_path.iterdir() if d.is_dir()]


# ---- 1: redirect hops ----

def test_plant_redirect_to_hand_saved_host_is_never_requested(tmp_path):
    p = planted("fetch_redirect_to_hand_saved_host")

    def handler(request):
        if request.url.path == "/robots.txt":
            return _ok_robots(request)
        if request.url.host == "www.kmk.org":
            return httpx.Response(301, headers={"Location": p["TARGET"]})
        return httpx.Response(200, text=HTML)

    m, calls = _run(tmp_path, handler, p["START"])
    assert not [c for c in calls if "antrag." in c]
    assert m["failures"] and not m["independent"][0]["id"]
    assert not _saved_dirs(tmp_path)


def test_plant_redirect_to_robots_disallowed_host_is_never_requested(tmp_path):
    p = planted("fetch_redirect_robots_disallow")

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=p["ROBOTS"] if "wissenschaftsrat" in request.url.host
                                  else "User-agent: *\nDisallow:\n")
        if request.url.host == "www.kmk.org":
            return httpx.Response(302, headers={"Location": p["TARGET"]})
        return httpx.Response(200, text=HTML)

    m, calls = _run(tmp_path, handler, p["START"])
    assert [c for c in calls if "wissenschaftsrat" in c] == \
        ["https://www.wissenschaftsrat.de/robots.txt"]
    assert m["failures"] and not m["independent"][0]["id"]
    assert not _saved_dirs(tmp_path)


def test_plant_redirect_to_other_tier_is_not_followed(tmp_path):
    """Tier must equal the start's: tier 2 start -> tier 1 host is refused before the request."""
    def handler(request):
        if request.url.path == "/robots.txt":
            return _ok_robots(request)
        if request.url.host == "www.kmk.org":
            return httpx.Response(301, headers={"Location": "https://www.iu.de/y"})
        return httpx.Response(200, text=HTML)

    m, calls = _run(tmp_path, handler, "https://www.kmk.org/x")
    assert not [c for c in calls if "iu.de" in c] and m["failures"]


def test_plant_redirect_chain_stops_after_five_hops(tmp_path):
    p = planted("fetch_redirect_too_many_hops")

    def handler(request):
        if request.url.path == "/robots.txt":
            return _ok_robots(request)
        n = int(request.url.path.removeprefix("/r"))
        return httpx.Response(301, headers={"Location": f"https://www.kmk.org/r{n + 1}"})

    m, calls = _run(tmp_path, handler, p["START"])
    pages = [c for c in calls if not c.endswith("robots.txt")]
    assert len(pages) <= 6                      # start + at most 5 hops
    assert m["failures"] and not m["independent"][0]["id"] and not _saved_dirs(tmp_path)


def test_known_good_redirect_inside_same_host_is_followed_and_saved(tmp_path):
    def handler(request):
        if request.url.path == "/robots.txt":
            return _ok_robots(request)
        if request.url.path == "/x":
            return httpx.Response(301, headers={"Location": "/neu/seite"})
        return httpx.Response(200, text=HTML)

    m, calls = _run(tmp_path, handler, "https://www.kmk.org/x")
    sid = m["independent"][0]["id"]
    assert sid and not m["failures"]
    meta = json.loads((tmp_path / sid / "meta.json").read_text(encoding="utf-8"))
    assert meta["redirected_to"] == "https://www.kmk.org/neu/seite"


def test_client_does_not_auto_follow(tmp_path):
    """The hop request must come from fetch_all's own loop: a redirect to a refused host has
    zero requests even if the mock would answer 200 (covered above); here: 3xx without
    Location is a failure, not a saved page."""
    def handler(request):
        if request.url.path == "/robots.txt":
            return _ok_robots(request)
        return httpx.Response(301)

    m, _ = _run(tmp_path, handler, "https://www.kmk.org/x")
    assert m["failures"] and not m["independent"][0]["id"]


# ---- 2: browser contract ----

class Renderer:
    def __init__(self, statuses, final_url=None):
        self.calls, self.statuses, self.final_url = [], list(statuses), final_url
        self.allow_host = None

    def __call__(self, url, user_agent, allow_host):
        self.calls.append(url)
        self.allow_host = allow_host
        status = self.statuses[min(len(self.calls) - 1, len(self.statuses) - 1)]
        return (self.final_url or url, HTML, status)


IND = "https://web.arbeitsagentur.de/berufenet/x"


def _render(tmp_path, r, url=IND, **kw):
    return _run_render(tmp_path, r, url, **kw)


def _run_render(tmp_path, r, url, retries=1):
    calls = []

    def record(request):
        calls.append(str(request.url))
        return _ok_robots(request)

    m = fetch_all([], [], SOURCES, tmp_path,
                  independent=[{"url": url, "programme": None, "render": True}],
                  transport=httpx.MockTransport(record), pause_seconds=0, backoff_seconds=0,
                  renderer=r, retries=retries)
    return m, calls


def test_known_good_render_503_then_200_is_retried_and_saved(tmp_path):
    r = Renderer([503, 200])
    m, _ = _render(tmp_path, r, retries=1)
    assert len(r.calls) == 2 and m["independent"][0]["id"] and not m["failures"]


def test_plant_render_status_404_is_a_failure_and_not_retried(tmp_path):
    r = Renderer([planted("fetch_render_http_404")["STATUS"], 200])
    m, _ = _render(tmp_path, r, retries=2)
    assert len(r.calls) == 1
    assert "HTTP 404" in m["failures"][0]["reason"] and not m["independent"][0]["id"]
    assert not _saved_dirs(tmp_path)


def test_plant_render_final_url_other_host_still_refused(tmp_path):
    r = Renderer([200], final_url="https://cdn.example.com/x")
    m, _ = _render(tmp_path, r)
    assert m["failures"] and not m["independent"][0]["id"] and not _saved_dirs(tmp_path)


def test_render_receives_allow_host_for_own_site_only(tmp_path):
    r = Renderer([200])
    _render(tmp_path, r)
    allow = r.allow_host
    assert callable(allow)
    assert allow("web.arbeitsagentur.de") is True
    assert allow("rest.arbeitsagentur.de") is True
    assert allow("cdn.example.com") is False
    assert allow("evil-arbeitsagentur.de") is False


def test_plant_allow_host_refuses_hand_saved_only_host_of_same_site(tmp_path):
    r = Renderer([200])
    _render(tmp_path, r, url="https://akkreditierungsrat.de/js/app/")
    assert r.allow_host("www.akkreditierungsrat.de") is True
    assert r.allow_host("antrag.akkreditierungsrat.de") is False


def test_same_site_unit():
    assert hasattr(browser, "same_site"), "pipeline.browser.same_site is missing"
    assert browser.same_site("web.arbeitsagentur.de", "rest.arbeitsagentur.de") is True
    assert browser.same_site("web.arbeitsagentur.de", "web.arbeitsagentur.de") is True
    assert browser.same_site("web.arbeitsagentur.de", "cdn.example.com") is False
    assert browser.same_site("web.arbeitsagentur.de", "evil-arbeitsagentur.de") is False


# ---- 3: playwright optional ----

def test_playwright_renderer_is_none_without_playwright(monkeypatch):
    real = builtins.__import__

    def fake(name, *a, **k):
        if name.split(".")[0] == "playwright":
            raise ImportError("no playwright")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    assert browser.playwright_renderer() is None


# ---- 4: time limits ----

def tlp(value, quote):
    return facts.time_limit_problems(value, quote, TODAY)


def has_time(problems):
    return any(p.startswith("time:") for p in problems)


def test_plant_five_years_from_2021_fails_closed_but_2022_passes():
    assert has_time(tlp("x", "Die Hochschule wurde 2021 für fünf Jahre reakkreditiert."))
    assert tlp("x", "Die Hochschule wurde 2022 für fünf Jahre reakkreditiert.") == []


@pytest.mark.parametrize("quote", planted("fact_time_expired_variants")["EXPIRED"])
def test_plant_expired_wordings_fail(quote):
    assert has_time(tlp("x", quote)), quote


@pytest.mark.parametrize("quote", ["Zulassung bis 2000 Euro", "Stipendium bis 2000 €",
                                   "Beitrag bis 2000 EUR möglich"])
def test_known_good_bis_amount_is_not_a_time_limit(quote):
    assert tlp("x", quote) == []


def test_plant_invalid_date_gives_problem_and_never_raises():
    out = tlp("x", "Akkreditiert bis 31.02.2025")
    assert has_time(out)


# ---- 5: time check only for external fields ----

def _vp(field_key, quote, tmp_path):
    field = {f["key"]: f for f in load_fields()}[field_key]
    return facts.value_problems(field, "x", quote, None, "src_none", tmp_path, today=TODAY)


def test_iu_duration_quote_gives_no_time_problem(tmp_path):
    assert not has_time(_vp("duration", "Du studierst für 3 Jahre", tmp_path))


def test_plant_accreditation_quote_with_same_words_gives_time_problem(tmp_path):
    assert has_time(_vp("accreditation", "Du studierst für 3 Jahre", tmp_path))


# ---- 6: institution in the value ----

def _acc():
    return {f["key"]: f for f in load_fields()}["accreditation"]


def test_plant_value_naming_only_other_institution_is_a_problem():
    p = planted("fact_value_names_other_institution")
    out = facts.institution_problems(_acc(), p["QUOTE"], p["VALUE"])
    assert any(x.startswith("institution:") for x in out)


def test_known_good_value_and_quote_name_iu():
    assert facts.institution_problems(
        _acc(), "Die IU wurde 2024 akkreditiert", "IU akkreditiert 2024") == []
    assert facts.institution_problems(_acc(), "Die IU wurde 2024 akkreditiert") == []
    assert facts.institution_problems(_acc(), "Die IU wurde 2024 akkreditiert", None) == []


def test_plant_proof_has_names_the_university_check_failing_for_mannheim(tmp_path):
    p = runpy.run_path(str(PLANTED / "fact_other_institution.py"))
    write_snapshot(tmp_path, p["URL"],
                   f"<html><body><p>{p['QUOTE']}</p>"
                   "<p>Die IU Internationale Hochschule wurde 2024 reakkreditiert.</p></body></html>",
                   "2026-12-02T10:00:00Z", 2, {"role": "independent", "for_programme": None})
    bad = {c["check"]: c for c in proof({**p["RAW"], "programme": None}, tmp_path)}
    assert "names the university" in bad and bad["names the university"]["passed"] is False
    good_raw = {**p["RAW"], "programme": None, "value": "IU reakkreditiert 2024",
                "quote": "Die IU Internationale Hochschule wurde 2024 reakkreditiert."}
    good = {c["check"]: c for c in proof(good_raw, tmp_path)}
    assert good["names the university"]["passed"] is True


# ---- 7: import_hand_saved ----

def _cfg():
    return {"tiers": {1: {"domains": ["www.iu.de"]},
                      2: {"domains": ["antrag.akkreditierungsrat.de"]}},
            "blocked": {"domains": []},
            "hand_saved_only_hosts": ["antrag.akkreditierungsrat.de"]}


def _page(n, file, host="antrag.akkreditierungsrat.de"):
    return {"url": f"https://{host}/studiengang/{n}/", "programme": "x", "file": file,
            "fields": ["accreditation"]}


def test_plant_empty_and_wrong_host_pages_are_errors_others_still_imported(tmp_path):
    root = tmp_path / "repo"
    (root / "d").mkdir(parents=True)
    (root / "d" / "good.html").write_text(HTML, encoding="utf-8")
    (root / "d" / "empty.html").write_text("", encoding="utf-8")
    (root / "d" / "iu.html").write_text(HTML, encoding="utf-8")
    pages = [_page(1, "d/empty.html"), _page(2, "d/good.html"),
             _page(3, "d/iu.html", host="www.iu.de")]
    res = fetch.import_hand_saved(pages, _cfg(), tmp_path / "s", root)
    assert res["imported"] == ["src_antrag-akkreditierungsrat-de_studiengang_2"]
    assert {e["file"] for e in res["errors"]} == {"d/empty.html", "d/iu.html"}
    for e in res["errors"]:
        assert set(e) >= {"url", "file", "error"} and e["error"]


def test_reimport_unchanged_keeps_fetched_at_changed_gets_new(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "d").mkdir(parents=True)
    f = root / "d" / "a.html"
    f.write_text(HTML, encoding="utf-8")
    pages = [_page(1, "d/a.html")]
    out = tmp_path / "s"

    def stamp():
        sid = "src_antrag-akkreditierungsrat-de_studiengang_1"
        return json.loads((out / sid / "meta.json").read_text(encoding="utf-8"))["fetched_at"]

    monkeypatch.setattr(fetch, "_now", lambda: "2026-12-01T10:00:00Z")
    fetch.import_hand_saved(pages, _cfg(), out, root)
    first = stamp()
    monkeypatch.setattr(fetch, "_now", lambda: "2026-12-02T10:00:00Z")
    fetch.import_hand_saved(pages, _cfg(), out, root)
    assert stamp() == first
    f.write_text(HTML.replace("2030", "2031"), encoding="utf-8")
    fetch.import_hand_saved(pages, _cfg(), out, root)
    assert stamp() == "2026-12-02T10:00:00Z"

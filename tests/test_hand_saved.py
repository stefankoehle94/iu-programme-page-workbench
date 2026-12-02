"""Hand-saved sources (Stefan's conditions, 2026-12-02). Written BEFORE the code. No network.
Planted errors: tests/planted_errors/fetch_hand_saved_only_host.py, fact_waiting_for_hand_saved.py"""
import runpy
from pathlib import Path

import httpx
import pytest
import yaml

import pipeline.fetch as fetch
from pipeline.fact_decide import auto_decide
from pipeline.facts import build_fact_file, load_fields
from pipeline.fetch import fetch_all, verify_snapshot, write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors"
NOW = "2026-12-02T10:00:00Z"
HTML = "<html><body><p>Der Studiengang ist akkreditiert bis 2030.</p></body></html>"


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def _cfg(pages=()):
    return {"tiers": {1: {"domains": ["www.iu.de"]},
                      2: {"domains": ["akkreditierungsrat.de", "antrag.akkreditierungsrat.de"]}},
            "blocked": {"domains": []},
            "independent_fields": {"akkreditierungsrat.de": ["accreditation"],
                                   "antrag.akkreditierungsrat.de": ["accreditation"]},
            "hand_saved_only_hosts": ["antrag.akkreditierungsrat.de"],
            "hand_saved_pages": list(pages)}


def test_config_has_hand_saved_keys():
    src = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    assert "antrag.akkreditierungsrat.de" in src["hand_saved_only_hosts"]
    assert isinstance(src["hand_saved_pages"], list)
    for p in src["hand_saved_pages"]:
        assert {"url", "programme", "file", "fields"} <= set(p)


# ---- 2: hand-saved-only hosts are never requested ----

def test_plant_hand_saved_only_host_is_never_requested(tmp_path):
    """PLANT: listed in independent_pages, still no request (robots.txt included)."""
    url = planted("fetch_hand_saved_only_host")["URL"]
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, text=HTML)

    m = fetch_all([], [], _cfg(), tmp_path, independent=[{"url": url, "programme": "x"}],
                  transport=httpx.MockTransport(handler), pause_seconds=0)
    assert not [c for c in calls if "antrag.akkreditierungsrat.de" in c]
    assert not m["independent"][0]["id"]
    assert "hand-saved only" in m["failures"][0]["reason"]


def test_known_good_other_host_is_still_fetched(tmp_path):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow:\n")
        return httpx.Response(200, text=HTML)

    m = fetch_all([], [], _cfg(), tmp_path,
                  independent=[{"url": "https://akkreditierungsrat.de/x/", "programme": None}],
                  transport=httpx.MockTransport(handler), pause_seconds=0)
    assert m["independent"][0]["id"]


# ---- 3: import_hand_saved ----

def _pages(tmp_path):
    return [{"url": "https://antrag.akkreditierungsrat.de/studiengang/1/", "programme": "x",
             "file": "data/hand_saved/a.html", "fields": ["accreditation"]},
            {"url": "https://antrag.akkreditierungsrat.de/studiengang/2/", "programme": "x",
             "file": "data/hand_saved/missing.html", "fields": ["accreditation"]}]


@pytest.fixture
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no network")
    monkeypatch.setattr(httpx.Client, "send", boom)


def test_import_hand_saved_imports_present_and_lists_waiting(tmp_path, no_network):
    root = tmp_path / "repo"
    (root / "data" / "hand_saved").mkdir(parents=True)
    (root / "data" / "hand_saved" / "a.html").write_text(HTML, encoding="utf-8")
    pages = _pages(tmp_path)
    out = tmp_path / "sources"
    res = fetch.import_hand_saved(pages, _cfg(pages), out, root)
    assert res["imported"] == ["src_antrag-akkreditierungsrat-de_studiengang_1"]
    assert verify_snapshot(out / res["imported"][0]) == []
    assert res["waiting"] == [{"url": pages[1]["url"], "file": pages[1]["file"],
                               "fields": ["accreditation"]}]


def test_plant_import_hand_saved_nothing_present_imports_nothing(tmp_path, no_network):
    """PLANT: no file saved yet -> nothing imported, everything waiting, nothing written."""
    pages = _pages(tmp_path)
    res = fetch.import_hand_saved(pages, _cfg(pages), tmp_path / "s", tmp_path)
    assert res["imported"] == [] and len(res["waiting"]) == 2


# ---- 4 + 5: waiting gaps and exception ----

@pytest.fixture
def fields():
    return load_fields()


def _gap(doc, key):
    return {g["field"]: g for g in doc["gaps"]}[key]


def test_plant_waiting_field_stays_a_gap_with_url_and_file(tmp_path, fields):
    """PLANT: page not saved yet."""
    page = planted("fact_waiting_for_hand_saved")["PAGE"]
    (tmp_path / "s").mkdir()
    doc = build_fact_file("x", [], fields, tmp_path / "s", _cfg([page]))
    assert doc["waiting_for_hand_saved"]["accreditation"] == [
        {"url": page["url"], "file": page["file"]}]
    assert "accreditation" not in {f["field"] for f in doc["facts"]}
    reason = _gap(doc, "accreditation")["reason"]
    assert reason.startswith("waiting for hand-saved source")
    assert page["url"] in reason and page["file"] in reason
    doc2, _ = auto_decide(doc, fields, tmp_path / "s", "B.A.", [])
    assert _gap(doc2, "accreditation")["reason"] == reason


def test_other_programme_page_is_not_waited_for(tmp_path, fields):
    page = {**planted("fact_waiting_for_hand_saved")["PAGE"], "programme": "other"}
    (tmp_path / "s").mkdir()
    doc = build_fact_file("x", [], fields, tmp_path / "s", _cfg([page]))
    assert not doc["waiting_for_hand_saved"].get("accreditation")
    assert not _gap(doc, "accreditation")["reason"].startswith("waiting")


def test_page_with_programme_none_is_waited_for(tmp_path, fields):
    page = {**planted("fact_waiting_for_hand_saved")["PAGE"], "programme": None}
    (tmp_path / "s").mkdir()
    doc = build_fact_file("x", [], fields, tmp_path / "s", _cfg([page]))
    assert doc["waiting_for_hand_saved"]["accreditation"]


def test_known_good_saved_page_is_no_longer_waited_for(tmp_path, fields):
    page = planted("fact_waiting_for_hand_saved")["PAGE"]
    d = tmp_path / "s"
    write_snapshot(d, page["url"], HTML, NOW, 2, {"role": "independent", "for_programme": "x"})
    doc = build_fact_file("x", [], fields, d, _cfg([page]))
    assert not doc["waiting_for_hand_saved"].get("accreditation")
    assert not _gap(doc, "accreditation")["reason"].startswith("waiting")


def test_plant_top_fact_exception_tells_which_page_to_save_and_where(tmp_path, fields):
    """PLANT: top fact missing because the page is not saved yet."""
    page = planted("fact_waiting_for_hand_saved")["PAGE"]
    (tmp_path / "s").mkdir()
    doc = build_fact_file("x", [], fields, tmp_path / "s", _cfg([page]))
    _, decisions = auto_decide(doc, fields, tmp_path / "s", "B.A.", ["accreditation"])
    exc = [d for d in decisions if d["action"] == "exception"
           and d.get("exception_kind") == "top_fact_gap"
           and d["subject"] == "field:accreditation"]
    assert len(exc) == 1
    assert page["url"] in exc[0]["reason"] and page["file"] in exc[0]["reason"]
    assert exc[0]["evidence"]["url"] == page["url"]
    assert exc[0]["evidence"]["file"] == page["file"]

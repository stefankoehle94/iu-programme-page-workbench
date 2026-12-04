"""A programme needs no existing page of ours to be created (the user 2026-12-04: "We should not
need an existing page to create a new one"; Control's task). Written BEFORE the code.

1. hub_url empty: the programme's iu.de page is found in iu.de's own navigation (the programme
   links in any saved iu.de page), by name and degree level (B.* -> /bachelor/, M.* -> /master/).
   Exactly one match is picked; none or several -> no page, with the candidates logged.
2. IU-wide pages are fetched for a single programme too, so a programme without its own page
   still gets IU-wide facts; brief facts count as IU facts for that programme; nothing else.
Fixtures: a saved iu.de page (its navigation lists every programme); fake HTTP, no network.
"""
import gzip
import json
from pathlib import Path

import httpx
import pytest
import yaml

from pipeline.facts import build_fact_file, load_fields
from pipeline.fetch import fetch_all, write_snapshot
from pipeline.hub_finder import find_hub

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).parent / "fixtures" / "basics"
NOW = "2026-12-04T10:00:00Z"
CFG = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
NAV = gzip.open(FIX / "sa_hub.html.gz", "rt", encoding="utf-8").read()   # any iu.de page
SA = "https://www.iu.de/bachelor/soziale-arbeit/"


def _nav(base):
    return write_snapshot(base, SA, NAV, NOW, 1, {"programme": "soziale-arbeit", "role": "hub"})


def _prog(name, degree, slug="neu"):
    return {"slug": slug, "name": name, "degree": degree, "hub_url": ""}


# ---------------- 1. find the page in iu.de's navigation ----------------

def test_informatik_bachelor_found_in_navigation(tmp_path):
    _nav(tmp_path)
    res = find_hub(_prog("Informatik", "B.Sc.", "informatik"), tmp_path)
    assert res["url"] == "https://www.iu.de/bachelor/informatik/"
    urls = {c["url"] for c in res["candidates"]}
    assert "https://www.iu.de/master/informatik/" in urls          # logged, not picked
    assert "https://www.iu.de/bachelor/wirtschaftsinformatik/" not in urls   # whole name only
    assert "bachelor" in res["reason"]


def test_master_degree_picks_the_master_page(tmp_path):
    _nav(tmp_path)
    assert find_hub(_prog("Informatik", "M.Sc."), tmp_path)["url"] == \
        "https://www.iu.de/master/informatik/"


def test_planted_unknown_programme_finds_nothing(tmp_path):
    _nav(tmp_path)
    res = find_hub(_prog("Zauberkunde", "B.A."), tmp_path)
    assert res["url"] is None and res["candidates"] == [] and res["reason"]


def test_planted_two_matches_are_not_guessed(tmp_path):
    """Unknown degree level (e.g. MBA-like "Diplom"): bachelor AND master match -> no pick."""
    _nav(tmp_path)
    res = find_hub(_prog("Informatik", "Diplom"), tmp_path)
    assert res["url"] is None and len(res["candidates"]) == 2 and "2" in res["reason"]


def test_no_saved_page_means_no_navigation(tmp_path):
    res = find_hub(_prog("Informatik", "B.Sc."), tmp_path)
    assert res["url"] is None and "navigation" in res["reason"]


def test_finder_names_no_programme():
    from tests.test_programme_agnostic import find_programme_mentions, programme_terms
    assert find_programme_mentions([ROOT / "pipeline" / "hub_finder.py"], programme_terms()) == []


# ---------------- fetch: empty hub_url, end to end with fake HTTP ----------------

def _transport(pages, calls):
    def handler(req):
        url = str(req.url)
        calls.append(url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if url in pages:
            return httpx.Response(200, text=pages[url])
        return httpx.Response(404, text="")
    return httpx.MockTransport(handler)


HUB = ('<html><body><h1>Informatik (B.Sc.)</h1>'
       '<a href="/bachelor/informatik/fernstudium/">Fernstudium</a></body></html>')
MODEL = "<html><body><h1>Fernstudium Informatik</h1></body></html>"
WIDE = "https://www.iu.de/hochschule/faq/"
WIDE_HTML = "<html><body><p>Keiner unserer Studiengänge ist mit NC belegt.</p></body></html>"


def test_fetch_finds_the_hub_and_its_models_and_iu_wide(tmp_path):
    calls = []
    pages = {"https://www.iu.de/": NAV, "https://www.iu.de/bachelor/informatik/": HUB,
             "https://www.iu.de/bachelor/informatik/fernstudium/": MODEL, WIDE: WIDE_HTML}
    cfg = {**CFG, "navigation_pages": ["https://www.iu.de/"]}
    m = fetch_all([_prog("Informatik", "B.Sc.", "informatik")], [{"url": WIDE}], cfg, tmp_path,
                  only="informatik", transport=_transport(pages, calls), pause_seconds=0,
                  backoff_seconds=0)
    entry = m["programmes"]["informatik"]
    assert entry["hub"] == "src_iu-de_bachelor_informatik"
    assert entry["hub_search"]["url"] == "https://www.iu.de/bachelor/informatik/"
    assert entry["models"] == {"fernstudium": "src_iu-de_bachelor_informatik_fernstudium"}
    meta = json.loads((tmp_path / entry["hub"] / "meta.json").read_text(encoding="utf-8"))
    assert meta["programme"] == "informatik" and meta["role"] == "hub"
    assert meta["found_by"] == "navigation"
    assert [w["id"] for w in m["iu_wide"]] == ["src_iu-de_hochschule_faq"]   # single programme too
    nav = json.loads((tmp_path / "src_iu-de" / "meta.json").read_text(encoding="utf-8"))
    assert nav["role"] == "navigation" and "programme" not in nav


def test_fetch_without_any_iu_page_keeps_going(tmp_path):
    calls = []
    cfg = {**CFG, "navigation_pages": ["https://www.iu.de/"]}
    m = fetch_all([_prog("Zauberkunde", "B.A.")], [{"url": WIDE}], cfg, tmp_path, only="neu",
                  transport=_transport({"https://www.iu.de/": NAV, WIDE: WIDE_HTML}, calls),
                  pause_seconds=0, backoff_seconds=0)
    entry = m["programmes"]["neu"]
    assert entry["hub"] is None and entry["hub_search"]["url"] is None
    assert [w["id"] for w in m["iu_wide"]] == ["src_iu-de_hochschule_faq"]


def test_navigation_page_is_never_a_fact_source(tmp_path, monkeypatch):
    from pipeline import run
    write_snapshot(tmp_path, "https://www.iu.de/", NAV, NOW, 1, {"role": "navigation"})
    monkeypatch.setattr(run, "SOURCES_DIR", tmp_path)
    assert run._sources_for("neu") == []


# ---------------- 2./3. a programme without its own page ----------------

BRIEF = {"programme": "neu", "name": "Neu", "degree": "B.Sc.",
         "provided_by": "IU Studiengangsleitung", "provided_at": "2026-12-04",
         "fields": {"duration": [{"model": None, "text": "Das Studium dauert 36 Monate."}]}}


def test_no_page_programme_gets_iu_wide_and_brief_facts_only(tmp_path, monkeypatch):
    from pipeline import run
    from pipeline.brief_source import brief_raws, snapshot_brief
    src, briefs = tmp_path / "sources", tmp_path / "briefs"
    briefs.mkdir()
    (briefs / "neu.yaml").write_text(yaml.safe_dump(BRIEF, allow_unicode=True), encoding="utf-8")
    wide = write_snapshot(src, WIDE, WIDE_HTML, NOW, 1, {"role": "iu_wide", "question": "general"})
    _nav(src)                                         # another programme's page: not ours
    bid, problems = snapshot_brief("neu", briefs, src)
    assert bid and problems == []
    monkeypatch.setattr(run, "SOURCES_DIR", src)
    assert set(run._sources_for("neu")) == {wide.name, bid}

    raws = brief_raws("neu", briefs, bid) + [
        {"field": "nc", "value": "Kein NC", "quote": "Keiner unserer Studiengänge ist mit NC belegt.",
         "source_id": wide.name},
        {"field": "price", "value": "199 € im Monat", "quote": "Das Studium kostet 199 € im Monat.",
         "source_id": wide.name},                                 # PLANTED: not on the page
        {"field": "nc", "value": "Kein NC", "quote": "Gute Neuigkeiten: Die IU verzichtet ganz "
         "bewusst auf einen Numerus Clausus (NC).", "source_id": "src_iu-de_bachelor_soziale-arbeit"}]
    doc = build_fact_file("neu", raws, load_fields(), src, CFG)
    got = sorted((f["field"], f["source_id"]) for f in doc["facts"])
    assert got == [("duration", bid), ("nc", wide.name)]
    why = " ".join(p for r in doc["rejected"] for p in r["problems"])
    assert "word for word" in why and "soziale-arbeit" in why


def test_cli_logs_the_pick_and_candidates_once(tmp_path, monkeypatch, capsys):
    from pipeline import decisions, run
    search = {"url": "https://www.iu.de/bachelor/informatik/", "reason": "the only link",
              "candidates": [{"url": "https://www.iu.de/bachelor/informatik/", "text": "Informatik",
                              "level": "bachelor"},
                             {"url": "https://www.iu.de/master/informatik/", "text": "Informatik",
                              "level": "master"}]}
    man = {"programmes": {"informatik": {"hub": "src_x", "models": {}, "hub_search": search}},
           "iu_wide": [], "independent": [], "reused": [], "changed": [], "failures": []}
    monkeypatch.setattr(run, "fetch_all", lambda *a, **k: man)
    monkeypatch.setattr(run, "playwright_renderer", lambda: None)
    monkeypatch.setattr(run, "SOURCES_DIR", tmp_path / "s")
    (tmp_path / "s").mkdir()
    monkeypatch.setattr(decisions, "DECISIONS_DIR", tmp_path / "d")
    monkeypatch.setattr(run, "_load", lambda n: {"programmes": [{"slug": "informatik"}]}
                        if n == "programmes.yaml" else {})
    for _ in range(2):
        run.main(["fetch", "--programme", "informatik"])
    log = decisions.load_decisions(tmp_path / "d", "informatik")
    hub = [d for d in log if d["subject"] == "source:hub"]
    assert len(hub) == 1 and hub[0]["action"] == "pick"
    assert len(hub[0]["evidence"]["candidates"]) == 2
    assert "master/informatik" in capsys.readouterr().out



def test_failed_navigation_fetch_is_not_a_source_failure(tmp_path):
    calls = []
    cfg = {**CFG, "navigation_pages": ["https://www.iu.de/"]}
    m = fetch_all([_prog("Zauberkunde", "B.A.")], [{"url": WIDE}], cfg, tmp_path, only="neu",
                  transport=_transport({WIDE: WIDE_HTML}, calls), pause_seconds=0,
                  backoff_seconds=0)
    assert m["failures"] == [] and m["navigation_failures"]
    assert m["programmes"]["neu"]["hub"] is None


def test_navigation_is_read_before_older_saved_pages(tmp_path):
    """The pick comes from the fresh navigation page, even when an older saved page also has a
    matching link; the navigation page is fetched once per run, not per programme."""
    calls = []
    _nav(tmp_path)
    cfg = {**CFG, "navigation_pages": ["https://www.iu.de/"]}
    progs = [_prog("Informatik", "B.Sc.", "informatik"), _prog("Zauberkunde", "B.A.", "z")]
    fetch_all(progs, [], cfg, tmp_path, transport=_transport(
        {"https://www.iu.de/": NAV, "https://www.iu.de/bachelor/informatik/": HUB}, calls),
        pause_seconds=0, backoff_seconds=0)
    assert calls.count("https://www.iu.de/") == 1


def test_short_name_is_not_matched(tmp_path):
    _nav(tmp_path)
    res = find_hub({**_prog("Zauberkunde", "B.Sc."), "short_name": "Informatik"}, tmp_path)
    assert res["url"] is None

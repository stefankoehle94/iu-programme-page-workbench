"""Wiring of discovery into run.py and facts.py (2026-12-02): decision per field, stale
independent snapshots, search snapshots never count as a host being checked. Written BEFORE
the fixes. Planted: tests/planted_errors/discover_stale_independent.py and
discover_unfetched_search_only.py."""
import json
import runpy
from pathlib import Path

import yaml

import pipeline.run as run_mod
from pipeline.decisions import load_decisions
from pipeline.facts import build_fact_file, independent_checked, independent_unfetched, load_fields
from pipeline.fetch import write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
NOW = "2026-12-02T10:00:00+00:00"
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["web.arbeitsagentur.de"]}},
       "blocked": {"domains": []},
       "independent_fields": {"web.arbeitsagentur.de": ["career_fields"]}}
SLUG = "soziale-arbeit"


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def snap(base, url, extra):
    return write_snapshot(base, url, "<html><body><p>x</p></body></html>", NOW, 2, extra).name


# ---- run._discover_sources logs one decision per field ----

def _patch_discovery(monkeypatch, tmp_path, decisions):
    import pipeline.decisions as dec
    import pipeline.discover as disc
    monkeypatch.setattr(dec, "DECISIONS_DIR", tmp_path)
    monkeypatch.setattr(disc, "load_rules", lambda *a, **k: [])
    monkeypatch.setattr(disc, "discover", lambda *a, **k: {"pages": [], "decisions": decisions})
    monkeypatch.setattr(run_mod, "playwright_renderer", lambda *a, **k: None)


def test_discover_sources_logs_one_decision_per_field_and_nothing_new_twice(tmp_path, monkeypatch):
    ds = [{"rule": "r1", "field": f, "fields": [f], "action": "none", "reason": "disabled"}
          for f in ("state_recognition", "accreditation")]
    _patch_discovery(monkeypatch, tmp_path, ds)
    slug = yaml.safe_load((run_mod.ROOT / "config" / "programmes.yaml")
                          .read_text(encoding="utf-8"))["programmes"][0]["slug"]
    run_mod._discover_sources(slug)
    logged = load_decisions(tmp_path, slug)
    assert sorted(d["subject"] for d in logged) == ["source:r1:accreditation",
                                                    "source:r1:state_recognition"]
    run_mod._discover_sources(slug)
    assert len(load_decisions(tmp_path, slug)) == 2


# ---- stale independent snapshots ----

def _stale_dir(tmp_path):
    p = planted("discover_stale_independent")
    d = tmp_path / "sources"
    ind = {"role": "independent", "for_programme": SLUG}
    old = snap(d, p["OLD_URL"], ind)
    new = snap(d, p["NEW_URL"], ind)
    iu = snap(d, "https://www.iu.de/bachelor/soziale-arbeit/", {"programme": SLUG})
    wide = snap(d, "https://www.iu.de/wide/", {"role": "iu_wide"})
    hand = snap(d, "https://antrag.akkreditierungsrat.de/x",
                {"role": "independent", "for_programme": SLUG, "fetch_method": "hand-saved"})
    return d, p, dict(old=old, new=new, iu=iu, wide=wide, hand=hand)


def test_plant_stale_independent_snapshot_is_not_listed(tmp_path, monkeypatch):
    d, p, ids = _stale_dir(tmp_path)
    monkeypatch.setattr(run_mod, "SOURCES_DIR", d)
    out = run_mod._sources_for(SLUG, selected={p["NEW_URL"]})
    assert ids["old"] not in out and ids["new"] in out


def test_selected_does_not_touch_iu_wide_or_hand_saved(tmp_path, monkeypatch):
    d, p, ids = _stale_dir(tmp_path)
    monkeypatch.setattr(run_mod, "SOURCES_DIR", d)
    out = run_mod._sources_for(SLUG, selected=set())
    assert {ids["iu"], ids["wide"], ids["hand"]} <= set(out)
    assert ids["old"] not in out and ids["new"] not in out


def test_known_good_selected_none_lists_all_independent(tmp_path, monkeypatch):
    d, p, ids = _stale_dir(tmp_path)
    monkeypatch.setattr(run_mod, "SOURCES_DIR", d)
    assert {ids["old"], ids["new"]} <= set(run_mod._sources_for(SLUG))


def test_plant_stale_snapshot_does_not_count_as_checked(tmp_path):
    d, p, ids = _stale_dir(tmp_path)
    assert ids["old"] in independent_checked(SLUG, d, CFG)["career_fields"]
    got = independent_checked(SLUG, d, CFG, selected={p["NEW_URL"]})
    assert got["career_fields"] == [ids["new"]]


def test_build_fact_file_passes_selected_through(tmp_path):
    d, p, ids = _stale_dir(tmp_path)
    doc = build_fact_file(SLUG, [], load_fields(), d, CFG, selected={p["NEW_URL"]})
    assert doc["independent_checked"]["career_fields"] == [ids["new"]]


# ---- search snapshots do not make a host "fetched" ----

def test_plant_search_snapshot_does_not_count_as_fetched_host(tmp_path):
    d = tmp_path / "s"
    snap(d, planted("discover_unfetched_search_only")["URL"],
         {"role": "search", "programme": SLUG, "for_programme": SLUG})
    assert independent_unfetched(SLUG, d, CFG)["career_fields"] == ["web.arbeitsagentur.de"]


def test_known_good_independent_snapshot_counts_as_fetched_host(tmp_path):
    d = tmp_path / "s"
    snap(d, "https://web.arbeitsagentur.de/berufenet/beruf/1",
         {"role": "independent", "for_programme": SLUG})
    assert "career_fields" not in independent_unfetched(SLUG, d, CFG)

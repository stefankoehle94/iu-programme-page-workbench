"""Decision (b), 2026-12-02: optional `short_name` per programme in config/programmes.yaml, used
by the H1: "{short} studieren: {name}" (since 2026-12-02 the degree sits in the subline,
never in the H1; tests/test_h1_keyword.py). Offline, FakeRunner. Tests first.

Contracts pinned (from the brief):
  config/build.yaml: h1_short "{short} studieren: {name} ({degree})",
                     h1_short_no_degree "{short} studieren: {name}"; h1 / h1_with_degree unchanged.
  loop.assemble(out, programme, usable, build_cfg, keyword_map=None): non-empty (not blank)
    programme["short_name"] -> h1_short (degree = short form in brackets of the degree fact) or
    h1_short_no_degree without a degree fact. h1_fact_ids unchanged. Else today's H1.
  keyword_placement passes for primary "tw studieren" with that H1; fails without short_name.
  config/programmes.yaml: short_name BWL on betriebswirtschaftslehre only.
Planted errors: tests/planted_errors/build_short_name/*.py, each defines programme() and
  must keep the H1 free of the short name (blank short_name) or fail the placement check.
"""
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build import gates
from pipeline.build.loop import assemble
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_price_gap as fpg

ROOT = fx.ROOT
PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_short_name"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
MADE_UP = {"slug": "testprogramm", "name": "Testwissenschaft", "degree": "B.A."}


def prog(**extra):
    return {**MADE_UP, **extra}


def usable(with_degree=True, value="Bachelor of Arts (B.A.)"):
    doc = fx.fact_doc()
    for f in doc["facts"]:
        if f["id"] == "f_deg":
            f["value"] = value
    return [f for f in doc["facts"] if f["status"] in fx.ALLOWED
            and (with_degree or f["field"] != "degree")]


def h1_of(programme, **kw):
    out = fx.good_writer_output()
    return assemble(out, programme, usable(**kw), fx.build_cfg(), keyword_map=None)


def test_real_build_yaml_has_the_short_templates():
    cfg = fx.real_build_cfg()
    assert cfg["h1_short"] == "{short} studieren: {name}"
    assert cfg["h1"] == "{name} studieren" and cfg["h1_subline"] == "{level} · {degree}"


def test_short_name_h1_with_degree():
    page = h1_of(prog(short_name="TW"))
    assert page["h1"] == "TW studieren: Testwissenschaft"
    assert page["h1_subline"] == "Bachelor · B.A." and page["h1_fact_ids"] == ["f_deg"]


def test_short_name_h1_without_degree_fact():
    page = h1_of(prog(short_name="TW"), with_degree=False)
    assert page["h1"] == "TW studieren: Testwissenschaft" and page["h1_fact_ids"] == []


@pytest.mark.parametrize("short", [None, "", "   ", "\t"])
def test_blank_or_missing_short_name_keeps_todays_h1(short):
    p = prog() if short is None else prog(short_name=short)
    assert h1_of(p)["h1"] == "Testwissenschaft studieren"
    assert h1_of(p, with_degree=False)["h1"] == "Testwissenschaft studieren"
    assert h1_of(prog())["h1"] == h1_of(p)["h1"]


def test_missing_key_equals_none():
    assert h1_of(prog(short_name=None))["h1"] == h1_of(prog())["h1"]


def keyword_map_tw():
    return fx.keyword_map([fx.primary_entry("tw studieren")])


def placement(programme, tmp_path):
    r = fpg.run(tmp_path, doc=fx.fact_doc(), decisions=[], programme=programme,
                writer=_writer(), keyword_map=keyword_map_tw(), cfg=fx.build_cfg())
    gate = next(g for rnd in r["report"]["rounds"] for g in rnd["gates"]
                if g["name"] == "keyword_placement")
    return r, gate


def _writer():
    return fx.good_writer_output(title="TW studieren: Zugang, Kosten, Dauer")


def test_placement_passes_with_the_short_h1(tmp_path):
    r, gate = placement(prog(short_name="TW"), tmp_path)
    assert r["page"]["h1"].startswith("TW studieren: Testwissenschaft")
    assert gate["passed"] is True, gate


def test_page_json_h1_is_the_short_h1(tmp_path):
    r, _ = placement(prog(short_name="TW"), tmp_path)
    assert "<h1" in r["html"] and "TW studieren: Testwissenschaft" in r["html"]


@pytest.mark.parametrize("path", PLANTS, ids=lambda p: p.stem)
def test_planted_errors_fail_placement(path, tmp_path):
    plant = runpy.run_path(str(path))
    r, gate = placement(plant["programme"](), tmp_path)
    assert "tw studieren" not in r["page"]["h1"].lower()
    assert gate["passed"] is False, (path.name, gate)


def test_plants_exist_and_say_what_they_plant():
    assert len(PLANTS) >= 2
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("# PLANTS:") and "Must" in first, p.name


def test_real_programmes_only_bwl_has_a_short_name():
    progs = yaml.safe_load((ROOT / "config" / "programmes.yaml").read_text(encoding="utf-8"))["programmes"]
    shorts = {p["slug"]: p.get("short_name") for p in progs if p.get("short_name")}
    assert shorts == {"betriebswirtschaftslehre": "BWL"}


def test_no_programme_name_hardcoded_for_the_short_name():
    src = (ROOT / "pipeline" / "build" / "loop.py").read_text(encoding="utf-8")
    assert "BWL" not in src and "Betriebswirtschaft" not in src

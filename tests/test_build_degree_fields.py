"""Degree-aware top facts and gaps: a Master is not held back by Bachelor admission fields.
Offline, FakeRunner. Plants: tests/planted_errors/build_degree/*.py (scenario() -> kwargs)."""
import importlib
from pathlib import Path

import yaml

from pipeline.build.inputs import page_gaps
from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build_degree import fixtures as fd
from tests.test_build_loop import FakeRunner, M

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_degree"


def go(tmp_path, programme, doc, settings=None, writer=None, runner=None):
    runner = runner or FakeRunner(writer_outputs=[writer or fx.good_writer_output()])
    return build_page(programme, doc, runner, settings=settings or fx.settings(),
                      build_cfg=fx.build_cfg(), models=M, source_urls=fx.make_sources(tmp_path),
                      sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary())


def plant(name):
    return importlib.import_module(f"tests.planted_errors.build_degree.{name}").scenario()


def gaps_of(r):
    return r["report"]["decision"]["top_fact_gaps"]


# ---- 2. config ----
def test_real_build_yaml_admission_fields():
    cfg = yaml.safe_load((fx.ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))
    adm = next(s for s in cfg["sections"] if s["key"] == "admission")
    # nc moved to why_iu (overview basics 2026-12-04: each field in one section)
    assert adm["fields"] == ["admission_abitur", "admission_ohne_abitur", "admission_first_degree"]


# ---- 1. top facts ----
def test_master_with_first_degree_fact_has_no_admission_gap(tmp_path):
    r = go(tmp_path, fd.MASTER, fd.doc("first_degree"), writer=fd.writer_first())
    g = gaps_of(r)
    assert "admission_abitur" not in g and "admission_first_degree" not in g, g


def test_planted_master_without_first_degree_is_a_gap(tmp_path):
    s = plant("master_missing_first_degree")
    g = gaps_of(go(tmp_path, s["programme"], s["doc"]))
    assert "admission_first_degree" in g and "admission_abitur" not in g


def test_planted_bachelor_without_abitur_is_still_a_gap(tmp_path):
    s = plant("bachelor_missing_abitur")
    r = go(tmp_path, s["programme"], s["doc"])
    assert "admission_abitur" in gaps_of(r) and r["status"] != "auto_released"


def test_bachelor_with_abitur_has_no_gap(tmp_path):
    r = go(tmp_path, fd.BACHELOR, fd.doc("abitur"))
    assert "admission_abitur" not in gaps_of(r)


def test_planted_empty_after_filtering_is_not_run_never_a_pass(tmp_path):
    s = plant("master_top_facts_empty_after_filter")
    r = go(tmp_path, s["programme"], s["doc"], settings=s["settings"], writer=fd.writer_first())
    gates = {(g["name"] if isinstance(g, dict) else g.name): g
             for g in r["report"]["rounds"][-1]["gates"]} if r["report"]["rounds"] else {}
    top = gates.get("top_facts")
    if top is not None:
        st = top["status"] if isinstance(top, dict) else top.status
        assert st == "not_run", st
    assert r["status"] != "auto_released"
    assert "top_facts" in r["report"]["decision"]["not_run"]


def test_unknown_degree_keeps_every_field(tmp_path):
    for degree in ("MBA", ""):
        prog = {**fd.BACHELOR, "degree": degree}
        r = go(tmp_path, prog, fd.doc("first_degree"))
        assert "admission_abitur" in gaps_of(r), degree


def test_no_top_facts_list_is_still_not_run(tmp_path):
    s = fx.settings()
    s.pop("top_facts")
    r = go(tmp_path, fd.MASTER, fd.doc("first_degree"), settings=s, writer=fd.writer_first())
    assert "top_facts" in r["report"]["decision"]["not_run"]
    assert r["status"] != "auto_released"


# ---- 3. page_gaps ----
def _fields(gaps):
    return {g["field"] for g in gaps}


def test_page_gaps_without_degree_flags_every_field():
    secs = fx.real_build_cfg()["sections"]
    assert {"admission_abitur", "admission_ohne_abitur", "admission_first_degree"} <= _fields(
        page_gaps([], secs))
    assert _fields(page_gaps([], secs)) == _fields(page_gaps([], secs, degree=None))


def test_planted_page_gaps_master_skips_bachelor_fields():
    secs = fx.real_build_cfg()["sections"]
    sc = plant("master_gap_list_bachelor_fields")
    f = _fields(page_gaps(sc["usable"], secs, degree=sc["degree"]))
    assert "admission_first_degree" in f and "nc" in f
    assert not f & {"admission_abitur", "admission_ohne_abitur"}


def test_page_gaps_bachelor_skips_first_degree():
    secs = fx.real_build_cfg()["sections"]
    f = _fields(page_gaps([], secs, degree="B.A."))
    assert "admission_first_degree" not in f
    assert {"admission_abitur", "admission_ohne_abitur"} <= f


def test_report_gaps_follow_the_degree(tmp_path):
    m = _fields(go(tmp_path, fd.MASTER, fd.doc("none"))["report"]["gaps"])
    b = _fields(go(tmp_path, fd.BACHELOR, fd.doc("none"))["report"]["gaps"])
    assert "admission_abitur" not in m and "admission_first_degree" in m
    assert "admission_first_degree" not in b and "admission_abitur" in b


# ---- 4. writer brief ----
def test_master_admission_fact_reaches_the_writer(tmp_path):
    import json
    runner = FakeRunner(writer_outputs=[fd.writer_first()])
    go(tmp_path, fd.MASTER, fd.doc("first_degree"), runner=runner)
    user = next(c["user"] for c in runner.calls if c["role"] == "writer")
    payload = json.loads(user) if isinstance(user, str) else user
    adm = next(s for s in payload["sections"] if s["key"] == "admission")
    assert "f_first" in [f["id"] for f in adm["facts"]]


# ---- code review 2026-12-02 ----
def test_a_field_unknown_to_fact_fields_is_never_dropped_from_gaps():
    """A section field missing from config/fact_fields.yaml stays a gap for any degree."""
    sections = [{"key": "x", "fields": ["made_up_field"]}]
    assert [g["field"] for g in page_gaps([], sections, "M.Sc.")] == ["made_up_field"]
    assert [g["field"] for g in page_gaps([], sections, "B.A.")] == ["made_up_field"]


def test_every_section_field_and_top_fact_is_known_to_fact_fields():
    from pipeline.facts import load_fields
    known = {f["key"] for f in load_fields()}
    cfg = fx.build_cfg()
    for s in cfg["sections"]:
        assert set(s.get("fields") or []) <= known, s["key"]
    settings = yaml.safe_load((fx.ROOT / "config/settings.yaml").read_text(encoding="utf-8"))
    assert set(settings["top_facts"]) <= known


def test_a_bachelor_admission_fact_never_reaches_a_master_writer(tmp_path):
    import json
    d = fd.doc("first_degree")
    d["facts"].append(fx._fact("f_abitur", "admission_abitur", "Abitur oder Fachabitur",
                               "Zugang mit Abitur oder Fachabitur.", "approved"))
    runner = FakeRunner(writer_outputs=[fd.writer_first()])
    go(tmp_path, fd.MASTER, d, runner=runner)
    user = next(c["user"] for c in runner.calls if c["role"] == "writer")
    payload = json.loads(user) if isinstance(user, str) else user
    ids = [f["id"] for s in payload["sections"] for f in s.get("facts") or []]
    assert "f_first" in ids and "f_abitur" not in ids


def test_a_programme_without_a_degree_key_keeps_every_field(tmp_path):
    prog = {k: v for k, v in fd.MASTER.items() if k != "degree"}
    r = go(tmp_path, prog, fd.doc("none"))
    assert "admission_abitur" in gaps_of(r)              # the safe direction: nothing dropped

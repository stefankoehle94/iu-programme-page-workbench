"""Keywords per page (real-run findings 2026-12-02). Tests first; the code comes after.

Contracts (pinned through observable results of build_page, via report["keywords_skipped"],
the round gates and the status):
 1. A keyword-map entry whose target section (faq, or a section key / heading / cta of a section)
    is not in build_cfg["sections"] is not counted on that page and is listed in
    report["keywords_skipped"] with reason "section not on this page type". head targets
    (title/h1/meta/head) always count. The overview (all sections) behaves as today.
 2. On a layer page (build_cfg["page_meta"]["model"] set) an entry whose keyword names ANOTHER
    study model (config/fact_fields.yaml study_models, whole words, case-insensitive) is not
    counted and is listed with reason "names another study model". Its own model counts.
    The overview: all count.
Plants: tests/planted_errors/layer_keywords/*.py define MODEL, FAQ, EXPECT ("skipped"|"counted"),
REASON, ENTRIES. Each is added to the 6 good keywords of fx.keyword_loop_map().
"""
import copy
import runpy
from pathlib import Path

import pytest

from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, M

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "layer_keywords"
PLANTS = sorted(PLANT_DIR.glob("*.py"))


def _cfg(faq, model):
    cfg = copy.deepcopy(fx.faq_build_cfg() if faq else fx.kw_build_cfg())
    if faq:
        cfg["required_checks"] = list(cfg["required_checks"]) + [
            c for c in ("keyword_placement", "keyword_minimum") if c not in cfg["required_checks"]]
        cfg["keywords"] = {**(cfg.get("keywords") or {}), "min_fit": 75}
    if model:
        cfg["page_meta"] = {"page_type": "study_model", "shape": "layered",
                            "scope": "fernstudium", "model": model}
        # a study_model blueprint has no faq section (config/page_types.yaml)
        cfg["sections"] = [s for s in cfg["sections"] if s["key"] != "faq"]
    return cfg


def _run(tmp_path, entries, *, faq=False, model=None):
    km = fx.keyword_map_primary(copy.deepcopy(entries))
    runner = FakeRunner(writer_outputs=[fx.good_writer_output_faq() if faq
                                        else fx.good_writer_output()],
                        reviser_outputs=[fx.good_writer_output_faq() if faq
                                         else fx.good_writer_output()])
    return build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(),
                      build_cfg=_cfg(faq, model), models=M, source_urls=fx.make_sources(tmp_path),
                      sources_cfg=fx.SOURCES_CFG, keyword_map=km)


def _gate(result, name):
    """Status of a check in the last round (keyword_fit is a score check, not in `failed`)."""
    checks = result["report"]["rounds"][-1]["gates"]
    return next(g["status"] for g in checks if g["name"] == name)


def _skipped(result):
    return {k["keyword"]: k["reason"] for k in result["report"]["keywords_skipped"]}


@pytest.mark.parametrize("path", PLANTS, ids=lambda p: p.stem)
def test_plant_files_say_what_they_plant(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and "Must" in first


@pytest.mark.parametrize("path", PLANTS, ids=lambda p: p.stem)
def test_plant(path, tmp_path):
    p = runpy.run_path(str(path))
    result = _run(tmp_path, p["ENTRIES"], faq=p["FAQ"], model=p["MODEL"])
    words = [e["keyword"] for e in p["ENTRIES"]]
    skipped = _skipped(result)
    if p["EXPECT"] == "skipped":
        assert {w: skipped.get(w) for w in words} == {w: p["REASON"] for w in words}
        assert result["status"] == "auto_released", result["report"].get("reason")
        assert result["report"]["rounds"][0]["failed"] == []
    else:
        assert not [w for w in words if w in skipped], skipped
        assert _gate(result, "keyword_fit") == "fail"


# ---------- known-good cases: nothing wrong, nothing skipped ----------

def test_known_good_layer_page_releases_with_nothing_skipped(tmp_path):
    r = _run(tmp_path, [], model="Fernstudium")
    assert r["status"] == "auto_released", r["report"].get("reason")
    assert r["report"]["keywords_skipped"] == []


def test_known_good_overview_with_present_faq_keywords_counts_them(tmp_path):
    r = _run(tmp_path, fx.faq_keyword_entries(), faq=True)
    assert r["report"]["keywords_skipped"] == []
    assert _gate(r, "keyword_fit") == "pass"


def test_own_model_keyword_present_counts_and_is_not_skipped(tmp_path):
    r = _run(tmp_path, [fx.keyword_entry("Testprogramm Fernstudium", "head")], model="Fernstudium")
    assert "Testprogramm Fernstudium" not in _skipped(r)


def test_other_model_name_matches_whole_words_only(tmp_path):
    """"Dualität" and "dualen" inside other words must not be read as the model Duales Studium;
    "Fernstudiums" is not the model name "Fernstudium" of a sibling either way."""
    e = fx.keyword_entry("Testprogramm Dualität Kosten", "cost")
    assert "Testprogramm Dualität Kosten" not in _skipped(_run(tmp_path, [e], model="Fernstudium"))


def test_other_model_match_is_case_insensitive(tmp_path):
    e = fx.keyword_entry("TESTPROGRAMM DUALES STUDIUM", "head")
    assert _skipped(_run(tmp_path, [e], model="Fernstudium")).get(e["keyword"]) \
        == "names another study model"

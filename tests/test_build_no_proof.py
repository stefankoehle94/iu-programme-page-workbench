"""Proof stays off the page (Stefan 2026-12-02, via Control): no Quellen list, no footnote
markers, no hover quotes. The trail sentence → fact → quote → source lives in report.json
(`trace`) so the workbench can show it. The traceability gates stay as strict as before.
"""
import runpy
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from pipeline.build.gates import check_no_proof_on_page, run_gates
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run

PLANTS = sorted((Path(__file__).parent / "planted_errors" / "build_no_proof").glob("*.py"))
URLS = {sid: m["url"] for sid, m in fx.SOURCE_META.items()}


def html_of(page=None, facts=None):
    return render(page or fx.good_page_with_fact_box(), facts or fx.facts_with_ects(), URLS,
                  fx.source_info())


def test_rendered_page_shows_no_proof():
    html = html_of()
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find("sup") is None
    assert soup.find(attrs={"data-section": "sources"}) is None and "Quellen" not in html
    assert [t.name for t in soup.find_all(attrs={"title": True})] == []
    for f in fx.facts_with_ects().values():          # a sentence may match its quote; proof may not
        assert f"„{f['quote']}" not in html
    assert "www.iu.de" not in html


def test_known_good_page_passes_no_proof_on_page_and_every_gate():
    page = fx.good_page_with_fact_box()
    html = html_of(page)
    assert check_no_proof_on_page(html).passed
    results = run_gates(page, html, fx.facts_with_ects(), fx.ALLOWED, URLS, fx.SOURCES_CFG, **fx.gate_cfg(),
                        judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                        keyword_map=fx.keyword_map_primary())
    assert {g.name: g.issues for g in results if fx.counts(g)} == {}
    assert "no_proof_on_page" in {g.name for g in results}


@pytest.mark.parametrize("plant", PLANTS, ids=lambda p: p.stem)
def test_planted_proof_on_the_page_fails(plant):
    ns = runpy.run_path(str(plant))
    html = ns["tamper"](html_of())
    assert html != html_of(), "plant did not change the page"
    r = check_no_proof_on_page(html)
    assert not r.passed and r.issues and r.kind == "gate"


def test_planted_files_have_headers():
    assert len(PLANTS) >= 4
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").split("\n\n")[0]
        assert first.startswith("# PLANTS:") and "Must fail" in first


def test_report_has_the_full_trail_for_every_claim(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)
    trace = result["report"]["trace"]
    by_id = {t["id"]: t for t in trace}
    s = by_id["s3"]                                # the 359 € sentence
    assert s["text"] == "Regulär kostet das Fernstudium 359 € im Monat."
    f = s["facts"][0]
    assert f["fact_id"] == "f_price_fern" and f["quote"] == fx.facts_by_id()["f_price_fern"]["quote"]
    assert f["source_url"] == fx.SOURCE_META[fx.GOOD_SRC]["url"]
    assert "table:f_price_dual" in by_id or "box:f_price_dual" in by_id
    framing = by_id["s2"]
    assert framing["type"] == "framing" and framing["facts"] == []

"""Phase 4 render step: page.json -> HTML (pipeline/build/render.py). Offline, no models."""
import copy

import pytest
from bs4 import BeautifulSoup

from pipeline.build.render import render
from pipeline.checks.text import check_seo, load_rules, run_text_checks
from tests.planted_errors.build import fixtures as fx

SOURCE_URLS = {fx.GOOD_SRC: fx.SOURCE_META[fx.GOOD_SRC]["url"],
               fx.BLOCKED_SRC: fx.SOURCE_META[fx.BLOCKED_SRC]["url"]}


def build(page=None, facts=None):
    return render(page or fx.good_page(), facts or fx.facts_by_id(), SOURCE_URLS)


@pytest.fixture
def soup():
    return BeautifulSoup(build(), "html.parser")


def test_head_has_lang_title_meta_and_one_h1(soup):
    page = fx.good_page()
    assert soup.html["lang"] == "de"
    assert soup.title.get_text(strip=True) == page["title"]
    assert soup.find("meta", attrs={"name": "description"})["content"] == page["meta_description"]
    h1 = soup.find_all("h1")
    assert len(h1) == 1 and h1[0].get_text(strip=True) == "Testprogramm studieren"


def test_exactly_one_primary_cta_with_label(soup):
    ctas = soup.find_all(attrs={"data-cta": "primary"})
    assert len(ctas) == 1
    assert ctas[0].name == "a"
    assert ctas[0].get_text(strip=True) == "Studienbroschüre anfordern"
    assert ctas[0]["href"] == "#"


def test_every_sentence_has_its_own_element_with_id_and_text(soup):
    for sec in fx.good_page()["sections"]:
        for s in sec["sentences"]:
            els = soup.find_all(attrs={"data-sentence-id": s["id"]})
            assert len(els) == 1, s["id"]
            assert s["text"] in els[0].get_text(" ", strip=True)


def test_fact_sentence_lists_fact_ids_space_separated():
    page = fx.edit_sentence(fx.good_page(), "s4", fact_ids=["f_price_fern", "f_price_dual"])
    el = BeautifulSoup(build(page), "html.parser").find(attrs={"data-sentence-id": "s4"})
    assert el["data-fact-ids"] == "f_price_fern f_price_dual"


def test_framing_sentence_has_no_fact_ids(soup):
    el = soup.find(attrs={"data-sentence-id": "s3"})
    assert not el.get("data-fact-ids")
    assert not el.get("title")


def test_sentence_title_has_value_quote_and_source_url(soup):
    f = fx.facts_by_id()["f_price_fern"]
    title = soup.find(attrs={"data-sentence-id": "s4"})["title"]
    assert f["value"] in title and f["quote"] in title and SOURCE_URLS[f["source_id"]] in title


def test_sentence_title_covers_every_cited_fact():
    page = fx.edit_sentence(fx.good_page(), "s4", fact_ids=["f_price_fern", "f_price_dual"])
    title = BeautifulSoup(build(page), "html.parser").find(attrs={"data-sentence-id": "s4"})["title"]
    for fid in ("f_price_fern", "f_price_dual"):
        f = fx.facts_by_id()[fid]
        assert f["value"] in title and f["quote"] in title


def test_table_rows_carry_fact_id_model_and_value(soup):
    rows = {r["data-fact-ids"]: r for r in soup.find_all("tr") if r.get("data-fact-ids")}
    assert set(rows) == {"f_price_fern", "f_price_dual"}
    assert "Fernstudium" in rows["f_price_fern"].get_text() and "359 €" in rows["f_price_fern"].get_text()
    assert "Duales Studium" in rows["f_price_dual"].get_text() and "699 €" in rows["f_price_dual"].get_text()


def test_section_headings_are_rendered_as_h2(soup):
    h2 = [h.get_text(strip=True) for h in soup.find_all("h2")]
    assert "Was kostet das Studium?" in h2
    assert "Kann ich das studieren?" in h2


def test_empty_section_is_omitted():
    page = copy.deepcopy(fx.good_page())
    career = next(s for s in page["sections"] if s["key"] == "career")
    career["sentences"], career["table"] = [], []
    html = build(page)
    assert "Was kann ich danach machen?" not in html
    assert "sozialen Einrichtungen" not in html


def test_section_with_only_a_table_is_kept():
    page = copy.deepcopy(fx.good_page())
    cost = next(s for s in page["sections"] if s["key"] == "cost")
    cost["sentences"] = []
    html = build(page)
    assert "Was kostet das Studium?" in html and "359 €" in html


def test_no_gap_text_on_the_page():
    page = copy.deepcopy(fx.good_page())
    next(s for s in page["sections"] if s["key"] == "career")["sentences"] = []
    text = BeautifulSoup(build(page), "html.parser").get_text(" ").lower()
    for word in ("gap", "lücke", "fehlt", "keine angabe", "todo"):
        assert word not in text


def test_text_is_html_escaped():
    page = fx.edit_sentence(fx.good_page(), "s2", text="Du lernst <b>fett</b> & gern.")
    soup = BeautifulSoup(build(page), "html.parser")
    assert not soup.find("b")
    assert "<b>fett</b>" in soup.find(attrs={"data-sentence-id": "s2"}).get_text()


def test_quotes_in_a_fact_quote_do_not_break_the_title_attribute():
    facts = fx.facts_by_id()
    facts["f_abitur"]["quote"] = 'Er sagt "Abitur" <oder> Fachabitur'
    el = BeautifulSoup(build(facts=facts), "html.parser").find(attrs={"data-sentence-id": "s2"})
    assert 'Er sagt "Abitur" <oder> Fachabitur' in el["title"]


def test_render_is_deterministic_and_does_not_change_the_page():
    page = fx.good_page()
    before = copy.deepcopy(page)
    assert render(page, fx.facts_by_id(), SOURCE_URLS) == render(page, fx.facts_by_id(), SOURCE_URLS)
    assert page == before


def test_rendered_good_page_passes_the_existing_text_checks():
    html = build()
    rules = load_rules()
    results = {c.name: c for c in run_text_checks(html, rules)}
    for gate in ("du", "one_primary_cta", "no_pressure"):
        assert results[gate].passed, results[gate].issues
    assert check_seo(html, rules).score == 100.0


def test_cta_label_comes_from_the_page_not_a_constant():
    page = copy.deepcopy(fx.good_page())
    page["cta"]["label"] = "Beratung anfragen"
    el = BeautifulSoup(build(page), "html.parser").find(attrs={"data-cta": "primary"})
    assert el.get_text(strip=True) == "Beratung anfragen"

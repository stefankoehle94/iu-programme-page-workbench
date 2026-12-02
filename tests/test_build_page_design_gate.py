"""Gate `page_design` (Control 2026-12-02, page builder's call: required). Wraps
pipeline/images/reuse.py page_design_problems (Design system owns those rules and their tests)."""
from bs4 import BeautifulSoup

from pipeline.build.gates import check_page_design, run_gates, status
from tests.planted_errors.build import fixtures as fx


def html():
    return fx.render_with_sources()


def test_known_good_page_passes():
    r = check_page_design(html())
    assert (r.name, r.kind) == ("page_design", "gate") and status(r) == "pass", r.issues


def test_planted_primary_button_in_the_header_fails():
    # PLANTS: a second primary CTA in the header. Must fail page_design.
    soup = BeautifulSoup(html(), "html.parser")
    header = soup.find("header") or soup.body
    btn = soup.new_tag("a", href="#", attrs={"data-cta": "primary", "class": "cta"})
    btn.string = "Jetzt bewerben"
    header.append(btn)
    r = check_page_design(str(soup))
    assert status(r) == "fail" and any("primary" in i for i in r.issues)


def test_planted_logo_without_banner_fails():
    # PLANTS: the IU logo with the case-study banner removed. Must fail page_design.
    soup = BeautifulSoup(html(), "html.parser")
    for b in soup.find_all(attrs={"data-case-banner": True}):
        b.decompose()
    if not soup.find("img", alt="IU Internationale Hochschule"):
        logo = soup.new_tag("img", alt="IU Internationale Hochschule", src="x.png")
        soup.body.insert(0, logo)
    r = check_page_design(str(soup))
    assert status(r) == "fail" and any("banner" in i for i in r.issues)


def test_not_run_without_html():
    r = check_page_design("")
    assert status(r) == "not_run" and r.passed is False


def test_run_gates_returns_it_and_it_is_required():
    page = fx.good_page()
    names = {g.name for g in run_gates(page, html(), fx.facts_by_id(), fx.ALLOWED,
                                       {s: m["url"] for s, m in fx.SOURCE_META.items()},
                                       fx.SOURCES_CFG, judge=fx.judge_ok(page),
                                       glossary=fx.CLEAN_GLOSSARY,
                                       keyword_map=fx.keyword_map_primary())}
    assert "page_design" in names
    assert "page_design" in fx.real_build_cfg()["required_checks"]


def test_not_run_when_there_is_nothing_to_check():
    r = check_page_design("<html><body><p>Nur Text.</p></body></html>")
    assert status(r) == "not_run" and r.passed is False

"""H1 = the primary keyword as an exact phrase (the user, 2026-12-02: "why are you saying
soziale Arbeit (B.A.) studieren when the keyword is soziale arbeit studieren").
The degree goes into the subline ("Bachelor · B.A."), never between the keyword's words.
keyword_placement fails an H1 that holds the keyword's words but not the exact phrase."""
import copy

import pytest

from pipeline.build.gates import check_keyword_placement
from pipeline.build.loop import h1_heading
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run

PROG = {"slug": "soziale-arbeit", "name": "Soziale Arbeit", "degree": "B.A."}
CFG = {"h1": "{name} studieren", "h1_short": "{short} studieren: {name}",
       "h1_subline": "{level} · {degree}", "h1_nouns": ["Studium", "Fernstudium", "Bachelor"]}
DEG = {"id": "f_deg", "field": "degree", "value": "Bachelor of Arts (B.A.)"}


def kmap(primary, variant=None):
    entries = [fx.primary_entry(primary)] + ([fx.variant_entry(variant)] if variant else [])
    return fx.keyword_map(entries)


def test_the_h1_is_the_primary_keyword_and_the_degree_sits_in_the_subline():
    h = h1_heading(PROG, kmap("soziale arbeit studieren"), CFG, [DEG])
    assert h["h1"] == "Soziale Arbeit studieren"
    assert h["subline"] == "Bachelor · B.A." and h["fact_ids"] == ["f_deg"]
    assert "soziale arbeit studieren" in h["why"] and "subline" in h["why"]


def test_keyword_words_keep_the_programme_casing_and_nouns_are_capitalised():
    h = h1_heading(PROG, kmap("soziale arbeit fernstudium"), CFG, [DEG])
    assert h["h1"] == "Soziale Arbeit Fernstudium"


def test_no_keyword_map_falls_back_to_the_name_template_and_says_so():
    h = h1_heading(PROG, None, CFG, [DEG])
    assert h["h1"] == "Soziale Arbeit studieren" and "no primary keyword" in h["why"]


def test_a_primary_keyword_about_something_else_is_not_put_in_the_h1():
    """The H1 names this programme; a primary that doesn't hold the programme name falls back."""
    h = h1_heading(PROG, kmap("studium ohne abitur"), CFG, [DEG])
    assert h["h1"] == "Soziale Arbeit studieren" and "does not name the programme" in h["why"]


def test_no_degree_fact_means_no_subline():
    h = h1_heading(PROG, kmap("soziale arbeit studieren"), CFG, [])
    assert h["subline"] is None and h["fact_ids"] == []


def test_a_degree_without_a_known_level_shows_only_the_degree():
    h = h1_heading(PROG, kmap("soziale arbeit studieren"), CFG,
                   [{"id": "f_deg", "field": "degree", "value": "MBA"}])
    assert h["subline"] == "MBA"


def test_short_name_keeps_the_keyword_phrase_first():
    prog = {**PROG, "short_name": "SozArb"}
    h = h1_heading(prog, kmap("sozarb studieren"), CFG, [DEG])
    assert h["h1"].lower().startswith("sozarb studieren")


# ---------- the gate: exact phrase in the H1 ----------

def _html(h1, title="Soziale Arbeit studieren | IU"):
    return f"<html><head><title>{title}</title></head><body><h1>{h1}</h1></body></html>"


def test_exact_phrase_in_the_h1_passes():
    r = check_keyword_placement({}, _html("Soziale Arbeit studieren"),
                                kmap("soziale arbeit studieren"))
    assert r.passed, r.issues


@pytest.mark.parametrize("h1", ["Soziale Arbeit (B.A.) studieren", "Studieren: Soziale Arbeit",
                                "Soziale Arbeit – jetzt studieren"])
def test_plant_keyword_words_split_up_in_the_h1_fail(h1):
    r = check_keyword_placement({}, _html(h1), kmap("soziale arbeit studieren"))
    assert not r.passed and any("exact phrase" in i for i in r.issues)


# ---------- end to end: the built page ----------

def test_the_built_page_has_the_exact_keyword_h1_and_a_cited_subline(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)
    page, html = result["page"], result["html"]
    assert page["h1"] == "Testprogramm studieren"            # KW_PRIMARY, exact
    assert page["h1_subline"] == "Bachelor · B.A." and page["h1_fact_ids"] == ["f_deg"]
    assert 'data-fact-ids="f_deg"' in html and "Bachelor · B.A." in html
    assert result["report"]["h1"]["keyword"] == fx.KW_PRIMARY


def test_the_rationale_explains_the_h1(tmp_path):
    from pipeline.build.rationale import build_rationale
    result = run(FakeRunner(), tmp_path=tmp_path)
    r = build_rationale("testprogramm", result["report"], result["page"], fx.fact_doc(),
                        fx.keyword_map_primary(), [], fx.build_cfg(), fx.settings())
    row = next(s for s in r["sections"] if s["section"] == "h1")
    assert fx.KW_PRIMARY.lower() in row["why"].lower() and "subline" in row["why"]

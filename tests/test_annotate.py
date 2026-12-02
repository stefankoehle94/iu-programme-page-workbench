"""app.annotate: checks shown on the page preview."""
import re

import pytest
from bs4 import BeautifulSoup

from app.annotate import annotate
from pipeline.checks.text import CheckResult, load_rules

URL = "https://example.test/x/"


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def page(body):
    return ('<html lang="de"><head><title>Dein Studium</title></head>'
            f"<body><h1>Titel</h1>{body}</body></html>")


def run(html, results, rules):
    return BeautifulSoup(annotate(html, URL, results, rules), "html.parser")


def test_fail_hit_marked(rules):
    res = [CheckResult("du", "gate", False, None, ["'Sie' falsch"], hits=["Sie"])]
    m = run(page("<p>Wir beraten Sie gern.</p>"), res, rules).find("mark", class_="wb-fail")
    assert m.get_text() == "Sie" and m["data-check"] == "du"
    assert "du" in m["title"] and "Sie" in m["title"]


def test_warn_hit_marked(rules):
    res = [CheckResult("no_pressure", "gate", True, None, [], ["check in context: 'nur noch'"], ["nur noch"])]
    m = run(page("<p>Es gibt nur noch ein Schritt.</p>"), res, rules).find("mark", class_="wb-warn")
    assert m is not None and "nur noch" in m["title"]


def test_no_hits_no_marks(rules):
    res = [CheckResult("du", "gate", True)]
    assert run(page("<p>Hallo Sie</p>"), res, rules).find("mark") is None


def test_checkbar_lists_all_results(rules):
    res = [CheckResult("du", "gate", True), CheckResult("seo", "score", False, 60.0),
           CheckResult("glossary", "gate", False, None, ["x"])]
    bar = run(page("<p>Hi</p>"), res, rules).find("div", id="wb-checkbar")
    text = bar.get_text(" ")
    # plain names since 2026-12-02 (config/check_explanations.yaml)
    assert all(n in text for n in ("Du, never Sie (rule in Tone & voice)", "SEO basics",
                                   "Glossary terms"))
    assert "FAIL" in text and "pass" in text and "60" in text
    assert bar.find_parent("body") is not None


def test_plant_page_script_removed_ours_once(rules):
    """PLANT: page script must go; only our own wb-script stays, exactly once."""
    soup = run(page("<p>Hi</p><script>alert(1)</script>"), [], rules)
    assert "alert(1)" not in str(soup)
    assert len(soup.find_all("script")) == 1
    assert len(soup.find_all("script", id="wb-script")) == 1


def test_plant_on_attrs_and_javascript_urls_removed(rules):
    """PLANT: onclick and javascript: href."""
    out = annotate(page('<a href="javascript:x()" onclick="x()">Link</a>'), URL, [], rules)
    assert "onclick" not in out and "javascript:" not in out


def test_plant_hit_in_href_alt_not_marked(rules):
    """PLANT: hit word inside href, alt, title and comment must not be marked."""
    body = ('<p>Text <a href="/Sie/page" title="Sie">Link</a> <img alt="Sie" src="a.png">'
            "<!-- Sie --></p>")
    res = [CheckResult("du", "gate", False, None, ["x"], hits=["Sie"])]
    soup = run(page(body), res, rules)
    assert soup.find("mark") is None
    assert soup.find("a")["href"] == "/Sie/page" and soup.find("img")["alt"] == "Sie"


def test_hard_paragraph_gets_wb_hard(rules):
    hard = ("Die Weiterbildungsmöglichkeitsberatungsgrundlagen der Hochschulverwaltungsorganisation "
            "erfordern umfangreiche Qualitätssicherungsdokumentationsverfahren und "
            "Studienfinanzierungsberatungsangebote sowie Prüfungsordnungsänderungsgenehmigungsprozesse "
            "innerhalb zwischenmenschlicher Kommunikationsentwicklungsmaßnahmen.")
    easy = "Du lernst online. Das ist gut. Du hast Zeit."
    soup = run(page(f"<p>{hard}</p><p>{easy}</p>"), [], rules)
    ps = soup.find("body").find_all("p")
    assert "wb-hard" in ps[0]["class"] and "readability" in ps[0]["title"]
    assert "wb-hard" not in (ps[1].get("class") or [])


def test_base_href_present(rules):
    assert run(page("<p>Hi</p>"), [], rules).find("base")["href"] == URL


def test_title_not_double_escaped(rules):
    """Hover text shows '&' once, not '&amp;'."""
    res = [CheckResult("du", "gate", False, None, ["'Sie' & mehr"], hits=["Sie"])]
    soup = run(page("<p>Wir beraten Sie gern.</p>"), res, rules)
    bar = soup.find("div", id="wb-checkbar").find("span")
    assert "&amp;" not in bar["title"] and "&" in bar["title"]


def test_hostile_hit_and_issue_text_stay_text(rules):
    """PLANT: hit/issue text with HTML must not become tags."""
    res = [CheckResult("du", "gate", False, None, ['<img src=x onerror=alert(1)>'],
                       hits=["Sie"])]
    out = annotate(page("<p>Wir beraten Sie gern.</p>"), URL, res, rules)
    assert "<img src=x" not in out


# ---- not run + explanations in the check bar (Stefan, 2026-12-02) ----

def test_not_run_check_is_grey_and_explained():
    from app.annotate import annotate
    from pipeline.checks.text import check_keywords, load_rules
    html = "<html><head><title>T</title></head><body><p>Text hier.</p></body></html>"
    out = annotate(html, "", [check_keywords(html, [])], load_rules())
    bar = out.split('id="wb-checkbar"')[1].split("</div>")[0]
    assert "class=\"nr\"" in bar and "not run" in bar
    assert "Keywords used" in bar                        # plain label, not the raw name
    assert "no keyword map" in bar                       # what is missing, on hover


def test_every_bar_entry_has_a_plain_explanation_on_hover():
    from app.annotate import annotate
    from pipeline.checks.text import load_rules, run_text_checks
    html = ("<html lang='de'><head><title>T</title></head><body><h1>H</h1>"
            "<p>Du kannst hier studieren.</p></body></html>")
    out = annotate(html, "", run_text_checks(html, load_rules()), load_rules())
    assert "Readability (Flesch-Amstad)" in out and "Flesch-Amstad reading ease" in out

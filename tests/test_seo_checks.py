"""SEO checks the agents fix themselves (Control 2026-12-04, the user: "Yes"; structured data
corrected by Control's research: no Course markup, EducationalOccupationalProgram +
BreadcrumbList, FAQPage only word for word, nothing promises a rich result).

1. internal_links: every study model page and the IU pages facts name are linked, with anchor
   text that says where it goes, and every link target is a saved source or a model link.
2. heading_order + title_meta_length: one H1, no level jump; title and meta description within
   the limits in config/text_rules.yaml.
3. structured_data: JSON-LD built in code; every value equals a fact on the page.
4. image_alt: every <img> has alt; IU's alt when there is one; a decorative image alt="".
Each with a planted error and a known-good case."""
import copy
import json
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.build import seo
from pipeline.build.gates import status
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx
from tests.test_basics_blocks import IU, f, two_model_facts
from tests.test_basics_prompts import basics_page

ROOT = Path(__file__).resolve().parent.parent
CFG = fx.real_build_cfg()
RULES = yaml.safe_load((ROOT / "config/text_rules.yaml").read_text(encoding="utf-8"))
SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": []}}, "blocked": {"domains": []}}
OHNE_URL = "https://www.iu.de/studieren-ohne-abitur/"


def facts():
    fs = two_model_facts()
    for x in fs:
        if x["id"] == "ohne":
            x["url"] = OHNE_URL                     # an IU-wide page the fact comes from
    return fs + [f("abi", "admission_abitur", "Abitur oder Fachabitur")]


def page_and_html(fs=None):
    fs = fs or facts()
    page = basics_page(fs)
    adm = next(s for s in page["sections"] if s["key"] == "admission")
    adm["sentences"].append({"id": "s2", "text": "Du startest mit Abitur oder Fachabitur.",
                             "type": "fact", "fact_ids": ["abi"]})
    from pipeline.build.seo import set_seo
    set_seo(page, fs, {**fx.PROGRAMME, "hub_url": IU}, CFG)       # the links follow the shown sections
    return page, render(page)


def by_id(fs):
    return {x["id"]: x for x in fs}


KNOWN = {"src_ohne": OHNE_URL, "src_d": IU + "duales-studium/", "src_f": IU + "fernstudium/",
         "src_home": "https://www.iu.de/"}


# ---------- 1. internal links ----------

def test_internal_links_from_facts_only():
    links = seo.build_internal_links(facts(), {"Duales Studium": IU + "duales-studium/"},
                                     {"hub_url": IU}, CFG)
    assert [(l["field"], l["url"]) for l in links] == [("admission_ohne_abitur", OHNE_URL)]
    assert links[0]["anchor"] == CFG["internal_links"]["anchors"]["admission_ohne_abitur"]
    assert seo.build_internal_links(two_model_facts(), {}, {"hub_url": IU}, CFG) == []   # no url, no link


def test_internal_links_pass_on_the_good_page():
    page, html = page_and_html()
    r = seo.check_internal_links(html, page, KNOWN, RULES)
    assert status(r) == "pass", r.issues
    assert OHNE_URL in html


def test_plant_a_vague_anchor_fails():
    page, html = page_and_html()
    bad = html.replace(f'>{CFG["internal_links"]["anchors"]["admission_ohne_abitur"]}<', ">hier<")
    r = seo.check_internal_links(bad, page, KNOWN, RULES)
    assert status(r) == "fail" and "hier" in " ".join(r.issues)


def test_plant_a_missing_model_link_fails():
    page, html = page_and_html()
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=IU + "duales-studium/"):
        a.decompose()
    r = seo.check_internal_links(str(soup), page, KNOWN, RULES)
    assert status(r) == "fail" and "duales-studium" in " ".join(r.issues)


def test_plant_a_link_to_an_unknown_page_fails():
    page, html = page_and_html()
    bad = html.replace("</main>", '<a href="https://www.iu.de/erfunden/">Erfundene Seite der IU</a></main>')
    r = seo.check_internal_links(bad, page, KNOWN, RULES)
    assert status(r) == "fail" and "erfunden" in " ".join(r.issues)


# ---------- 2. heading order, title and meta length ----------

def test_heading_order_passes_on_the_rendered_page():
    _, html = page_and_html()
    assert status(seo.check_heading_order(html)) == "pass", seo.check_heading_order(html).issues


def test_plant_a_jump_and_a_second_h1_fail():
    _, html = page_and_html()
    r = seo.check_heading_order(html.replace("<h3", "<h4", 1).replace("</h3>", "</h4>", 1))
    assert status(r) == "fail" and "h4" in " ".join(r.issues)
    r = seo.check_heading_order(html.replace("</main>", "<h1>Noch eine</h1></main>"))
    assert status(r) == "fail" and "h1" in " ".join(r.issues)


def test_title_and_meta_limits_come_from_config():
    page = {"title": "x" * RULES["seo"]["title_max_chars"],
            "meta_description": "y" * RULES["seo"]["meta_description_max_chars"]}
    assert status(seo.check_title_meta_length(page, RULES)) == "pass"
    assert RULES["seo"]["title_max_chars"] == 60 and RULES["seo"]["meta_description_max_chars"] == 155
    r = seo.check_title_meta_length({**page, "title": "x" * 61}, RULES)
    assert status(r) == "fail" and "61" in " ".join(r.issues)
    r = seo.check_title_meta_length({**page, "meta_description": "y" * 156}, RULES)
    assert status(r) == "fail" and "156" in " ".join(r.issues)


def test_the_writer_prompt_states_the_config_limits():
    text = (ROOT / "prompts/writer.md").read_text(encoding="utf-8")
    assert f"at most {RULES['seo']['title_max_chars']} characters" in text
    assert f"at most {RULES['seo']['meta_description_max_chars']} characters" in text


# ---------- 3. structured data ----------

def _ld(html):
    return [json.loads(s.string) for s in BeautifulSoup(html, "html.parser").find_all(
        "script", attrs={"type": "application/ld+json"})]


def test_structured_data_is_valid_json_ld_with_facts_only():
    page, html = page_and_html()
    blocks = {b["@type"]: b for b in _ld(html)}
    assert "Course" not in blocks and set(blocks) >= {"EducationalOccupationalProgram", "BreadcrumbList"}
    p = blocks["EducationalOccupationalProgram"]
    assert p["@context"] == "https://schema.org"
    assert p["educationalCredentialAwarded"] == "Bachelor of Arts (B.A.)"
    assert p["timeToComplete"] == "P36M"                                   # the shortest duration fact
    assert p["provider"] == {"@type": "CollegeOrUniversity", "name": CFG["institution"]["name"]}
    assert sorted(o["price"] for o in p["offers"]) == ["259", "399"]       # regular prices only
    assert p["programPrerequisites"] == ["Abitur oder Fachabitur"]
    r = seo.check_structured_data(html, by_id(facts()), CFG, SOURCES)
    assert status(r) == "pass", r.issues


def test_faq_page_matches_the_visible_faq_word_for_word():
    page, _ = page_and_html()
    faq = next(s for s in page["sections"] if s["key"] == "faq")
    faq["sentences"] = [{"id": "s90", "text": "Ja, mit Abitur oder Fachabitur.", "type": "fact", "fact_ids": ["abi"]}]
    faq["faq"] = [{"question": "Brauche ich Abitur?", "sentence_ids": ["s90"]}]
    html = render(page)
    fp = next(b for b in _ld(html) if b["@type"] == "FAQPage")
    assert fp["mainEntity"][0]["name"] == "Brauche ich Abitur?"
    assert fp["mainEntity"][0]["acceptedAnswer"]["text"] == "Ja, mit Abitur oder Fachabitur."
    assert status(seo.check_structured_data(html, by_id(facts()), CFG, SOURCES)) == "pass"
    bad = html.replace('"Ja, mit Abitur oder Fachabitur."', '"Ja, ganz ohne Voraussetzungen."')
    r = seo.check_structured_data(bad, by_id(facts()), CFG, SOURCES)
    assert status(r) == "fail" and "FAQ" in " ".join(r.issues)


def _with_ld(html, mutate):
    soup = BeautifulSoup(html, "html.parser")
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        data = json.loads(s.string)
        mutate(data)
        s.string = json.dumps(data, ensure_ascii=False)
    return str(soup)


def test_plant_a_value_without_a_fact_fails():
    _, html = page_and_html()
    def add(d):
        if d["@type"] == "EducationalOccupationalProgram":
            d["offers"][0]["price"] = "199"
    r = seo.check_structured_data(_with_ld(html, add), by_id(facts()), CFG, SOURCES)
    assert status(r) == "fail" and "199" in " ".join(r.issues)
    def extra(d):
        if d["@type"] == "EducationalOccupationalProgram":
            d["description"] = "Das beste Studium Deutschlands"
    r = seo.check_structured_data(_with_ld(html, extra), by_id(facts()), CFG, SOURCES)
    assert status(r) == "fail" and "description" in " ".join(r.issues)


def test_plant_course_markup_and_broken_json_fail():
    _, html = page_and_html()
    def course(d):
        if d["@type"] == "EducationalOccupationalProgram":
            d["@type"] = "Course"
    r = seo.check_structured_data(_with_ld(html, course), by_id(facts()), CFG, SOURCES)
    assert status(r) == "fail" and "Course" in " ".join(r.issues)
    broken = html.replace('"@context"', '"@context" "', 1)
    assert status(seo.check_structured_data(broken, by_id(facts()), CFG, SOURCES)) == "fail"


def test_plant_a_degree_that_is_not_on_the_page_fails():
    _, html = page_and_html()
    def deg(d):
        if d["@type"] == "EducationalOccupationalProgram":
            d["educationalCredentialAwarded"] = "Master of Science (M.Sc.)"
    assert status(seo.check_structured_data(_with_ld(html, deg), by_id(facts()), CFG, SOURCES)) == "fail"


def test_no_price_fact_no_offers():
    fs = [x for x in facts() if x["field"] != "price"]
    page, html = page_and_html(fs)
    p = next(b for b in _ld(html) if b["@type"] == "EducationalOccupationalProgram")
    assert "offers" not in p
    assert status(seo.check_structured_data(html, by_id(fs), CFG, SOURCES)) == "pass"


def test_nothing_promises_a_rich_result():
    text = " ".join(json.dumps(b, ensure_ascii=False) for b in _ld(page_and_html()[1])).lower()
    assert "rich" not in text and "google" not in text


# ---------- 4. image alt ----------

def test_image_alt_passes_with_iu_alt_and_decorative_empty_alt():
    html = ('<html><body><img src="a.jpg" alt="Frau am Laptop">'
            '<img src="b.jpg" alt="" data-decorative></body></html>')
    assert status(seo.check_image_alt(html)) == "pass"


def test_plant_missing_or_empty_alt_fails():
    r = seo.check_image_alt('<html><body><img src="a.jpg"></body></html>')
    assert status(r) == "fail" and "a.jpg" in " ".join(r.issues)
    r = seo.check_image_alt('<html><body><img src="a.jpg" alt=""></body></html>')
    assert status(r) == "fail"                                  # empty alt, not marked decorative
    r = seo.check_image_alt('<html><body><img src="a.jpg" alt="Bild" data-decorative></body></html>')
    assert status(r) == "fail"                                  # decorative must be alt=""
    assert status(seo.check_image_alt("<html><body><p>x</p></body></html>")) == "not_run"


def test_no_links_to_check_is_not_run_never_a_pass():
    r = seo.check_internal_links('<html><body><a href="#cost">Kosten</a></body></html>', {}, {}, RULES)
    assert status(r) == "not_run"


def test_plant_a_picture_without_iu_alt_is_not_hidden_as_decorative():
    """Decorative only by an explicit flag: a content picture that lost its alt fails (review)."""
    from jinja2 import Environment, FileSystemLoader
    env = Environment(loader=FileSystemLoader(str(ROOT / "templates")))
    img = env.get_template("basics.j2").module.img
    assert status(seo.check_image_alt(f"<html><body>{img({'src': 'a.jpg', 'alt': ''})}</body></html>")) == "fail"
    assert status(seo.check_image_alt(f"<html><body>{img({'src': 'a.jpg', 'alt': '', 'decorative': True})}</body></html>")) == "pass"
    assert status(seo.check_image_alt(f"<html><body>{img({'src': 'a.jpg', 'alt': 'Frau am Laptop'})}</body></html>")) == "pass"


def test_plant_script_breaking_text_stays_inside_the_json_ld():
    page, _ = page_and_html()
    faq = next(s for s in page["sections"] if s["key"] == "faq")
    evil = "Ja <!--<script> </script><b>x</b> & mehr."
    faq["sentences"] = [{"id": "s90", "text": evil, "type": "fact", "fact_ids": ["abi"]}]
    faq["faq"] = [{"question": "Brauche ich Abitur?", "sentence_ids": ["s90"]}]
    html = render(page)
    head = html.split("</head>")[0]
    for body in [s.string for s in BeautifulSoup(head, "html.parser").find_all("script", attrs={"type": "application/ld+json"})]:
        assert "<" not in body and ">" not in body and "&" not in body
    fp = next(b for b in _ld(html) if b["@type"] == "FAQPage")
    assert fp["mainEntity"][0]["acceptedAnswer"]["text"] == evil      # same text once decoded


def test_plant_malformed_json_ld_is_an_issue_not_a_crash():
    _, html = page_and_html()
    for body in ('[{"@type": "FAQPage"}]', '{"@type": ["Course", "Thing"]}'):
        bad = html.replace("</head>", f'<script type="application/ld+json">{body}</script></head>')
        assert status(seo.check_structured_data(bad, by_id(facts()), CFG, SOURCES)) == "fail"


def test_plant_an_offer_name_or_breadcrumb_key_without_a_fact_fails():
    _, html = page_and_html()
    def offer(d):
        if d["@type"] == "EducationalOccupationalProgram":
            d["offers"][0]["name"] = "Premium-Studium"
    assert status(seo.check_structured_data(_with_ld(html, offer), by_id(facts()), CFG, SOURCES)) == "fail"
    def crumb(d):
        if d["@type"] == "BreadcrumbList":
            d["itemListElement"][0]["image"] = "https://www.iu.de/x.jpg"
    assert status(seo.check_structured_data(_with_ld(html, crumb), by_id(facts()), CFG, SOURCES)) == "fail"


def test_plant_an_internal_link_that_is_no_saved_source_fails():
    page, html = page_and_html()
    known = {k: v for k, v in KNOWN.items() if v != OHNE_URL}
    r = seo.check_internal_links(html, page, known, RULES)
    assert status(r) == "fail" and "studieren-ohne-abitur" in " ".join(r.issues)


# ---------- wiring ----------

def test_the_four_rows_are_in_the_seo_group_with_fixes():
    rows = CFG["checks"]
    groups = {g["key"]: g for g in CFG["check_groups"]}
    for row in ("internal_links", "heading_order", "title_meta_length", "structured_data", "image_alt"):
        assert rows[row]["group"] == "seo_keywords" and row in groups["seo_keywords"]["checks"]
    fixes = CFG["check_fixes"]
    assert fixes["title_meta_length"]["owner"] == "writer"
    for code in ("internal_links", "heading_order", "structured_data", "image_alt"):
        assert fixes[code]["owner"] == "pipeline"


def test_basics_gates_run_the_seo_checks(tmp_path):
    from pipeline.build.gates import _basics_gates
    page, html = page_and_html()
    names = {g.name for g in _basics_gates(page, by_id(facts()), CFG, html, rules=RULES,
                                           source_urls=KNOWN, sources_cfg=SOURCES)}
    assert {"internal_links", "heading_order", "title_meta_length", "structured_data", "image_alt"} <= names

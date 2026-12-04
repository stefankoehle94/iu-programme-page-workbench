"""Phase 4b step 2: IU design language + "Kurz und knapp" fact box (spec: last section of
docs/superpowers/specs/2026-12-02-page-build-design.md). Offline, no models.

Planted errors live in tests/planted_errors/build_factbox/*.py. Each file defines GATE, PAGE,
FACTS (facts_by_id for the run) and tamper(html). The plant must fail GATE; the known-good
page must pass every gate.

Assumptions (the spec leaves them open):
- `field_labels()` in pipeline.build.inputs returns field key -> label for ALL fields.
- fact_box() sorts by position in build_cfg["fact_box"]["fields"], then model name (None first).
- The box is a <dl> or a <table>; each value element is a dd/td with data-fact-ids and a
  <sup class="ref"> inside it.
- data-theme alternation covers every top-level <section> in page order, Quellen included.
- check_numbers compares the numbers in a fact-box value with the numbers in the quote of its fact.
"""
import copy
import runpy
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from pipeline.build.gates import check_facts_allowed, check_numbers, run_gates
from pipeline.build.loop import assemble
from pipeline.build.render import cited_in_order, render
from pipeline.checks.text import load_rules
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, M  # noqa: F401

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_factbox"
PLANT_FILES = sorted(PLANT_DIR.glob("*.py"))
URLS = {sid: m["url"] for sid, m in fx.SOURCE_META.items()}
ROOT = Path(__file__).resolve().parents[1]


def fact_box(*a):
    from pipeline.build.loop import fact_box as fb   # lazy: a missing name fails the test, not collection
    return fb(*a)


def usable(facts=None):
    return [f for f in (facts or fx.facts_with_ects()).values() if f["status"] in fx.ALLOWED]


def html_of(page=None, facts=None):
    return render(page or fx.good_page_with_fact_box(), facts or fx.facts_with_ects(), URLS,
                  fx.source_info(), build_cfg=fx.legacy_build_cfg())   # the fact box is legacy (2026-12-04)


def soup_of(html):
    return BeautifulSoup(html, "html.parser")


def box_section(soup):
    return soup.find("section", attrs={"data-section": "fact_box"})


def gates(page, html, facts):
    judge = fx.judge_ok(page)
    return {g.name: g for g in run_gates(page, html, facts, fx.ALLOWED, URLS, fx.SOURCES_CFG, **fx.gate_cfg(),
                                         judge=judge, rules=load_rules(), glossary=fx.CLEAN_GLOSSARY,
                                         keyword_map=fx.keyword_map_primary())}


# ---------- fact_box() ----------

def test_field_labels_covers_all_fields_with_their_labels():
    from pipeline.build.inputs import field_labels
    from pipeline.facts import load_fields
    labels = field_labels()
    assert labels == {f["key"]: f["label"] for f in load_fields()}
    assert labels["degree"] == "Abschluss"      # a programme-scoped field too, not only model ones


def test_fact_box_order_is_config_fields_then_model_name():
    got = fact_box(usable(), fx.build_cfg(), fx.FIELD_LABELS)
    assert got == fx.good_fact_box()
    assert [e["field"] for e in got] == ["degree", "duration", "price", "price", "ects"]
    assert [e["model"] for e in got if e["field"] == "price"] == ["Duales Studium", "Fernstudium"]


def test_fact_box_follows_the_config_field_order_not_the_alphabet():
    cfg = fx.build_cfg()
    cfg["fact_box"] = {**cfg["fact_box"], "fields": ["price", "degree"]}
    got = fact_box(usable(), cfg, fx.FIELD_LABELS)
    assert [e["field"] for e in got] == ["price", "price", "degree"]


def test_fact_box_entry_shape_and_label_and_value():
    e = fact_box(usable(), fx.build_cfg(), fx.FIELD_LABELS)[0]
    assert set(e) == {"field", "label", "model", "value", "fact_id"}
    assert (e["label"], e["value"], e["fact_id"], e["model"]) == ("Abschluss", "B.A.", "f_deg", None)


def test_fact_box_only_usable_facts():
    ids = {e["fact_id"] for e in fact_box(usable(), fx.build_cfg(), fx.FIELD_LABELS)}
    assert "f_rejected" not in ids                      # ects, status rejected
    doc = fx.fact_doc()
    got = fact_box([f for f in doc["facts"] if f["status"] in fx.ALLOWED], fx.build_cfg(), fx.FIELD_LABELS)
    assert "ects" not in {e["field"] for e in got}


def test_fact_box_leaves_out_a_field_without_usable_fact():
    got = fact_box(usable(), fx.build_cfg(), fx.FIELD_LABELS)
    assert "study_models" not in {e["field"] for e in got}


def test_fact_box_ignores_fields_not_in_config():
    got = fact_box(usable(), fx.build_cfg(), fx.FIELD_LABELS)
    assert not {e["field"] for e in got} - {"degree", "study_models", "duration", "price", "ects"}


def test_fact_box_one_entry_per_field_and_model_first_fact_by_id():
    facts = fx.facts_with_ects()
    facts["f_a_price"] = {**facts["f_price_fern"], "id": "f_a_price", "value": "349 €"}
    facts["f_z_price"] = {**facts["f_price_fern"], "id": "f_z_price", "value": "379 €"}
    got = [e for e in fact_box(usable(facts), fx.build_cfg(), fx.FIELD_LABELS)
           if e["field"] == "price" and e["model"] == "Fernstudium"]
    assert [e["fact_id"] for e in got] == ["f_a_price"]


def test_fact_box_empty_when_no_usable_fact():
    assert fact_box([], fx.build_cfg(), fx.FIELD_LABELS) == []


def test_fact_box_does_not_change_its_input():
    u = usable()
    before = copy.deepcopy(u)
    fact_box(u, fx.build_cfg(), fx.FIELD_LABELS)
    assert u == before


# ---------- assemble() / build_page() ----------

def test_assemble_puts_the_fact_box_in_the_page():
    page = assemble(fx.good_writer_output(), fx.PROGRAMME, usable(), fx.build_cfg())
    assert page["fact_box"] == fx.good_fact_box()


def test_build_page_output_has_the_fact_box_from_usable_facts_only(tmp_path):
    from tests.test_build_loop import run
    res = run(FakeRunner(), tmp_path=tmp_path)
    box = res["page"]["fact_box"]
    assert [e["fact_id"] for e in box] == ["f_deg", "f_dur", "f_price_dual", "f_price_fern"]
    assert all(e["label"] for e in box)
    assert 'data-section="fact_box"' in res["html"]


# ---------- render ----------

def test_fact_box_section_comes_right_after_the_hero_with_the_config_heading():
    sec = box_section(soup_of(html_of()))
    assert sec is not None
    assert sec.find_previous_sibling("section")["data-section"] == "hero"
    assert sec.find("h2").get_text(strip=True) == fx.build_cfg()["fact_box"]["heading"] == "Kurz und knapp"


def test_fact_box_rows_each_value_has_fact_ids_and_no_footnote():
    # Stefan 2026-12-02: proof stays off the page (report.json / workbench only)
    sec = box_section(soup_of(html_of()))
    cells = sec.select("dd[data-fact-ids], td[data-fact-ids]")
    assert [c["data-fact-ids"] for c in cells] == [e["fact_id"] for e in fx.good_fact_box()]
    for c, e in zip(cells, fx.good_fact_box()):
        assert e["value"] in c.get_text()
        assert c.find("sup") is None and not c.get("title")


def test_fact_box_shows_label_and_model_scope():
    text = box_section(soup_of(html_of())).get_text(" ")
    for e in fx.good_fact_box():
        assert e["label"] in text
        if e["model"]:
            assert e["model"] in text


def test_no_fact_box_section_when_the_list_is_empty_or_missing():
    for page in (fx.good_page(), {**fx.good_page(), "fact_box": []}):
        assert box_section(soup_of(html_of(page))) is None


def test_cited_in_order_h1_then_fact_box_then_sentences_then_table():
    page = fx.good_page_with_fact_box()
    assert cited_in_order(page) == ["f_deg", "f_dur", "f_price_dual", "f_price_fern", "f_ects_fern",
                                    "f_abitur", "f_recog", "f_career"]
    page["h1_fact_ids"] = ["f_career"]
    assert cited_in_order(page)[:3] == ["f_career", "f_deg", "f_dur"]


def test_fact_box_without_key_still_renders_old_pages():
    page = fx.good_page()
    assert cited_in_order(page)[0] == "f_deg" and "f_ects_fern" not in cited_in_order(page)


def test_render_does_not_change_the_page_with_a_fact_box():
    page = fx.good_page_with_fact_box()
    before = copy.deepcopy(page)
    html_of(page)
    assert page == before


# ---------- design (light checks) ----------

def test_css_has_the_iu_colours():
    css = (ROOT / "templates" / "page.css").read_text(encoding="utf-8").lower()
    for colour in ("#00f9ff", "#1d1d1f", "#f3f3f5"):
        assert colour in css


def test_primary_cta_has_class_cta_one_label_at_most_three_times():
    soup = soup_of(html_of())
    ctas = soup.find_all(attrs={"data-cta": "primary"})
    assert 1 <= len(ctas) <= 3 and all("cta" in c.get("class", []) for c in ctas)
    assert len({c.get_text(strip=True) for c in ctas}) == 1


@pytest.mark.parametrize("with_box", [True, False])
def test_sections_alternate_white_and_gray_hero_gray(with_box):
    page = fx.good_page_with_fact_box() if with_box else fx.good_page()
    themes = [s.get("data-theme") for s in soup_of(html_of(page)).find("main").find_all("section", recursive=False)]
    assert themes[0] == "gray"
    assert set(themes) == {"white", "gray"}
    assert all(a != b for a, b in zip(themes, themes[1:]))


def test_no_scripts_and_only_embedded_images():
    # Changed 2026-12-02 (IU · Design system): Stefan now allows IU's pictures and logo
    # ("you are also allowed to reuse the pictures"). They are embedded, never loaded from a host.
    soup = soup_of(html_of())
    assert not soup.find("script")
    assert all(img["src"].startswith("data:image/") for img in soup.find_all("img"))


def test_rendered_page_with_fact_box_has_the_page_css_inline():
    assert "#00f9ff" in html_of().lower()


# ---------- gates ----------

def test_known_good_page_with_fact_box_passes_every_gate():
    facts = fx.facts_with_ects()
    page = fx.good_page_with_fact_box()
    results = gates(page, html_of(page, facts), facts)
    bad = {n: g.issues for n, g in results.items() if fx.counts(g)}
    assert not bad, bad


def test_facts_allowed_names_the_disallowed_fact_box_fact():
    facts = fx.facts_with_ects()
    page = fx.good_page_with_fact_box()
    page["fact_box"].append(fx._box("f_nc", "price", None, "ohne NC"))
    r = check_facts_allowed(page, facts, fx.ALLOWED, URLS, fx.SOURCES_CFG)
    assert not r.passed and any("f_nc" in i for i in r.issues)


def test_check_numbers_accepts_fact_box_values_that_match_their_quote():
    assert check_numbers(fx.good_page_with_fact_box(), fx.facts_with_ects()).passed


def test_check_numbers_flags_a_fact_box_value_that_differs_from_its_quote():
    page = fx.good_page_with_fact_box()
    next(e for e in page["fact_box"] if e["fact_id"] == "f_price_fern")["value"] = "299 €"
    r = check_numbers(page, fx.facts_with_ects())
    assert not r.passed and any("299" in i for i in r.issues)


# ---------- planted errors ----------

@pytest.mark.parametrize("plant", PLANT_FILES, ids=lambda p: p.stem)
def test_planted_error_fails_its_gate(plant):
    ns = runpy.run_path(str(plant))
    page, facts = ns["PAGE"], ns["FACTS"]
    html = ns["tamper"](html_of(page, facts))
    results = gates(page, html, facts)
    assert not results[ns["GATE"]].passed, f"{plant.name}: {ns['GATE']} did not fail"
    assert results[ns["GATE"]].issues


def test_planted_error_files_exist_with_header_and_cover_the_spec_list():
    names = {p.stem for p in PLANT_FILES}
    for needed in ["factbox_needs_review_fact", "factbox_unknown_id", "factbox_blocked_host_fact",
                   "factbox_value_altered"]:
        assert needed in names, f"missing planted error {needed}.py"
    for p in PLANT_FILES:
        text = p.read_text(encoding="utf-8")
        assert text.splitlines()[0].startswith("# PLANTS:"), p.name
        assert "Must fail" in text.split("\n\n")[0], p.name


def test_issues_name_the_planted_fact():
    for stem, fid in [("factbox_needs_review_fact", "f_nc"), ("factbox_unknown_id", "f_nope"),
                      ("factbox_blocked_host_fact", "f_blocked")]:
        ns = runpy.run_path(str(PLANT_DIR / f"{stem}.py"))
        r = check_facts_allowed(ns["PAGE"], ns["FACTS"], fx.ALLOWED, URLS, fx.SOURCES_CFG)
        assert any(fid in i for i in r.issues), stem

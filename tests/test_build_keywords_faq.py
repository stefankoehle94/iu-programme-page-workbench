"""Phase 4b step 4: keywords in the text + FAQ (docs/superpowers/specs/2026-12-02-page-build-design.md,
last section). Offline, no models.

Contracts assumed where the spec leaves room (see the report that came with these tests):
  check_keyword_fit(page, html, keyword_map, skipped=())     skipped = set of keyword strings
  keyword_plan(keyword_map, usable, sections) in pipeline.build.inputs; "head" and the lists in
      "sections" and "faq_questions" hold keyword strings
  writer_input(..., keyword_plan=None) -> {"keywords": {"head": [...]}, "faq_questions": [...],
      "sections": [{..., "keywords": [...]}]}; no plan = the old payload, no new keys
  assemble(out, programme, usable, build_cfg, keyword_map=None) (keyword-only keyword_map)
  page["sections"][faq] = {"key": "faq", "sentences": [...], "faq": [{question, sentence_ids}]}
  check_no_keyword_stuffing(page, html, keyword_map); run_gates(..., keyword_map=None)
Planted errors: tests/planted_errors/build_keywords/*.py
  gate plants   define CHECK and result(tmp_path) -> CheckResult
  drop_ plants  define QUESTION and writer_output()
"""
import copy
import json
import runpy
from pathlib import Path

import jsonschema
import pytest
import yaml
from bs4 import BeautifulSoup

from pipeline.build.agents import WRITER_SCHEMA
from pipeline.build.gates import (check_claims_cited, check_keyword_fit, check_no_keyword_stuffing,
                                  check_no_proof_on_page, check_no_unsupported, run_gates, status)
from pipeline.build.inputs import keyword_plan, usable_facts, writer_input
from pipeline.build.loop import assemble, build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_keywords"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
GATE_PLANTS = [p for p in PLANTS if not p.name.startswith("drop_")]
DROP_PLANTS = [p for p in PLANTS if p.name.startswith("drop_")]
URLS = {sid: m["url"] for sid, m in fx.SOURCE_META.items()}
Q1, Q2 = fx.FAQ_Q_ADMISSION, fx.FAQ_Q_COST


def usable(doc=None):
    return usable_facts(doc or fx.fact_doc(), fx.ALLOWED)


def kfit(entries, page=None, html=None, skipped=()):
    page = page or fx.good_page_faq()
    return check_keyword_fit(page, html or fx.render_faq(page), fx.keyword_map(entries),
                             skipped=set(skipped))


# ---------- check_keyword_fit: matching ----------

def test_known_good_page_with_faq_has_every_keyword():
    page = fx.good_page_faq()
    r = check_keyword_fit(page, fx.render_faq(page), fx.keyword_map_faq())
    assert r.score == 100 and r.issues == [] and status(r) == "pass"


def test_words_in_any_order_match():
    # admission text: "Du kannst mit Abitur oder Fachabitur starten."
    assert kfit([fx.keyword_entry("starten Abitur kannst", "section", section="admission")]).score == 100


def test_matching_is_case_insensitive_and_ignores_punctuation_in_the_keyword():
    assert kfit([fx.keyword_entry("KANN ICH das studieren?", "heading", section="admission")]).score == 100


def test_natural_wording_around_the_words_is_fine():
    # title: "Testprogramm studieren: Zugang, Kosten, Dauer"
    assert kfit([fx.keyword_entry("Zugang Testprogramm studieren", "title", section="head")]).score == 100


def test_every_word_must_be_there_one_missing_word_is_a_miss():
    r = kfit([fx.keyword_entry("Abitur starten Raumfahrt", "section", section="admission")])
    assert r.score == 0 and status(r) == "fail"


# ---------- check_keyword_fit: targets ----------

@pytest.mark.parametrize("target,found", [("title", {"Testprogramm"}), ("h1", {"Testprogramm"}),
                                          ("meta", {"wichtigen Infos"})])
def test_head_targets_read_only_their_own_text(target, found):
    # Changed 2026-12-02 (spec "Keyword variants + keyword minimum"): title, h1 and meta each
    # read their own text, no longer one shared head text. "Testprogramm" is in title and H1;
    # "wichtigen Infos" only in the meta description.
    for kw in ("Testprogramm", "wichtigen Infos"):
        want = 100 if kw in found else 0
        assert kfit([fx.keyword_entry(kw, target, section="head")]).score == want, kw
    assert kfit([fx.keyword_entry("Abitur", target, section="head")]).score == 0   # body only


def test_head_target_does_not_find_a_word_only_in_a_section():
    r = kfit([fx.keyword_entry("Abitur", "title", section="head")])
    assert status(r) == "fail" and any("Abitur" in i for i in r.issues)


@pytest.mark.parametrize("target,section,words", [
    ("heading", "cost", "Was kostet Studium"),                   # the heading is part of the section text
    ("section", "admission", "Abitur Fachabitur starten"),
    ("cta", "next_step", "Dein nächster Schritt Lies Ruhe"),     # heading and sentence of next_step
])
def test_heading_section_cta_look_in_that_sections_text_including_its_heading(target, section, words):
    assert kfit([fx.keyword_entry(words, target, section=section)]).score == 100


@pytest.mark.parametrize("target", ["heading", "section", "cta"])
def test_section_targets_do_not_look_elsewhere(target):
    r = kfit([fx.keyword_entry("Abitur", target, section="cost")])          # Abitur is in admission
    assert r.score == 0 and status(r) == "fail"
    r = kfit([fx.keyword_entry("Zugang", target, section="admission")])     # Zugang is in the title
    assert r.score == 0


def test_faq_target_looks_at_the_faq_questions_whatever_the_section_field_says():
    # the entries from faq_keyword_entries() say section admission / cost, the FAQ holds the question
    r = kfit(fx.faq_keyword_entries())
    assert r.score == 100 and r.issues == []


def test_faq_target_does_not_count_an_answer():
    # "Fachabitur starten" is in the answer of Q1 and in admission, not in any question
    r = kfit([fx.keyword_entry("Fachabitur starten", "faq", section="admission")])
    assert r.score == 0 and status(r) == "fail"


def test_faq_target_misses_when_the_page_has_no_faq():
    page = fx.good_page()
    r = check_keyword_fit(page, fx.render_with_sources(page), fx.keyword_map(fx.faq_keyword_entries()))
    assert r.score == 0 and status(r) == "fail"


# ---------- check_keyword_fit: status, issues, skipped ----------

def test_a_missing_must_appear_keyword_fails_the_check_and_is_named():
    r = kfit([fx.keyword_entry("Testprogramm", "title", section="head"),
              fx.keyword_entry("Raumfahrttechnik", "section", section="admission"),
              fx.keyword_entry("Mondlandung", "title", section="head")])
    assert (r.name, r.kind) == ("keyword_fit", "score")
    assert status(r) == "fail" and r.passed is False
    assert r.score == round(100 / 3, 1)                     # the score stays the share found
    assert len(r.issues) == 2
    assert any("Raumfahrttechnik" in i for i in r.issues)
    assert any("Mondlandung" in i for i in r.issues)
    assert not any("Testprogramm" in i for i in r.issues)


def test_a_missing_keyword_that_need_not_appear_does_not_fail():
    r = kfit([fx.keyword_entry("Testprogramm", "title", section="head"),
              fx.keyword_entry("Raumfahrttechnik", "section", section="admission", must_appear=False)])
    assert status(r) == "pass" and r.score == 100 and r.issues == []


def test_a_skipped_keyword_is_not_counted_and_does_not_fail():
    entries = [fx.keyword_entry("Testprogramm", "title", section="head"),
               fx.keyword_entry("Raumfahrttechnik", "section", section="time_model")]
    r = kfit(entries, skipped={"Raumfahrttechnik"})
    assert status(r) == "pass" and r.score == 100 and r.issues == []


def test_skipped_keywords_leave_the_share_of_the_others():
    entries = [fx.keyword_entry("Testprogramm", "title", section="head"),
               fx.keyword_entry("Mondlandung", "title", section="head"),
               fx.keyword_entry("Raumfahrttechnik", "section", section="time_model")]
    r = kfit(entries, skipped={"Raumfahrttechnik"})
    assert status(r) == "fail" and r.score == 50
    assert len(r.issues) == 1 and "Mondlandung" in r.issues[0]


def test_skipped_defaults_to_nothing_skipped():
    r = check_keyword_fit(fx.good_page_faq(), fx.render_faq(),
                          fx.keyword_map([fx.keyword_entry("Mondlandung", "title", section="head")]))
    assert status(r) == "fail"


# ---------- inputs.keyword_plan ----------

def plan_map():
    return fx.keyword_map([
        fx.keyword_entry("Testprogramm studieren", "title", section="head", priority="primary"),
        fx.keyword_entry("Testprogramm Bachelor", "meta", section="head", must_appear=False),
        fx.keyword_entry("Testprogramm Studium", "h1", section="head", must_appear=False),
        fx.keyword_entry("Testprogramm ohne Abitur", "section", section="admission", must_appear=False),
        fx.keyword_entry("Testprogramm Zulassung", "heading", section="admission"),
        fx.keyword_entry("Testprogramm Kosten", "cta", section="next_step", must_appear=False),
        fx.keyword_entry("Testprogramm Studienstart", "section", section="time_model"),
        *fx.faq_keyword_entries()])


def test_keyword_plan_has_the_agreed_shape():
    plan = keyword_plan(plan_map(), usable(), fx.build_cfg()["sections"])
    assert set(plan) == {"head", "sections", "faq_questions", "skipped"}
    assert isinstance(plan["head"], list) and isinstance(plan["sections"], dict)
    assert plan["skipped"] == []                                   # every topic has a fact here


def test_keyword_plan_head_holds_title_h1_and_meta_keywords():
    plan = keyword_plan(plan_map(), usable(), fx.build_cfg()["sections"])
    assert set(plan["head"]) == {"Testprogramm studieren", "Testprogramm Bachelor",
                                 "Testprogramm Studium"}
    assert plan["head"][0] == "Testprogramm studieren"             # the primary keyword first


def test_keyword_plan_sections_hold_their_keywords_must_appear_first():
    plan = keyword_plan(plan_map(), usable(), fx.build_cfg()["sections"])
    assert plan["sections"]["admission"] == ["Testprogramm Zulassung", "Testprogramm ohne Abitur"]
    assert plan["sections"]["time_model"] == ["Testprogramm Studienstart"]
    assert "head" not in plan["sections"]


def test_keyword_plan_faq_questions_are_the_faq_keywords():
    plan = keyword_plan(plan_map(), usable(), fx.build_cfg()["sections"])
    assert plan["faq_questions"] == [Q1, Q2]
    assert Q1 not in sum(plan["sections"].values(), [])


def no_time_model_facts():
    return [f for f in usable() if f["field"] not in ("duration", "study_start", "exam_format")]


def test_a_must_appear_keyword_of_a_section_without_a_usable_fact_is_skipped():
    plan = keyword_plan(plan_map(), no_time_model_facts(), fx.build_cfg()["sections"])
    assert [s["keyword"] for s in plan["skipped"]] == ["Testprogramm Studienstart"]
    assert "no fact" in plan["skipped"][0]["reason"]
    assert "time_model" not in plan["sections"] or plan["sections"]["time_model"] == []


def test_a_keyword_that_need_not_appear_is_not_listed_as_skipped():
    km = fx.keyword_map([fx.keyword_entry("Testprogramm Studienstart", "section",
                                          section="time_model", must_appear=False)])
    plan = keyword_plan(km, no_time_model_facts(), fx.build_cfg()["sections"])
    assert plan["skipped"] == []


def test_faq_question_without_facts_in_its_topic_section_is_not_asked_and_is_skipped():
    no_cost = [f for f in usable() if f["field"] not in ("price", "trial_month", "funding")]
    plan = keyword_plan(plan_map(), no_cost, fx.build_cfg()["sections"])
    assert plan["faq_questions"] == [Q1]
    assert [s["keyword"] for s in plan["skipped"]] == [Q2]


def test_head_keywords_are_never_skipped():
    plan = keyword_plan(plan_map(), usable()[:1], fx.build_cfg()["sections"])
    assert "Testprogramm studieren" in plan["head"]
    assert "Testprogramm studieren" not in [s["keyword"] for s in plan["skipped"]]


# ---------- inputs.writer_input ----------

def test_writer_input_without_a_plan_is_unchanged():
    secs = fx.build_cfg()["sections"]
    base = writer_input(fx.PROGRAMME, usable(), secs)
    assert writer_input(fx.PROGRAMME, usable(), secs, keyword_plan=None) == base
    assert "keywords" not in base and "faq_questions" not in base
    assert all("keywords" not in s for s in base["sections"])


def test_writer_input_puts_the_plan_in_the_payload():
    secs = fx.build_cfg()["sections"]
    plan = keyword_plan(plan_map(), usable(), secs)
    payload = writer_input(fx.PROGRAMME, usable(), secs, keyword_plan=plan)
    assert payload["keywords"]["head"] == plan["head"]
    assert payload["faq_questions"] == [Q1, Q2]
    by_key = {s["key"]: s for s in payload["sections"]}
    assert by_key["admission"]["keywords"] == plan["sections"]["admission"]
    assert by_key["time_model"]["keywords"] == ["Testprogramm Studienstart"]
    json.dumps(payload, ensure_ascii=False)                       # still plain JSON


def test_writer_input_plan_keeps_facts_and_sections_as_before():
    secs = fx.build_cfg()["sections"]
    base = writer_input(fx.PROGRAMME, usable(), secs)
    payload = writer_input(fx.PROGRAMME, usable(), secs, keyword_plan=keyword_plan(plan_map(), usable(), secs))
    assert payload["programme"] == base["programme"]
    assert [(s["key"], s["heading"], s["facts"]) for s in payload["sections"]] \
        == [(s["key"], s["heading"], s["facts"]) for s in base["sections"]]


# ---------- WRITER_SCHEMA ----------

def test_writer_schema_still_takes_an_old_output():
    jsonschema.validate(fx.good_writer_output(), WRITER_SCHEMA)


def test_writer_schema_takes_an_optional_faq():
    jsonschema.validate(fx.good_writer_output_faq(), WRITER_SCHEMA)
    out = fx.good_writer_output()
    out["faq"] = []
    jsonschema.validate(out, WRITER_SCHEMA)


@pytest.mark.parametrize("faq", [
    [{"question": Q1}],                                                   # no sentences
    [{"sentences": [fx._s("x", ["f_deg"])]}],                             # no question
    [{"question": "", "sentences": [fx._s("x", ["f_deg"])]}],             # empty question
    [{"question": Q1, "sentences": [fx._s("x", ["f_deg"])], "extra": 1}],
    [{"question": Q1, "sentences": [{"text": "x"}]}],                     # sentence without type
    "not a list",
])
def test_writer_schema_rejects_a_malformed_faq(faq):
    out = fx.good_writer_output()
    out["faq"] = faq
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(out, WRITER_SCHEMA)


# ---------- assemble: the FAQ section ----------

def assembled(out, km=None):
    return assemble(out, fx.PROGRAMME, usable(), fx.faq_build_cfg(), keyword_map=km or fx.keyword_map_faq())


def faq_of(page):
    return next(s for s in page["sections"] if s["key"] == "faq")


def test_assemble_builds_the_faq_section_before_next_step():
    page = assembled(fx.good_writer_output_faq())
    keys = [s["key"] for s in page["sections"]]
    assert keys.index("faq") == keys.index("next_step") - 1
    faq = faq_of(page)
    assert faq["heading"] == fx.FAQ_HEADING
    assert [s["text"] for s in faq["sentences"]] == ["Du kannst mit Abitur oder Fachabitur starten.",
                                                     "Regulär kostet das Fernstudium 359 € im Monat."]


def test_assemble_gives_faq_sentences_page_order_ids_and_lists_them_per_question():
    page = assembled(fx.good_writer_output_faq())
    faq = faq_of(page)
    assert [s["id"] for s in faq["sentences"]] == ["s8", "s9"]
    assert faq["faq"] == [{"question": Q1, "sentence_ids": ["s8"]},
                          {"question": Q2, "sentence_ids": ["s9"]}]
    nxt = next(s for s in page["sections"] if s["key"] == "next_step")
    assert [s["id"] for s in nxt["sentences"]] == ["s10"]           # numbering goes on after the FAQ
    ids = [s["id"] for sec in page["sections"] for s in sec["sentences"]]
    assert ids == [f"s{i}" for i in range(1, 11)]
    sent = faq["sentences"][0]
    assert (sent["type"], sent["fact_ids"]) == ("fact", ["f_abitur"])


def test_assemble_matches_the_questions_case_insensitively():
    out = fx.good_writer_output_faq()
    out["faq"][0]["question"] = Q1.upper()
    faq = faq_of(assembled(out))
    assert len(faq["faq"]) == 2 and faq["faq"][0]["question"].lower() == Q1.lower()


def test_assemble_matching_is_exact_not_by_words():
    out = fx.good_writer_output_faq()
    out["faq"][0]["question"] = "Testprogramm ohne Abitur studieren, geht das?"   # same words, not the keyword
    faq = faq_of(assembled(out))
    assert [q["question"] for q in faq["faq"]] == [Q2]


def test_assemble_drops_a_question_that_is_not_a_faq_keyword():
    ns = runpy.run_path(str(PLANT_DIR / "drop_faq_question_not_in_map.py"))
    faq = faq_of(assembled(ns["writer_output"]()))
    assert [q["question"] for q in faq["faq"]] == [Q1, Q2]
    assert ns["QUESTION"] not in json.dumps(faq, ensure_ascii=False)
    assert len(faq["sentences"]) == 2


def test_assemble_drops_a_question_whose_answer_has_no_fact_sentence():
    out = fx.good_writer_output_faq()
    out["faq"][1]["sentences"] = [fx._s("Dazu sagen wir gleich mehr.")]     # framing only
    faq = faq_of(assembled(out))
    assert [q["question"] for q in faq["faq"]] == [Q1]
    assert [s["id"] for s in faq["sentences"]] == ["s8"]


def test_assemble_ignores_keywords_that_are_not_target_faq():
    km = fx.keyword_map(fx.keyword_map()["keywords"])             # no faq keyword at all
    faq = faq_of(assembled(fx.good_writer_output_faq(), km))
    assert faq["sentences"] == [] and faq.get("faq", []) == []


def test_assemble_without_faq_output_gives_an_empty_faq_section():
    faq = faq_of(assembled(fx.good_writer_output()))
    assert faq["sentences"] == [] and faq.get("faq", []) == []


# ---------- render ----------

def soup_of(html):
    return BeautifulSoup(html, "html.parser")


def test_render_faq_section_has_an_h3_per_question_and_the_answers():
    soup = soup_of(fx.render_faq())
    sec = soup.find("section", attrs={"data-section": "faq"})
    assert sec is not None
    assert fx.FAQ_HEADING in sec.get_text(" ")
    assert [h.get_text(" ").strip() for h in sec.find_all("h3")] == [Q1, Q2]
    answers = [h.find_next("p").get_text(" ").strip() for h in sec.find_all("h3")]
    assert "Du kannst mit Abitur oder Fachabitur starten." in answers[0]
    assert "359 €" in answers[1] and "359 €" not in answers[0]


def test_render_faq_sits_before_the_next_step():
    soup = soup_of(fx.render_faq())
    keys = [s["data-section"] for s in soup.find_all("section", attrs={"data-section": True})]
    assert keys.index("faq") < keys.index("next_step")


def test_render_has_no_script_and_still_one_primary_cta():
    html = fx.render_faq()
    soup = soup_of(html)
    assert soup.find("script") is None and "FAQPage" not in html and "ld+json" not in html
    assert len(soup.find_all(attrs={"data-cta": "primary"})) == 3      # hero, cost, end (2026-12-03)


def test_render_without_faq_has_no_faq_section():
    assert soup_of(fx.render_with_sources()).find("section", attrs={"data-section": "faq"}) is None


def test_faq_page_shows_no_proof():
    assert check_no_proof_on_page(fx.render_faq()).passed


# ---------- gates on FAQ answers ----------

def test_known_good_faq_page_passes_claims_cited_and_no_unsupported():
    page = fx.good_page_faq()
    assert check_claims_cited(page, fx.judge_ok(page)).passed
    assert check_no_unsupported(fx.judge_ok(page)).passed


def test_a_framing_sentence_in_an_faq_answer_fails_claims_cited():
    out = fx.good_writer_output_faq()
    out["faq"][0]["sentences"].append(fx._s("Das lohnt sich."))             # framing, no fact id
    page = fx.good_page_faq(out)
    r = check_claims_cited(page, fx.judge_ok(page))
    assert status(r) == "fail" and any("Das lohnt sich" in i for i in r.issues)


def test_a_framing_sentence_outside_the_faq_is_still_fine():
    page = fx.good_page_faq()
    assert any(s["type"] == "framing" for s in next(x for x in page["sections"] if x["key"] == "cost")["sentences"])
    assert check_claims_cited(page, fx.judge_ok(page)).passed


def test_an_unsupported_faq_answer_fails_no_unsupported():
    page = fx.good_page_faq()
    r = check_no_unsupported(fx.judge_ok(page, {"s9": "unsupported"}))
    assert status(r) == "fail" and any(i.startswith("s9") for i in r.issues)


# ---------- no_keyword_stuffing ----------

def stuff(times, section="admission", keyword="Studienstart", extra=()):
    page = fx.page_with_repeated_keyword(keyword, times, section)
    km = fx.keyword_map_faq()
    km["keywords"] += [fx.keyword_entry(keyword, "section", section=section), *extra]
    return check_no_keyword_stuffing(page, fx.render_faq(page), km)


def test_known_good_page_has_no_keyword_stuffing():
    page = fx.good_page_faq()
    r = check_no_keyword_stuffing(page, fx.render_faq(page), fx.keyword_map_faq())
    assert (r.name, r.kind) == ("no_keyword_stuffing", "gate")
    assert status(r) == "pass" and r.issues == []


def test_a_keyword_three_times_in_a_section_is_fine():
    assert status(stuff(3)) == "pass"


def test_a_keyword_four_times_in_a_section_fails_and_is_named():
    r = stuff(4)
    assert status(r) == "fail" and r.passed is False
    assert any("Studienstart" in i and "admission" in i for i in r.issues)


def test_stuffing_is_counted_case_insensitive():
    page = fx.page_with_repeated_keyword("STUDIENSTART", 4)
    km = fx.keyword_map([fx.keyword_entry("studienstart", "section", section="admission")])
    assert status(check_no_keyword_stuffing(page, fx.render_faq(page), km)) == "fail"


def test_the_same_keyword_spread_over_sections_is_not_stuffing():
    page = fx.page_with_repeated_keyword("Studienstart", 2, "admission")
    other = fx.page_with_repeated_keyword("Studienstart", 2, "cost")
    cost = next(s for s in other["sections"] if s["key"] == "cost")
    next(s for s in page["sections"] if s["key"] == "cost")["sentences"].extend(
        [{**s, "id": f"s{20 + i}"} for i, s in enumerate(cost["sentences"][-2:])])
    km = fx.keyword_map([fx.keyword_entry("Studienstart", "section", section="admission")])
    assert status(check_no_keyword_stuffing(page, fx.render_faq(page), km)) == "pass"


def test_no_keyword_map_is_not_run():
    page = fx.good_page_faq()
    r = check_no_keyword_stuffing(page, fx.render_faq(page), None)
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run: ")


def test_run_gates_runs_stuffing_with_a_map_and_not_without():
    page = fx.good_page_faq()
    html = fx.render_faq(page)
    args = (page, html, fx.facts_by_id(), fx.ALLOWED, URLS, fx.SOURCES_CFG)
    kw = dict(judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY, **fx.gate_cfg())
    with_map = {g.name: g for g in run_gates(*args, **kw, keyword_map=fx.keyword_map_faq())}
    assert status(with_map["no_keyword_stuffing"]) == "pass"
    applies = {n: g for n, g in with_map.items() if n not in fx.NOT_APPLICABLE_OK}
    assert {n: status(g) for n, g in applies.items()} == {n: "pass" for n in applies}
    without = {g.name: g for g in run_gates(*args, **kw)}
    assert status(without["no_keyword_stuffing"]) == "not_run"


def test_run_gates_fails_the_stuffed_page():
    page = fx.page_with_repeated_keyword("Studienstart", 4)
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Studienstart", "section", section="admission"))
    results = run_gates(page, fx.render_faq(page), fx.facts_by_id(), fx.ALLOWED, URLS, fx.SOURCES_CFG, **fx.gate_cfg(),
                        judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY, keyword_map=km)
    assert status(next(g for g in results if g.name == "no_keyword_stuffing")) == "fail"


# ---------- planted errors ----------

@pytest.mark.parametrize("plant", GATE_PLANTS, ids=lambda p: p.stem)
def test_gate_plant_fails_for_the_right_check(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    r = ns["result"](tmp_path)
    assert r.name == ns["CHECK"]
    assert status(r) == "fail", r
    assert r.issues and not r.issues[0].startswith("not run")


@pytest.mark.parametrize("plant", DROP_PLANTS, ids=lambda p: p.stem)
def test_drop_plant_never_reaches_the_page(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    result = faq_build(tmp_path, FaqRunner(writer_outputs=[ns["writer_output"]()]))
    assert ns["QUESTION"] not in result["html"]
    assert ns["QUESTION"] not in json.dumps(result["page"], ensure_ascii=False)
    dropped = result["report"]["faq_dropped"]
    assert any(ns["QUESTION"] in json.dumps(d, ensure_ascii=False) for d in dropped)


def test_planted_files_have_headers_and_cover_the_required_errors():
    assert {p.stem for p in PLANTS} >= {"keyword_missing", "faq_answer_unsupported",
                                        "drop_faq_question_not_in_map", "faq_answer_framing_only",
                                        "keyword_stuffed"}
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").split("\n\n")[0]
        assert first.startswith("# PLANTS:") and "Must fail" in first, p.name


def test_the_planted_errors_differ_from_the_known_good_input(tmp_path):
    page = fx.good_page_faq()
    html = fx.render_faq(page)
    assert status(check_keyword_fit(page, html, fx.keyword_map_faq())) == "pass"
    assert status(check_no_keyword_stuffing(page, html, fx.keyword_map_faq())) == "pass"
    assert check_claims_cited(page, fx.judge_ok(page)).passed
    assert check_no_unsupported(fx.judge_ok(page)).passed


# ---------- build_page ----------

class FaqRunner(FakeRunner):
    """FakeRunner whose judge reads the payload (FAQ sentences shift the ids, so counting writer
    sentences is not enough). `unsupported` / `claim`: text snippets that get the failing verdict."""

    def __init__(self, *a, unsupported=(), claim=(), **kw):
        super().__init__(*a, **kw)
        self.unsupported, self.claim = list(unsupported), list(claim)

    def __call__(self, *, system, user, schema, model):
        if model != fx.MODELS["judge"]:
            return super().__call__(system=system, user=user, schema=schema, model=model)
        self.calls.append({"role": "judge", "model": model, "system": system, "user": user,
                           "schema": schema})
        sents = []
        for item in json.loads(user)["sentences"]:
            text = item["text"]
            if item["type"] == "fact":
                bad = any(t in text for t in self.unsupported)
                sents.append({"id": item["id"], "verdict": "unsupported" if bad else "supported",
                              "reason": "ok"})
            else:
                bad = any(t in text for t in self.claim)
                sents.append({"id": item["id"], "verdict": "framing_has_claim" if bad else "framing_ok",
                              "reason": "ok"})
        return {"tone": [], "sentences": sents,
                "coverage": [{"section": k, "answer": "yes", "reason": "ok"} for k in fx.QUESTION_SECTIONS]}


def faq_build(tmp_path, runner=None, doc=None, km=None, **settings):
    return build_page(fx.PROGRAMME, doc or fx.fact_doc(), runner or FaqRunner(),
                      settings=fx.settings(**settings), build_cfg=fx.faq_build_cfg(), models=fx.MODELS,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                      keyword_map=fx.keyword_map_faq() if km is None else km,
                      glossary=fx.CLEAN_GLOSSARY)


def gate(result, name, rnd=0):
    return next(g for g in result["report"]["rounds"][rnd]["gates"] if g["name"] == name)


def writer_user(runner):
    return json.loads(next(c for c in runner.calls if c["role"] == "writer")["user"])


def test_a_page_with_all_keywords_facts_and_an_faq_is_auto_released(tmp_path):
    runner = FaqRunner(writer_outputs=[fx.good_writer_output_faq()])
    result = faq_build(tmp_path, runner)
    assert result["status"] == "auto_released", result["report"]["decision"]
    report = result["report"]
    assert report["keywords_skipped"] == [] and report["faq_dropped"] == []
    assert gate(result, "keyword_fit")["status"] == "pass"
    assert gate(result, "no_keyword_stuffing")["status"] == "pass"
    assert 'data-section="faq"' in result["html"] and Q1 in result["html"]
    assert faq_of(result["page"])["faq"][0]["sentence_ids"] == ["s8"]


def test_build_gives_the_writer_the_keyword_plan(tmp_path):
    runner = FaqRunner(writer_outputs=[fx.good_writer_output_faq()])
    faq_build(tmp_path, runner)
    payload = writer_user(runner)
    assert "Testprogramm" in payload["keywords"]["head"]
    assert payload["faq_questions"] == [Q1, Q2]
    assert "Abitur" in {k for s in payload["sections"] if s["key"] == "admission" for k in s["keywords"]}


def test_build_without_a_keyword_map_gives_the_old_payload(tmp_path):
    runner = FaqRunner(writer_outputs=[fx.good_writer_output()])
    build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(), build_cfg=fx.faq_build_cfg(),
               models=fx.MODELS, source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
               keyword_map=None, glossary=fx.CLEAN_GLOSSARY)
    payload = writer_user(runner)
    assert "keywords" not in payload and "faq_questions" not in payload


def test_build_lists_a_dropped_faq_question_in_the_report(tmp_path):
    ns = runpy.run_path(str(PLANT_DIR / "drop_faq_question_not_in_map.py"))
    out = ns["writer_output"]()
    out["faq"][1]["sentences"] = [fx._s("Wir sagen später mehr.")]             # Q2: framing only
    result = faq_build(tmp_path, FaqRunner(writer_outputs=[out]))
    dropped = json.dumps(result["report"]["faq_dropped"], ensure_ascii=False)
    assert ns["QUESTION"] in dropped and Q2 in dropped and Q1 not in dropped
    assert all(isinstance(d, dict) and d.get("question") for d in result["report"]["faq_dropped"])
    for gone in (ns["QUESTION"], Q2):
        assert gone not in result["html"]


def test_build_lists_skipped_keywords_and_does_not_fail_keyword_fit_for_them(tmp_path):
    doc = fx.fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f["id"] != "f_dur"]          # time_model: no usable fact
    out = fx.good_writer_output_faq()
    out["sections"] = [s for s in out["sections"] if s["key"] != "time_model"]
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Testprogramm Studienstart", "section", section="time_model"))
    result = faq_build(tmp_path, FaqRunner(writer_outputs=[out]), doc=doc, km=km)
    skipped = result["report"]["keywords_skipped"]
    assert [s["keyword"] for s in skipped] == ["Testprogramm Studienstart"]
    assert "no fact" in skipped[0]["reason"]
    assert gate(result, "keyword_fit")["status"] == "pass"


def test_build_with_a_missing_keyword_fails_keyword_fit_and_tells_the_reviser(tmp_path):
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Raumfahrttechnik", "section", section="admission"))
    runner = FaqRunner(writer_outputs=[fx.good_writer_output_faq()])
    result = faq_build(tmp_path, runner, km=km, max_rounds=2)
    assert gate(result, "keyword_fit")["status"] == "fail"
    revise_calls = [c for c in runner.calls if c["role"] == "reviser"]
    assert revise_calls, "a failed keyword_fit must trigger another round"
    failures = json.loads(revise_calls[0]["user"])["failures"]
    assert "Raumfahrttechnik" in json.dumps(failures, ensure_ascii=False)


def test_a_missing_keyword_alone_does_not_decide_the_release_by_itself_but_is_reported(tmp_path):
    # release stays with gates + score; the report still names the keyword
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Raumfahrttechnik", "section", section="admission"))
    result = faq_build(tmp_path, FaqRunner(writer_outputs=[fx.good_writer_output_faq()]), km=km, max_rounds=1)
    assert "Raumfahrttechnik" in json.dumps(gate(result, "keyword_fit")["issues"], ensure_ascii=False)


def test_an_unsupported_faq_answer_blocks_the_release(tmp_path):
    runner = FaqRunner(writer_outputs=[fx.good_writer_output_faq()], unsupported=["359 €"])
    result = faq_build(tmp_path, runner, max_rounds=1)
    assert result["status"] == "exception"
    assert "no_unsupported" in result["report"]["rounds"][0]["failed"]


def test_a_framing_sentence_in_an_faq_answer_blocks_the_release(tmp_path):
    out = fx.good_writer_output_faq()
    out["faq"][0]["sentences"].append(fx._s("Das lohnt sich."))
    result = faq_build(tmp_path, FaqRunner(writer_outputs=[out]), max_rounds=1)
    assert result["status"] == "exception"
    assert "claims_cited" in result["report"]["rounds"][0]["failed"]


def test_a_stuffed_page_fails_no_keyword_stuffing_in_a_build(tmp_path):
    out = fx.good_writer_output_faq()
    adm = next(s for s in out["sections"] if s["key"] == "admission")
    adm["sentences"] += [fx._s("Studienstart ist bei Dir flexibel.") for _ in range(4)]
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Studienstart", "section", section="admission"))
    result = faq_build(tmp_path, FaqRunner(writer_outputs=[out]), km=km, max_rounds=1)
    assert "no_keyword_stuffing" in result["report"]["rounds"][0]["failed"]
    assert result["status"] == "exception"


# ---------- config ----------

def test_real_config_has_the_faq_section_and_requires_no_keyword_stuffing():
    cfg = fx.real_build_cfg()
    keys = [s["key"] for s in cfg["sections"]]
    assert keys.index("faq") == keys.index("contact") - 1          # basics 2026-12-04: contact closes
    faq = cfg["sections"][keys.index("faq")]
    assert (faq["heading"], faq["question"], faq["fields"]) == ("Häufige Fragen", False, [])
    assert "no_keyword_stuffing" in cfg["required_checks"]


def test_fixture_build_cfg_keeps_the_faq_section():
    assert "faq" in [s["key"] for s in fx.build_cfg()["sections"]]
    assert "content" not in [s["key"] for s in fx.build_cfg()["sections"]]


# ---------- review fixes (code-reviewer, 2026-12-02) ----------

def test_the_judge_sees_each_faq_answer_with_its_question(tmp_path):
    runner = FaqRunner(writer_outputs=[fx.good_writer_output_faq()])
    faq_build(tmp_path, runner)
    judge_items = json.loads(next(c for c in runner.calls if c["role"] == "judge")["user"])["sentences"]
    faq_items = [i for i in judge_items if i["section"] == "faq"]
    assert faq_items and {i["question"] for i in faq_items} == {Q1, Q2}


def test_judge_prompt_says_an_answer_must_answer_its_question():
    text = (Path(__file__).resolve().parent.parent / "prompts" / "judge.md").read_text(encoding="utf-8")
    assert "question" in text and "answer" in text.lower()


def test_last_round_does_not_release_a_page_worse_than_an_earlier_passing_one(tmp_path):
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Raumfahrttechnik", "section", section="admission"))
    km["keywords"].append(fx.keyword_entry("Mondlandung", "section", section="cost"))
    worse = fx.good_writer_output_faq()
    worse["title"] = "Runde 2 Testprogramm studieren: Zugang, Kosten"
    better = fx.good_writer_output_faq()
    adm = next(s for s in better["sections"] if s["key"] == "admission")
    adm["sentences"][0]["text"] = "Du kannst mit Abitur oder Fachabitur starten, ganz ohne Raumfahrttechnik."
    # round 1: 1 keyword missing (better); round 2: 2 missing (worse) → round 1 must be released
    runner = FaqRunner(writer_outputs=[better], reviser_outputs=[worse])
    result = faq_build(tmp_path, runner, km=km, max_rounds=2)
    assert result["status"] == "auto_released"
    assert not result["page"]["title"].startswith("Runde 2")


def test_a_faq_keyword_without_a_section_is_asked_when_any_fact_exists():
    km = fx.keyword_map([fx.keyword_entry(Q1, "faq", section=None)])
    plan = keyword_plan(km, usable(), fx.build_cfg()["sections"])
    assert plan["faq_questions"] == [Q1] and plan["skipped"] == []


def test_stuffing_limit_lives_in_config_and_faq_questions_do_not_count():
    assert fx.real_build_cfg()["keywords"]["stuffing_max"] == 3
    page = fx.good_page_faq()
    html = fx.render_faq(page)
    # the question is the keyword; three more uses in the answers stay within the limit
    html = html.replace("Du kannst mit Abitur oder Fachabitur starten.",
                        f"{Q1} {Q1} {Q1}", 1)
    km = fx.keyword_map([fx.keyword_entry(Q1, "faq", section="admission")])
    assert check_no_keyword_stuffing(page, html, km).passed


def test_the_reviser_learns_why_a_faq_question_was_dropped(tmp_path):
    out = fx.good_writer_output_faq()
    out["faq"][1]["sentences"] = [fx._s("Dazu gleich mehr.")]           # Q2 dropped: no fact
    runner = FaqRunner(writer_outputs=[out])
    faq_build(tmp_path, runner, max_rounds=2)
    revise = [c for c in runner.calls if c["role"] == "reviser"]
    assert revise and Q2 in json.dumps(json.loads(revise[0]["user"])["failures"], ensure_ascii=False)

"""Spec sections "Regular price, labelled" and "Readability on our own prose"
(docs/superpowers/specs/2026-12-02-page-build-design.md, last two sections). Offline, no models.
Tests first: the code is written after these.

Contracts pinned (from the task brief; the spec leaves the rest open, see the report):
  gates.check_price_label(page, facts_by_id, cfg) -> CheckResult "price_label", kind "gate";
      cfg = {fields, regular}; not_run without cfg or when the page shows/cites no price.
  gates.run_gates(..., price_label=<dict>) returns it; falls back to build_cfg["price_label"].
  A price value = fact_box entry / table row / study_models tile with field "price".
      Entries: "label" must equal cfg["regular"]; study_models: "price_label" must.
      The fact must have evidence.price_kind == "regular".
  loop.fact_box / loop.assemble tables / loop.study_models: regular label on regular price facts;
      price facts without it are left off and listed in report["price_unlabelled"]
      [{fact_id, value, reason}] (top level of report.json, one entry per fact).
  loop._judge_payload: items "box:<id>" / "table:<id>" of price facts carry "label" and "evidence".
  inputs._brief(price fact)["price_kind"] (None when absent).
  loop.prose_html(page) -> str; loop.score() readability on it; round report["readability"] =
      {prose_score, page_score, prose_words, copied_words}.
Planted errors: tests/planted_errors/build_price/*.py (each starts "# PLANTS: ... Must ...").
  gate plants define CHECK and result(tmp_path) -> CheckResult
  loop_* plants define CHECK, doc() and leaks(result)
  readability_* plants define CHECK and page()
"""
import copy
import json
import re
import runpy
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

from pipeline.build.gates import run_gates, status
from pipeline.build.loop import build_page, score
from pipeline.checks.text import check_readability, load_rules, paragraph_readability
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_price as fp
from tests.test_build_loop import BAD_NUMBER, FakeRunner, M, failed

ROOT = fx.ROOT
PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_price"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
GATE_PLANTS = [p for p in PLANTS if not p.name.startswith(("loop_", "readability_"))]
LOOP_PLANTS = [p for p in PLANTS if p.name.startswith("loop_")]
READ_PLANTS = [p for p in PLANTS if p.name.startswith("readability_")]
URLS = {sid: m["url"] for sid, m in fx.SOURCE_META.items()}


def load(path):
    return runpy.run_path(str(path))


def price_gate(page, facts=None, cfg=fp.PRICE_LABEL_CFG):
    from pipeline.build.gates import check_price_label
    return check_price_label(page, facts or fp.facts_by_id(), copy.deepcopy(cfg))


def run(runner, doc=None, tmp_path=None, writer=None, **settings):
    """build_page with the regular-price config. Known-good inputs by default."""
    if writer:
        runner.writer_outputs = [writer]
    return build_page(fx.PROGRAMME, doc or fp.regular_fact_doc(), runner,
                      settings=fx.settings(**settings), build_cfg=fp.price_build_cfg(), models=M,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                      keyword_map=fx.keyword_map_primary())


def good_run(tmp_path, runner=None):
    return run(runner or FakeRunner(), tmp_path=tmp_path, writer=fp.regular_writer_output())


def dicts_with(obj, key, value):
    """Every dict anywhere in a json payload whose `key` equals `value`."""
    out = []
    if isinstance(obj, dict):
        if obj.get(key) == value:
            out.append(obj)
        for v in obj.values():
            out += dicts_with(v, key, value)
    elif isinstance(obj, list):
        for v in obj:
            out += dicts_with(v, key, value)
    return out


def payload(runner, role, n=0):
    return json.loads([c for c in runner.calls if c["role"] == role][n]["user"])


# ======================= config and prompts =======================

def test_config_has_the_price_label_and_requires_the_gate():
    cfg = yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))
    assert cfg["price_label"] == {"fields": ["price"], "regular": "Regulärer Preis pro Monat"}
    assert "price_label" in cfg["required_checks"]


@pytest.mark.parametrize("name", ["writer.md", "judge.md"])
def test_prompts_are_version_6_or_later_and_name_the_regular_price(name):
    text = (ROOT / "prompts" / name).read_text(encoding="utf-8")
    m = re.search(r"^Version:\s*(\d+)\b", text, re.M)
    assert m and int(m.group(1)) >= 6, "needs 'Version: 6' or later"
    assert "regulär" in text.lower() or "regular price" in text.lower()
    assert "regulär" in text.lower(), "the German word the page must use"


# ======================= the gate: known good =======================

def test_labelled_price_page_passes():
    res = price_gate(fp.labelled_page())
    assert res.name == "price_label" and res.kind == "gate"
    assert status(res) == "pass" and not res.issues


def test_gate_result_says_what_it_checked():
    res = price_gate(fp.labelled_page())
    assert res.checked and res.input


def test_a_regular_sentence_with_a_capital_or_a_run_on_word_counts():
    for text in ("Regulär kostet das Fernstudium 359 € im Monat.",
                 "Das Fernstudium kostet regulär 359 € im Monat.",
                 "Der reguläre Preis im Fernstudium ist 359 € im Monat."):
        page = fx.edit_sentence(fp.labelled_page(), "s3", text=text)
        assert status(price_gate(page)) == "pass", text


def test_gate_looks_at_faq_answers_too():
    page = fx.good_page_faq()
    page = fx.edit_sentence(page, "s9", text=fp.PLAIN_SENTENCE)       # the cost answer, cites f_price_fern
    page["fact_box"], page["study_models"] = [], []
    for sec in page["sections"]:
        sec["table"] = []
    fx.sentence(page, "s3")["text"] = fp.REGULAR_SENTENCE
    assert status(price_gate(page)) == "fail"
    page = fx.edit_sentence(page, "s9", text=fp.REGULAR_SENTENCE)
    assert status(price_gate(page)) == "pass"


def test_a_sentence_without_a_price_fact_needs_no_regulaer():
    page = fp.labelled_page()
    assert "regul" not in fx.sentence(page, "s4")["text"].lower()
    assert status(price_gate(page)) == "pass"


# ======================= the gate: planted errors =======================

def test_there_is_a_plant_for_every_spec_error_type():
    names = {p.stem for p in GATE_PLANTS}
    assert {"price_no_label_box", "price_no_label_table", "promo_shown_as_price_box",
            "promo_shown_as_price_table", "sentence_no_regulaer"} <= names
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").splitlines()[:3]
        assert first[0].startswith("# PLANTS:") and any("Must" in line for line in first), p.name


@pytest.mark.parametrize("path", GATE_PLANTS, ids=lambda p: p.stem)
def test_planted_price_error_fails_price_label(path, tmp_path):
    plant = load(path)
    res = plant["result"](tmp_path)
    assert res.name == plant["CHECK"] == "price_label"
    assert status(res) == "fail", f"{path.name} slipped through"
    assert res.issues and all(isinstance(i, str) and i for i in res.issues)


def test_a_label_alone_does_not_make_a_promo_a_regular_price():
    """The promo box entry carries the regular label; only the fact's evidence can fail it."""
    page = fp.page_with_promo_in_box()
    assert [e["label"] for e in page["fact_box"] if e["field"] == "price"] == [fp.REGULAR_LABEL] * 2
    res = price_gate(page, fp.facts_with_promo())
    assert status(res) == "fail" and any(fp.PROMO_ID in i for i in res.issues)


def test_a_price_fact_with_price_kind_promo_fails():
    facts = fp.facts_by_id()
    facts["f_price_fern"]["evidence"] = {"price_kind": "promo", "markup": "299 €"}
    assert status(price_gate(fp.labelled_page(), facts)) == "fail"


def test_issues_name_the_sentence_or_the_fact():
    res = load(PLANT_DIR / "sentence_no_regulaer.py")["result"](None)
    assert any("s3" in i for i in res.issues)
    res = load(PLANT_DIR / "price_no_label_table.py")["result"](None)
    assert any("f_price_fern" in i or "f_price_dual" in i for i in res.issues)


# ======================= the gate: not_run =======================

def test_not_run_without_config():
    from pipeline.build.gates import check_price_label
    res = check_price_label(fp.labelled_page(), fp.facts_by_id(), None)
    assert res.name == "price_label" and res.kind == "gate" and status(res) == "not_run"


def test_not_run_when_the_page_shows_and_cites_no_price():
    res = price_gate(fx.page_without_sentences())
    assert status(res) == "not_run"


def test_not_run_when_the_page_has_sentences_but_no_price():
    page = fp.labelled_page()
    page["fact_box"], page["study_models"] = [], []
    for sec in page["sections"]:
        sec["table"] = []
    fx.sentence(page, "s3").update(type="framing", fact_ids=[], text="Hier siehst Du die Kosten.")
    assert status(price_gate(page)) == "not_run"


def test_a_page_with_a_price_in_text_only_is_still_checked():
    page = fp.labelled_page()
    page["fact_box"], page["study_models"] = [], []
    for sec in page["sections"]:
        sec["table"] = []
    assert status(price_gate(page)) == "pass"
    page = fx.edit_sentence(page, "s3", text=fp.PLAIN_SENTENCE)
    assert status(price_gate(page)) == "fail"


# ======================= run_gates wiring =======================

def gates_for(page, cfg_kwargs=None, **extra):
    html = fp.render_page(page, fp.price_build_cfg())
    kw = {"build_cfg": fp.price_build_cfg(), "programme_name": fx.PROGRAMME["name"], **(cfg_kwargs or {})}
    kw.update(extra)
    return {g.name: g for g in run_gates(page, html, fp.facts_by_id(), fx.ALLOWED, URLS, fx.SOURCES_CFG,
                                         judge=fx.judge_ok(page), keyword_map=fx.keyword_map_primary(),
                                         **kw)}


def test_run_gates_returns_price_label_from_the_build_config():
    g = gates_for(fp.labelled_page())["price_label"]
    assert g.kind == "gate" and status(g) == "pass"
    assert status(gates_for(fx.edit_sentence(fp.labelled_page(), "s3", text=fp.PLAIN_SENTENCE))["price_label"]) == "fail"


def test_run_gates_prefers_the_explicit_price_label_dict():
    other = {"fields": ["price"], "regular": "Normaler Preis"}
    g = gates_for(fp.labelled_page(), price_label=other)["price_label"]
    assert status(g) == "fail"                      # the page uses "Regulärer Preis pro Monat"


def test_run_gates_explicit_dict_works_without_build_config_entry():
    cfg = fp.price_build_cfg()
    cfg.pop("price_label")
    g = gates_for(fp.labelled_page(), {"build_cfg": cfg}, price_label=fp.PRICE_LABEL_CFG)["price_label"]
    assert status(g) == "pass"


def test_run_gates_not_run_without_any_config():
    cfg = fp.price_build_cfg()
    cfg.pop("price_label")
    g = gates_for(fp.labelled_page(), {"build_cfg": cfg})["price_label"]
    assert status(g) == "not_run"


def test_price_label_is_not_one_of_the_gates_a_good_page_may_skip():
    assert "price_label" not in fx.NOT_APPLICABLE_OK


# ======================= inputs._brief =======================

def test_brief_of_a_regular_price_carries_price_kind():
    from pipeline.build.inputs import _brief
    assert _brief(fp.facts_by_id()["f_price_fern"])["price_kind"] == "regular"


def test_brief_of_a_price_without_evidence_has_price_kind_none():
    from pipeline.build.inputs import _brief
    b = _brief(fx.facts_by_id(fp.doc_without_price_evidence())["f_price_fern"])
    assert "price_kind" in b and b["price_kind"] is None
    b = _brief(fp.promo_fact())
    assert "price_kind" in b and b["price_kind"] is None


def test_brief_of_a_non_price_fact_has_no_price_kind_value():
    from pipeline.build.inputs import _brief
    assert _brief(fx.facts_by_id()["f_deg"]).get("price_kind") is None


def test_brief_still_has_its_old_keys_and_no_value():
    from pipeline.build.inputs import _brief
    b = _brief(fp.facts_by_id()["f_price_fern"])
    assert {"id", "field", "model", "quote", "authority"} <= set(b) and "value" not in b


def test_the_writer_gets_price_kind_per_price_fact(tmp_path):
    runner = FakeRunner()
    good_run(tmp_path, runner)
    seen = {d["id"]: d for d in dicts_with(payload(runner, "writer"), "field", "price")}
    assert seen["f_price_fern"]["price_kind"] == "regular"


# ======================= loop: fact box, tables, study models =======================

def usable(doc):
    return [f for f in doc["facts"] if f["status"] in fx.ALLOWED]


def test_fact_box_gives_regular_price_facts_the_regular_label():
    from pipeline.build.loop import fact_box
    from pipeline.build.inputs import field_labels
    box = fact_box(usable(fp.regular_fact_doc()), fp.price_build_cfg(), field_labels())
    prices = [e for e in box if e["field"] == "price"]
    assert [e["fact_id"] for e in prices] == ["f_price_dual", "f_price_fern"]
    assert {e["label"] for e in prices} == {fp.REGULAR_LABEL}
    assert next(e for e in box if e["field"] == "degree")["label"] == fx.FIELD_LABELS["degree"]


def test_fact_box_leaves_unlabelled_prices_off():
    from pipeline.build.loop import fact_box
    from pipeline.build.inputs import field_labels
    box = fact_box(usable(fp.doc_without_price_evidence()), fp.price_build_cfg(), field_labels())
    assert not [e for e in box if e["field"] == "price"]


def test_fact_box_does_not_let_a_promo_take_the_place_of_the_regular_price():
    from pipeline.build.loop import fact_box
    from pipeline.build.inputs import field_labels
    box = fact_box(usable(fp.doc_with_promo()), fp.price_build_cfg(), field_labels())
    assert [(e["fact_id"], e["value"]) for e in box if e["field"] == "price" and e["model"] == "Fernstudium"] \
        == [("f_price_fern", "359 €")]


def test_assemble_tables_use_the_regular_label_and_skip_unlabelled(tmp_path):
    from pipeline.build.loop import assemble
    prog = fx.PROGRAMME
    cfg = fp.price_build_cfg()
    page = assemble(fp.regular_writer_output(), prog, usable(fp.doc_with_promo()), cfg)
    cost = next(s for s in page["sections"] if s["key"] == "cost")
    assert {(r["fact_id"], r["label"]) for r in cost["table"]} == {
        ("f_price_dual", fp.REGULAR_LABEL), ("f_price_fern", fp.REGULAR_LABEL)}
    page = assemble(fx.good_writer_output(), prog, usable(fp.doc_without_price_evidence()), cfg)
    assert next(s for s in page["sections"] if s["key"] == "cost")["table"] == []


def test_study_models_carry_price_label_from_the_price_entry():
    from pipeline.build.loop import study_models
    box = [fp._entry("f_price_dual", "Duales Studium", "699 €"),
           fp._entry("f_price_fern", "Fernstudium", "359 €"),
           fx.box_entry("duration", "Fernstudium", "36 Monate")]
    by = {m["model"]: m for m in study_models(box)}
    assert by["Fernstudium"]["price_label"] == fp.REGULAR_LABEL
    assert by["Duales Studium"]["price_label"] == fp.REGULAR_LABEL
    assert by["Fernstudium"]["price"] == "359 €"


def test_study_models_price_label_is_null_without_a_price():
    from pipeline.build.loop import study_models
    box = [fx.box_entry("duration", "Fernstudium", "36 Monate")]
    [m] = study_models(box)
    assert "price_label" in m and m["price"] is None and m["price_label"] is None


def test_study_models_keep_their_other_keys():
    from pipeline.build.loop import study_models
    [m] = study_models([fp._entry("f_price_fern", "Fernstudium", "359 €")])
    assert {"model", "family", "duration", "price", "ects", "fact_ids", "gaps"} <= set(m)
    assert m["fact_ids"]["price"] == "f_price_fern"


# ======================= loop: whole build =======================

def test_good_regular_price_build_is_released_with_labels_everywhere(tmp_path):
    result = good_run(tmp_path)
    assert result["status"] == "auto_released", result["report"].get("reason")
    page, rep = result["page"], result["report"]
    assert rep["price_unlabelled"] == []
    assert {e["label"] for e in page["fact_box"] if e["field"] == "price"} == {fp.REGULAR_LABEL}
    cost = next(s for s in page["sections"] if s["key"] == "cost")
    assert cost["table"] and {r["label"] for r in cost["table"]} == {fp.REGULAR_LABEL}
    by = {m["model"]: m for m in page["study_models"]}
    assert by["Fernstudium"]["price_label"] == fp.REGULAR_LABEL and by["Fernstudium"]["price"] == "359 €"
    assert by["Duales Studium"]["price_label"] == fp.REGULAR_LABEL
    assert fp.REGULAR_LABEL in result["html"]
    assert "price_label" in {x["name"] for x in rep["rounds"][-1]["gates"]}
    assert "price_label" not in failed(rep["rounds"][-1])


def test_price_sentence_without_regulaer_blocks_the_release(tmp_path):
    out = fx.good_writer_output()            # fixture says "Regulär" since 2026-12-02: plant it back
    for sec in out["sections"]:
        for s in sec["sentences"]:
            if s["text"] == fp.REGULAR_SENTENCE:
                s["text"] = fp.PLAIN_SENTENCE
    result = run(FakeRunner(), tmp_path=tmp_path, writer=out, max_rounds=1)
    assert "price_label" in failed(result["report"]["rounds"][0])
    assert result["status"] == "exception"


@pytest.mark.parametrize("path", LOOP_PLANTS, ids=lambda p: p.stem)
def test_loop_plants_do_not_leak(path, tmp_path):
    plant = load(path)
    result = run(FakeRunner(), doc=plant["doc"](), tmp_path=tmp_path,
                 writer=fx.good_writer_output(), max_rounds=1)
    assert plant["leaks"](result) == []


@pytest.mark.parametrize("path", LOOP_PLANTS, ids=lambda p: p.stem)
def test_loop_plant_leaks_would_be_noticed(path):
    """The plants' own detector fires on a page that shows the price anyway."""
    plant = load(path)
    naive = {"page": {"fact_box": [{"value": "299 €", "fact_id": "x"}], "sections": [{"table": []}],
                      "study_models": [{"price": "359 €", "price_label": None}], "eyebrow": None},
             "report": {"price_unlabelled": []}}
    assert plant["leaks"](naive)


def test_price_unlabelled_entries_have_fact_value_and_reason(tmp_path):
    plant = load(PLANT_DIR / "loop_unlabelled_price_shown.py")
    result = run(FakeRunner(), doc=plant["doc"](), tmp_path=tmp_path, writer=fx.good_writer_output())
    rows = result["report"]["price_unlabelled"]
    assert {r["fact_id"] for r in rows} == {"f_price_fern", "f_price_dual"}
    assert len(rows) == 2, "one entry per fact, not one per round"
    by = {r["fact_id"]: r for r in rows}
    assert by["f_price_fern"]["value"] == "359 €" and by["f_price_dual"]["value"] == "699 €"
    assert all(isinstance(r["reason"], str) and r["reason"] for r in rows)


def test_unlabelled_prices_are_off_the_page_and_the_html(tmp_path):
    plant = load(PLANT_DIR / "loop_unlabelled_price_shown.py")
    result = run(FakeRunner(), doc=plant["doc"](), tmp_path=tmp_path, writer=fx.good_writer_output(),
                 max_rounds=1)
    assert all(m["price"] is None for m in result["page"]["study_models"])
    assert "699 €" not in result["html"]            # the dual price is only in the box/table


def test_only_the_promo_is_listed_when_the_regular_prices_have_evidence(tmp_path):
    result = run(FakeRunner(), doc=fp.doc_with_promo(), tmp_path=tmp_path,
                 writer=fp.regular_writer_output())
    assert [r["fact_id"] for r in result["report"]["price_unlabelled"]] == [fp.PROMO_ID]
    assert result["report"]["price_unlabelled"][0]["value"] == "299 €"


# ======================= judge payload =======================

def test_judge_payload_of_a_labelled_page_carries_label_and_evidence():
    from pipeline.build.loop import _judge_payload
    items = {i["id"]: i for i in _judge_payload(fp.labelled_page(), fp.facts_by_id(), {})["sentences"]}
    for key in ("box:f_price_fern", "box:f_price_dual", "table:f_price_fern", "table:f_price_dual"):
        assert items[key]["label"] == fp.REGULAR_LABEL, key
        assert items[key]["evidence"]["price_kind"] == "regular", key
    assert items["box:f_price_fern"]["evidence"]["markup"] == "<s>359 €</s>"
    assert items["table:f_price_dual"]["evidence"]["markup"] == "<s>699 €</s>"


def test_judge_payload_shows_the_label_that_is_on_the_page_even_when_it_is_wrong():
    from pipeline.build.loop import _judge_payload
    page = fp.labelled_page()
    page["fact_box"][2]["label"] = fp.OLD_BOX_LABEL
    items = {i["id"]: i for i in _judge_payload(page, fp.facts_by_id(), {})["sentences"]}
    assert items["box:f_price_fern"]["label"] == fp.OLD_BOX_LABEL


def test_judge_payload_of_a_price_without_evidence_has_no_regular_evidence():
    from pipeline.build.loop import _judge_payload
    facts = fp.facts_by_id()
    facts["f_price_fern"].pop("evidence")
    items = {i["id"]: i for i in _judge_payload(fp.labelled_page(), facts, {})["sentences"]}
    ev = items["box:f_price_fern"].get("evidence")
    assert not ev or ev.get("price_kind") is None
    assert "label" in items["box:f_price_fern"]


def test_judge_payload_text_of_copied_values_is_unchanged():
    from pipeline.build.loop import _judge_payload
    items = {i["id"]: i for i in _judge_payload(fp.labelled_page(), fp.facts_by_id(), {})["sentences"]}
    assert items["table:f_price_dual"]["text"].endswith("699 €") and items["table:f_price_dual"]["type"] == "fact"


def test_judge_gets_label_and_evidence_in_a_real_run(tmp_path):
    runner = FakeRunner()
    good_run(tmp_path, runner)
    items = {i["id"]: i for i in payload(runner, "judge")["sentences"]}
    assert items["box:f_price_fern"]["label"] == fp.REGULAR_LABEL
    assert items["table:f_price_fern"]["evidence"]["price_kind"] == "regular"


# ======================= readability on our own prose =======================

def prose_of(page) -> str:
    from pipeline.build.loop import prose_html
    return prose_html(page)


def cfg():
    return {**fx.build_cfg(), **fx.settings()}


def do_score(page, html=None, glossary=fx.CLEAN_GLOSSARY, build_cfg=None):
    html = html or fp.render_page(page, build_cfg)
    return score(fx.judge_ok(page), page, html, load_rules(), glossary, cfg(),
                 keyword_map=fx.keyword_map_primary())


def test_prose_html_is_one_paragraph_per_section_in_page_order():
    page = fx.good_page()
    soup = BeautifulSoup(prose_of(page), "html.parser")
    paras = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    expected = [" ".join(s["text"] for s in sec["sentences"]) for sec in page["sections"] if sec["sentences"]]
    assert paras == expected and len(paras) == 7


def test_prose_html_holds_only_our_sentences():
    page = fp.hard_box_page(fx.good_page_with_fact_box())
    text = BeautifulSoup(prose_of(page), "html.parser").get_text(" ")
    for copied in ("699 €", fp.HARD_WORDS.split()[0], fp.REGULAR_LABEL, fp.OLD_TABLE_LABEL,
                   fx.FAQ_HEADING, "Kurz und knapp", page["cta"]["label"], page["sections"][2]["heading"] or "zzz"):
        assert copied not in text, copied
    assert "Du kannst mit Abitur oder Fachabitur starten." in text


def test_prose_html_has_no_empty_paragraphs_and_skips_empty_sections():
    page = fx.good_page()
    page["sections"][1]["sentences"] = []
    paras = BeautifulSoup(prose_of(page), "html.parser").find_all("p")
    assert len(paras) == 6 and all(p.get_text(strip=True) for p in paras)


def test_prose_html_includes_faq_answers():
    page = fx.edit_sentence(fx.good_page_faq(), "s8", text="Ohne Abitur geht es mit Berufserfahrung.")
    assert "Ohne Abitur geht es mit Berufserfahrung." in BeautifulSoup(prose_of(page), "html.parser").get_text(" ")
    assert "Häufige Fragen" not in prose_of(page)
    assert fx.FAQ_Q_ADMISSION not in prose_of(page)         # questions are headings, not prose


def test_prose_html_of_a_page_without_sentences_is_empty_of_text():
    assert BeautifulSoup(prose_of(fx.page_without_sentences()), "html.parser").get_text(strip=True) == ""


@pytest.mark.parametrize("path", [p for p in READ_PLANTS if p.stem == "readability_hard_box_easy_sentences"],
                         ids=lambda p: p.stem)
def test_hard_fact_box_with_easy_sentences_scores_on_the_sentences(path):
    page = load(path)["page"]()
    html = fp.render_page(page)
    rules = load_rules()
    page_score = check_readability(html, rules).score
    prose_score = check_readability(prose_of(page), rules).score
    assert prose_score > page_score + 30, (prose_score, page_score)
    s = do_score(page, html)
    assert "readability" not in s["not_run"]
    assert s["parts"]["readability"] == pytest.approx(prose_score / 100, abs=0.001)
    assert s["parts"]["readability"] > (page_score or 0) / 100 + 0.3


def test_score_total_rises_when_only_the_copied_wording_is_hard():
    easy = do_score(fp.easy_page())
    hard_box = do_score(fp.hard_box_page(fp.easy_page()))
    assert hard_box["parts"]["readability"] == pytest.approx(easy["parts"]["readability"], abs=0.001)
    assert hard_box["quality"] == pytest.approx(easy["quality"], abs=0.2)


@pytest.mark.parametrize("path", [p for p in READ_PLANTS if p.stem == "readability_hard_sentences"],
                         ids=lambda p: p.stem)
def test_hard_sentences_still_score_low(path):
    page = load(path)["page"]()
    target = load_rules()["readability"]["target_min"]
    assert check_readability(prose_of(page), load_rules()).score < target
    s = do_score(page)
    assert s["parts"]["readability"] < 0.2
    assert s["parts"]["readability"] < do_score(fp.easy_page())["parts"]["readability"]


@pytest.mark.parametrize("path", [p for p in READ_PLANTS if p.stem == "readability_no_sentences"],
                         ids=lambda p: p.stem)
def test_no_sentences_means_readability_not_run(path):
    page = load(path)["page"]()
    html = fp.render_page(page)
    assert fp.count_words(BeautifulSoup(html, "html.parser").get_text(" ")) > 10      # the box has text
    s = do_score(page, html)
    assert "readability" in s["not_run"]
    assert s["parts"]["readability"] == 0.0


def test_faq_answers_count_in_the_readability_score():
    easy = fx.good_page_faq()
    hard = copy.deepcopy(easy)
    for sid in ("s8", "s9"):
        fx.sentence(hard, sid).update(text=fp.HARD_SENTENCE, type="framing", fact_ids=[])
        fx.sentence(easy, sid).update(text="Du kannst jetzt starten.", type="framing", fact_ids=[])
    faq_cfg = fx.faq_build_cfg()
    s_easy = do_score(easy, fp.render_page(easy, faq_cfg))
    s_hard = do_score(hard, fp.render_page(hard, faq_cfg))
    assert s_hard["parts"]["readability"] < s_easy["parts"]["readability"] - 0.05


def test_the_readability_part_is_the_prose_score_for_the_known_good_page():
    page = fx.good_page()
    s = do_score(page)
    prose = check_readability(prose_of(page), load_rules()).score
    assert s["parts"]["readability"] == pytest.approx(round(prose / 100, 3), abs=0.001)


# ----- the round report and the reviser -----

def test_round_report_has_the_readability_block(tmp_path):
    result = good_run(tmp_path)
    r = result["report"]["rounds"][0]["readability"]
    assert set(r) == {"prose_score", "prose_score_all_words", "page_score", "prose_words",
                      "copied_words"}      # both numbers: fixed terms out / in (2026-12-03)
    from pipeline.build.inputs import usable_facts
    from pipeline.checks.text import fixed_terms, load_glossary
    rules = {**load_rules(), "fixed_terms": fixed_terms(
        fx.PROGRAMME["name"], usable_facts(fp.regular_fact_doc(), fx.ALLOWED), load_glossary())}
    assert r["page_score"] == pytest.approx(check_readability(result["html"], rules).score, abs=0.05)
    assert r["prose_score"] == pytest.approx(check_readability(prose_of(result["page"]), rules).score, abs=0.05)
    assert r["prose_score_all_words"] == pytest.approx(
        check_readability(prose_of(result["page"]), load_rules()).score, abs=0.05)
    assert r["prose_score"] == pytest.approx(
        100 * result["report"]["rounds"][0]["score"]["parts"]["readability"], abs=0.1)
    text = BeautifulSoup(prose_of(result["page"]), "html.parser").get_text(" ")
    assert fp.count_words(text) <= r["prose_words"] <= len(text.split())
    assert isinstance(r["copied_words"], int) and r["copied_words"] > 0


def test_round_report_page_score_stays_the_old_whole_page_value(tmp_path):
    result = good_run(tmp_path)
    r = result["report"]["rounds"][0]["readability"]
    assert r["page_score"] != r["prose_score"]          # the box and tables are harder than the prose


def test_round_report_marks_no_prose_as_missing(tmp_path):
    out = fx.good_writer_output()
    for sec in out["sections"]:
        sec["sentences"] = []
    result = run(FakeRunner(), tmp_path=tmp_path, writer=out, max_rounds=1)
    r = result["report"]["rounds"][0]
    assert "readability" in r["not_run"]
    assert r["readability"]["prose_words"] == 0 and r["readability"]["prose_score"] is None


def test_hardest_paragraphs_come_from_the_prose_html(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = run(runner, tmp_path=tmp_path, writer=BAD_NUMBER, max_rounds=2)
    rev = payload(runner, "reviser")["failures"]["readability"]
    prose = prose_of(result["page"])            # round 1 and 2 pages are the same text
    from pipeline.build.inputs import usable_facts
    from pipeline.checks.text import fixed_terms, load_glossary
    doc = fp.regular_fact_doc()
    fixed = fixed_terms(fx.PROGRAMME["name"], usable_facts(doc, fx.ALLOWED), load_glossary())
    want = sorted((p for p in paragraph_readability(prose, {**load_rules(), "fixed_terms": fixed})
                   if p["score"] is not None),
                  key=lambda p: p["score"])[:3]
    assert [p["text"] for p in rev["hardest"]] == [p["text"] for p in want]
    assert rev["hardest"]
    prose_text = BeautifulSoup(prose, "html.parser").get_text(" ")
    assert all(p["text"] in prose_text for p in rev["hardest"])


def test_the_reviser_is_told_the_prose_score_not_the_page_score(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = run(runner, tmp_path=tmp_path, writer=BAD_NUMBER, max_rounds=2)
    rev = payload(runner, "reviser")["failures"]["readability"]
    r = result["report"]["rounds"][0]["readability"]
    assert rev["score"] == pytest.approx(r["prose_score"], abs=0.1)


# ---------- code-reviewer findings (2026-12-02) ----------

def test_a_regulaer_sentence_citing_a_promo_fact_fails():
    # PLANTS: "Regulär kostet …" citing the promo fact (no price_kind regular). Must fail.
    from pipeline.build.gates import check_price_label
    page = fp.labelled_page()
    s = fx.sentence(page, "s3")
    s.update(text="Regulär kostet das Fernstudium 299 € im Monat.", fact_ids=[fp.PROMO_ID])
    r = check_price_label(page, fp.facts_with_promo(), fp.PRICE_LABEL_CFG)
    assert status(r) == "fail" and any(fp.PROMO_ID in i for i in r.issues)


def test_a_study_model_price_from_a_non_regular_fact_fails():
    from pipeline.build.gates import check_price_label
    page = fp.labelled_page()
    page["study_models"][1]["fact_ids"]["price"] = fp.PROMO_ID
    r = check_price_label(page, fp.facts_with_promo(), fp.PRICE_LABEL_CFG)
    assert status(r) == "fail"


def test_the_writer_never_gets_a_non_regular_price_fact(tmp_path):
    runner = FakeRunner(writer_outputs=[fp.regular_writer_output()])
    run(runner, doc=fp.doc_with_promo(), tmp_path=tmp_path)
    user = next(c for c in runner.calls if c["role"] == "writer")["user"]
    assert fp.PROMO_ID not in user and "f_price_fern" in user


# ===== real run 2026-12-02 (Psychologie): a sentence citing the price fact without an amount =====

def test_a_price_sentence_without_an_amount_needs_no_regulaer():
    """'Der Preis hängt vom gewählten Zeitmodell ab.' shows no price, so it labels nothing."""
    page = fx.edit_sentence(fp.labelled_page(), "s3",
                            text="Der Preis hängt vom gewählten Zeitmodell ab.")
    assert status(price_gate(page)) == "pass"


@pytest.mark.parametrize("text", ["Das Fernstudium kostet 359 € im Monat.",
                                  "Ab 249 Euro im Monat zahlst Du.",
                                  "Das Studium kostet ein paar hundert Euro."])
def test_a_price_sentence_with_an_amount_still_needs_regulaer(text):
    page = fx.edit_sentence(fp.labelled_page(), "s3", text=text)
    assert status(price_gate(page)) == "fail"

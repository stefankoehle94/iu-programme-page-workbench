"""Outside-world facts in the text + study models for the template
(docs/superpowers/specs/2026-12-02-page-build-design.md, last two sections).
Offline, no models. Tests first: the code is written after these.

Contracts assumed where the spec leaves room (listed in the report that came with these tests):
  check_external_framing(page, facts_by_id, cfg)   cfg = the external_framing dict
      {fields, require_any, forbid}; name "external_framing", kind "gate"
  run_gates(..., external_framing=<that dict>)      returns that gate (always, not_run without cfg)
  matching: case-insensitive; a phrase starts at a word start (so "Typische" holds "typisch",
      "Absolventen" holds "Absolvent", "Studium" does not hold "IU")
  an external fact = fact["authority"] == "external"; no authority key = not external
  study_models(fact_box, model_gaps=None) in pipeline/build/loop.py returns the per-model list (a tuple whose first
      item is the list is accepted too); build_page sets page["study_models"] and, when the fact
      box has entries with field study_models, page["eyebrow"] = {"text": values joined " / ",
      "fact_ids": [...]} in fact-box order, after the unsupported values are dropped; no such
      entry = no "eyebrow" key (spec change from Design system, 2026-12-02: hero_eyebrow is gone)
  _brief(fact)["authority"]
  entries have "gaps": the fields of fact_doc["model_gaps"] rows (list of {field, model, label,
      reason}, IU · 2 branch c428538) whose model equals the entry's model; [] when absent
Planted errors: tests/planted_errors/build_external/*.py
  gate plants define CHECK and result(tmp_path) -> CheckResult
  loop_* plants define CHECK and writer_output()
  study_models_* plants define CHECK, leaks(...) (what a wrong builder gets wrong) and a NAIVE_* value
"""
import copy
import json
import re
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build.gates import run_gates, status
from pipeline.build.loop import build_page, study_models
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, M, failed

ROOT = fx.ROOT
PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_external"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
LOOP_PLANTS = [p for p in PLANTS if p.name.startswith("loop_")]
MODEL_PLANTS = [p for p in PLANTS if p.name.startswith("study_models_")]
NOT_RUN_PLANTS = [p for p in PLANTS if p.name == "no_external_sentence.py"]
GATE_PLANTS = [p for p in PLANTS if p not in LOOP_PLANTS + MODEL_PLANTS + NOT_RUN_PLANTS]


def load(path):
    return runpy.run_path(str(path))


def ext(page, facts=None, **cfg):
    from pipeline.build.gates import check_external_framing
    return check_external_framing(page, facts or fx.facts_with_external(), fx.external_cfg(**cfg))


def ext_page(text, **kw):
    return fx.page_with_career_sentence(text, **kw)


# ---------- planted files ----------

def test_the_plant_files_exist_and_are_documented():
    assert len(GATE_PLANTS) >= 11 and LOOP_PLANTS and MODEL_PLANTS and NOT_RUN_PLANTS
    for p in PLANTS:
        lines = p.read_text(encoding="utf-8").splitlines()
        assert lines[0].startswith("# PLANTS:"), p.name
        assert "Must" in lines[1] and lines[1].startswith("# "), p.name


@pytest.mark.parametrize("plant", GATE_PLANTS, ids=lambda p: p.stem)
def test_planted_framing_errors_fail_the_gate(plant, tmp_path):
    ns = load(plant)
    r = ns["result"](tmp_path)
    assert r.name == ns["CHECK"] == "external_framing" and r.kind == "gate"
    assert status(r) == "fail" and r.passed is False
    assert r.issues and any(re.search(r"\bs(6|8)\b", i) for i in r.issues), r.issues


@pytest.mark.parametrize("plant", NOT_RUN_PLANTS, ids=lambda p: p.stem)
def test_nothing_to_check_is_not_run_never_pass(plant, tmp_path):
    r = load(plant)["result"](tmp_path)
    assert r.name == "external_framing" and r.kind == "gate"
    assert status(r) == "not_run" and r.passed is False
    assert r.issues[0].startswith("not run:")


# ---------- 1. external_framing: known-good ----------

def test_known_good_sentence_passes():
    r = ext(ext_page(fx.GOOD_EXTERNAL_SENTENCE))
    assert r.name == "external_framing" and r.kind == "gate"
    assert status(r) == "pass" and r.passed is True and not r.issues


def test_known_good_faq_answer_passes():
    r = ext(fx.page_with_faq_answer(fx.GOOD_EXTERNAL_SENTENCE))
    assert status(r) == "pass"


def test_good_page_without_external_facts_is_not_run():
    # f_career has no authority key: nothing is external
    assert status(ext(fx.good_page())) == "not_run"


def test_iu_authority_career_sentence_is_not_checked():
    facts = fx.facts_by_id()
    facts["f_career"]["authority"] = "iu"
    bad = fx.edit_sentence(fx.good_page(), "s6", text="Nach dem Studium wirst Du Absolvent bei IU.")
    r = ext(bad, facts)
    assert status(r) == "not_run"            # not checked, and not a pass either


def test_iu_sentence_next_to_a_good_external_one_does_not_fail():
    facts = fx.facts_with_external()
    facts["f_career"]["authority"] = "iu"
    page = fx.page_with_faq_answer(fx.GOOD_EXTERNAL_SENTENCE)       # s8 external, good
    page = fx.edit_sentence(page, "s6", text="Nach dem Studium wirst Du Absolvent bei IU.")
    assert status(ext(page, facts)) == "pass"


def test_framing_sentences_are_not_checked():
    page = ext_page(fx.GOOD_EXTERNAL_SENTENCE)
    page = fx.edit_sentence(page, "s7", text="Nach dem Studium geht es bei IU weiter.")   # next_step, framing
    assert status(ext(page)) == "pass"


def test_only_the_bad_sentence_is_named():
    page = fx.page_with_faq_answer("Nach dem Studium arbeitest Du in Beratung.")           # s8 bad
    page = fx.edit_sentence(page, "s6", text=fx.GOOD_EXTERNAL_SENTENCE, fact_ids=[fx.EXT_FACT_ID])
    r = ext(page)
    assert status(r) == "fail"
    assert all("s8" in i for i in r.issues) and not any(re.search(r"\bs6\b", i) for i in r.issues)


# ---------- case-insensitive, word starts ----------

@pytest.mark.parametrize("text", [
    "TYPISCHE Arbeitsfelder sind Beratung und Betreuung.",
    "typische Arbeitsfelder sind Beratung und Betreuung.",
])
def test_require_any_is_case_insensitive(text):
    assert status(ext(ext_page(text))) == "pass"


@pytest.mark.parametrize("text", [
    "Typische Arbeitsfelder bei iu sind Beratung und Betreuung.",
    "Typische Arbeitsfelder: NACH DEM STUDIUM Beratung und Betreuung.",
    "Typische Arbeitsfelder? DANACH Beratung und Betreuung.",
    "Typische Arbeitsfelder: DU WIRST beraten.",
    "Typisch für IU-Absolventen: Beratung und Betreuung.",
])
def test_forbid_is_case_insensitive(text):
    assert status(ext(ext_page(text))) == "fail"


@pytest.mark.parametrize("text", [
    "Typische Arbeitsfelder im Studium sind Beratung und Betreuung.",      # "Studium" holds "iu"
    "Typische Arbeitsfelder im Medium Beratung sind Beratung und Betreuung.",
    "Typische Arbeitsfelder sind Beratung und Betreuung, auch in Triumph-Projekten.",
    "Typische Arbeitsfelder sind Beratung. Nach dem Examen folgt Betreuung.",   # not the phrase
])
def test_a_forbidden_word_inside_another_word_does_not_count(text):
    assert status(ext(ext_page(text))) == "pass"


def test_phrase_needs_the_whole_phrase():
    assert status(ext(ext_page("Typische Arbeitsfelder sind Beratung nach dem Examen."))) == "pass"
    assert status(ext(ext_page("Typische Arbeitsfelder sind Beratung nach dem Studium."))) == "fail"


def test_absolventinnen_hits_the_configured_absolvent():
    # Pinned reading (spec: "matches whole words or phrases", but "Typische" must hold "typisch"):
    # a phrase matches from a word start. If the code matches whole words only, this fails and
    # the config must list the plural forms; see the report.
    r = ext(ext_page("Typische Arbeitsfelder für Absolventinnen sind Beratung und Betreuung."))
    assert status(r) == "fail"


def test_absolventen_in_the_forbid_list_catches_the_plural():
    cfg = {"forbid": ["Absolventen"]}
    assert status(ext(ext_page("Typisch für Absolventen sind Beratung und Betreuung."), **cfg)) == "fail"


# ---------- config lists change the outcome ----------

def test_forbid_list_changes_the_outcome():
    text = "Typische Arbeitsfelder bei IU sind Beratung und Betreuung."
    assert status(ext(ext_page(text))) == "fail"
    assert status(ext(ext_page(text), forbid=[])) == "pass"
    assert status(ext(ext_page(fx.GOOD_EXTERNAL_SENTENCE), forbid=["Beratung"])) == "fail"


def test_require_any_list_changes_the_outcome():
    assert status(ext(ext_page(fx.GOOD_EXTERNAL_SENTENCE), require_any=["häufig"])) == "fail"
    assert status(ext(ext_page("Häufig sind Beratung und Betreuung."), require_any=["häufig"])) == "pass"
    # any one of the words is enough
    assert status(ext(ext_page(fx.GOOD_EXTERNAL_SENTENCE), require_any=["häufig", "typisch"])) == "pass"


def test_fields_list_changes_the_outcome():
    page = ext_page("Sozialarbeiter*innen arbeiten in Beratung.")
    assert status(ext(page)) == "fail"
    assert status(ext(page, fields=["next_degree"])) == "not_run"      # field not listed
    assert status(ext(page, fields=["public_funding"])) == "not_run"
    assert status(ext(page, fields=[])) == "not_run"
    facts = fx.facts_with_external(field="next_degree")                # external, other field
    assert status(ext(ext_page("Sozialarbeiter*innen arbeiten in Beratung."), facts)) == "not_run"
    assert status(ext(ext_page("Sozialarbeiter*innen arbeiten in Beratung."), facts,
                      fields=["career_fields", "next_degree"])) == "fail"


def test_external_fact_in_an_unlisted_field_is_not_checked():
    facts = fx.facts_with_external(field="next_degree")
    assert status(ext(ext_page("Nach dem Studium zahlt der Staat."), facts)) == "not_run"


def test_public_funding_is_a_listed_field():
    assert "public_funding" in fx.EXTERNAL_FRAMING_CFG["fields"]
    facts = fx.facts_with_external(field="public_funding")
    good = "Typisch sind BAföG und Studienkredite als staatliche Förderung."
    assert status(ext(ext_page(good), facts)) == "pass"
    assert status(ext(ext_page("Du bekommst BAföG."), facts)) == "fail"           # no "typisch"
    assert status(ext(ext_page("Typisch: Du wirst BAföG erhalten."), facts)) == "fail"


# ---------- run_gates ----------

def gates(page, **kw):
    html = fx.render_with_sources()
    return {g.name: g for g in run_gates(page, html, fx.facts_with_external(), fx.ALLOWED,
                                         {**{s: m["url"] for s, m in fx.SOURCE_META.items()},
                                          fx.EXT_SRC: fx.EXT_URL},
                                         fx.sources_cfg_with_external(),
                                         rules=None, glossary=fx.CLEAN_GLOSSARY, **kw)}


def test_run_gates_returns_the_external_framing_gate():
    g = gates(ext_page(fx.GOOD_EXTERNAL_SENTENCE), external_framing=fx.external_cfg())
    assert g["external_framing"].kind == "gate" and status(g["external_framing"]) == "pass"
    bad = gates(ext_page("Nach dem Studium bei IU."), external_framing=fx.external_cfg())
    assert status(bad["external_framing"]) == "fail"


def test_run_gates_without_config_never_passes_the_gate():
    g = gates(ext_page("Nach dem Studium bei IU."))
    assert "external_framing" in g and status(g["external_framing"]) != "pass"


# ---------- config + prompts ----------

def test_config_has_the_external_framing_section():
    cfg = fx.real_build_cfg()["external_framing"]
    want = fx.EXTERNAL_FRAMING_CFG
    # fields may grow (next_degree, 2026-12-02); the spec's fields stay in
    assert set(cfg["fields"]) >= set(want["fields"]) and cfg["forbid"] == want["forbid"]
    # require_any per field since the code review (2026-12-02); careers still need "typisch"
    assert set(cfg["require_any"]) == set(cfg["fields"])
    assert "typisch" in cfg["require_any"]["career_fields"]


def test_external_framing_is_not_a_required_check():
    assert "external_framing" not in fx.real_build_cfg()["required_checks"]


def prompt(name):
    return (ROOT / "prompts" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["writer.md", "judge.md"])
def test_prompt_is_version_5_and_states_the_outside_world_rule(name):
    text = prompt(name)
    # version 5 brought the rule; later versions (6: regular price) must keep it
    m = re.search(r"^Version: (\d+)\b", text, re.M)
    assert m and int(m.group(1)) >= 5, text.splitlines()[2]
    low = text.lower()
    assert "authority" in low and "external" in low
    assert "typisch" in low or "typical" in low


def test_judge_prompt_names_the_reason_for_the_partly_verdict():
    assert "outside-world fact stated as an IU outcome" in prompt("judge.md")
    assert "partly" in prompt("judge.md")


def test_brief_carries_authority():
    from pipeline.build.inputs import _brief, writer_input
    for authority in ("external", "iu"):
        f = fx.external_fact(authority=authority)
        assert _brief(f)["authority"] == authority
    # and it reaches the writer's input, per fact
    usable = [fx.external_fact(), {**fx.external_fact("f_iu", "degree", "iu"), "authority": "iu"}]
    given = writer_input(fx.PROGRAMME, usable, [{"key": "career", "heading": "x", "fields": ["career_fields", "degree"]}])
    briefs = {b["id"]: b for s in given["sections"] for b in s["facts"]}
    assert briefs[fx.EXT_FACT_ID]["authority"] == "external" and briefs["f_iu"]["authority"] == "iu"


# ---------- 2. loop: a failing external_framing blocks the release ----------

def run_ext(runner, doc=None, tmp_path=None, **settings):
    urls = fx.make_sources_with_external(tmp_path)
    return build_page(fx.PROGRAMME, doc or fx.doc_with_external(), runner,
                      settings=fx.settings(**settings), build_cfg=fx.build_cfg(), models=M,
                      source_urls=urls, sources_cfg=fx.sources_cfg_with_external(),
                      keyword_map=fx.keyword_map_primary())


def gate_status(round_, name):
    return next((g["status"] for g in round_["gates"] if g["name"] == name), "missing")


GOOD_EXT_OUT = fx.writer_output_with_career(fx.GOOD_EXTERNAL_SENTENCE)


def test_good_external_sentence_releases(tmp_path):
    res = run_ext(FakeRunner(writer_outputs=[GOOD_EXT_OUT]), tmp_path=tmp_path)
    assert res["status"] == "auto_released", res["report"].get("reason")
    assert gate_status(res["report"]["rounds"][0], "external_framing") == "pass"


def test_a_page_without_career_sentences_is_not_blocked_by_the_gate(tmp_path):
    res = run_ext(FakeRunner(), tmp_path=tmp_path)
    assert res["status"] == "auto_released", res["report"].get("reason")
    assert gate_status(res["report"]["rounds"][0], "external_framing") == "not_run"


@pytest.mark.parametrize("plant", LOOP_PLANTS, ids=lambda p: p.stem)
def test_planted_outcome_framing_blocks_the_release(plant, tmp_path):
    ns = load(plant)
    runner = FakeRunner(writer_outputs=[ns["writer_output"]()], reviser_outputs=[ns["writer_output"]()])
    res = run_ext(runner, tmp_path=tmp_path)
    assert res["status"] == "exception"
    rounds = res["report"]["rounds"]
    assert len(rounds) > 1                                 # the reviser got its chances
    assert all("external_framing" in failed(r) for r in rounds)
    assert "external_framing" in res["report"]["reason"] or "external_framing" in json.dumps(
        res["report"]["decision"])


def test_the_reviser_gets_the_failed_gate_and_can_fix_it(tmp_path):
    bad = load(PLANT_DIR / "loop_outcome_framing.py")["writer_output"]()
    runner = FakeRunner(writer_outputs=[bad], reviser_outputs=[GOOD_EXT_OUT])
    res = run_ext(runner, tmp_path=tmp_path)
    assert failed(res["report"]["rounds"][0]) == {"external_framing"}
    assert runner.count("reviser") == 1
    reviser_in = next(c for c in runner.calls if c["role"] == "reviser")["user"]
    assert "external_framing" in reviser_in
    assert res["status"] == "auto_released" and res["report"]["passed_round"] == 2


# ---------- 3. study_models ----------

def sm(box, model_gaps=None):
    from pipeline.build.loop import study_models
    res = study_models(box) if model_gaps is None else study_models(box, model_gaps)
    return res[0] if isinstance(res, tuple) else res


def by_model(models):
    return {m["model"]: m for m in models}


ENTRY_KEYS = {"model", "family", "duration", "price", "ects", "fact_ids", "gaps", "price_label"}


def test_empty_box_gives_nothing():
    assert sm([]) == []


def test_box_without_any_model_gives_nothing():
    assert sm([fx.box_entry("degree", None, "B.A.")]) == []


def test_grouping_nulls_and_fact_ids():
    box = copy.deepcopy(fx.good_fact_box())
    models = sm(box)
    assert [m["model"] for m in models] == ["Duales Studium", "Fernstudium"]
    for m in models:
        assert set(m) == ENTRY_KEYS
    dual, fern = models
    assert dual["price"] == "699 €" and dual["duration"] is None and dual["ects"] is None
    assert dual["fact_ids"]["price"] == "f_price_dual"
    assert not dual["fact_ids"].get("duration") and not dual["fact_ids"].get("ects")
    assert (fern["duration"], fern["price"], fern["ects"]) == ("36, 48 oder 72 Monate", "359 €", "180 ECTS")
    assert fern["fact_ids"] == {"duration": "f_dur", "price": "f_price_fern", "ects": "f_ects_fern"}
    assert dual["family"] == "Duales Studium" and fern["family"] == "Fernstudium"


def test_sorted_by_model_whatever_the_box_order():
    box = [fx.box_entry("price", m, "1 €") for m in ("Fernstudium Vollzeit", "Duales Studium", "Fernstudium")]
    assert [m["model"] for m in sm(box)] == ["Duales Studium", "Fernstudium", "Fernstudium Vollzeit"]


def test_one_entry_per_model_across_fields():
    box = [fx.box_entry(f, "Fernstudium", "x") for f in ("duration", "price", "ects")]
    assert len(sm(box)) == 1


def test_study_models_does_not_change_the_fact_box():
    box = copy.deepcopy(fx.good_fact_box())
    before = copy.deepcopy(box)
    sm(box)
    assert box == before


def test_family_rule():
    names = ["Fernstudium", "Fernstudium Teilzeit", "Fernstudium Teilzeit I", "Fernstudium Vollzeit"]
    models = by_model(sm([fx.box_entry("price", m, "1 €") for m in names]))
    assert models["Fernstudium"]["family"] == "Fernstudium"
    assert models["Fernstudium Vollzeit"]["family"] == "Fernstudium"
    assert models["Fernstudium Teilzeit"]["family"] == "Fernstudium"
    assert models["Fernstudium Teilzeit I"]["family"] == "Fernstudium Teilzeit"     # the longest one


def test_family_is_the_model_itself_without_a_parent_in_the_list():
    box = [fx.box_entry("price", m, "1 €") for m in ("Fernstudium Vollzeit", "Fernstudium Teilzeit I")]
    models = by_model(sm(box))
    assert models["Fernstudium Vollzeit"]["family"] == "Fernstudium Vollzeit"
    assert models["Fernstudium Teilzeit I"]["family"] == "Fernstudium Teilzeit I"


@pytest.mark.parametrize("plant", MODEL_PLANTS[:0] + [p for p in MODEL_PLANTS if "family" in p.name],
                         ids=lambda p: p.stem)
def test_family_prefix_trap(plant):
    ns = load(plant)
    assert ns["leaks"](ns["NAIVE_MODELS"])                  # the plant can fire
    assert ns["leaks"](sm(ns["fact_box"]())) == []


REAL = ROOT / "tests/fixtures/real/data/facts/soziale-arbeit.json"   # frozen copy


def real_box():
    facts = json.loads(REAL.read_text(encoding="utf-8"))["facts"]
    return [fx.box_entry(f["field"], f["model"], f["value"], f["id"]) for f in facts
            if f["field"] in ("duration", "price", "ects") and f.get("model")
            and f["status"] in fx.ALLOWED], facts


def test_real_data_families_and_no_promo_price():
    box, facts = real_box()
    models = sm(box)
    got = by_model(models)
    assert got["Fernstudium Vollzeit"]["family"] == "Fernstudium"
    assert got["Fernstudium Teilzeit I"]["family"] == "Fernstudium"
    assert got["Duales myStudium"]["family"] == "Duales myStudium"       # "Duales Studium" is no prefix
    assert [m["model"] for m in models] == sorted(got)
    out = json.dumps(models, ensure_ascii=False)
    for f in facts:
        promo = re.search(r"promo price \((\d+)", f.get("note") or "")
        if promo:
            assert promo.group(1) not in out, f["id"]
    assert got["Fernstudium Vollzeit"]["price"] == "399 € mtl."


# ---- through build_page: values come only from the fact box after the drops ----

def run_models(tmp_path, doc=None, verdicts=None, writer_outputs=None):
    runner = FakeRunner(verdicts=[verdicts] if verdicts else None, writer_outputs=writer_outputs)
    src = fx.make_sources(tmp_path)
    return build_page(fx.PROGRAMME, doc or fx.facts_with_ects_doc(), runner,
                      settings=fx.settings(), build_cfg=fx.build_cfg(), models=M, source_urls=src,
                      sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary())


def test_page_has_study_models_from_the_fact_box(tmp_path):
    page = run_models(tmp_path)["page"]
    assert page["fact_box"] == fx.good_fact_box()                      # order and content unchanged
    assert page["study_models"] == sm(copy.deepcopy(page["fact_box"]))
    assert [m["model"] for m in page["study_models"]] == ["Duales Studium", "Fernstudium"]
    assert "hero_eyebrow" not in page


def test_no_study_models_entry_means_no_eyebrow_key(tmp_path):
    page = run_models(tmp_path)["page"]          # the fact box has no field study_models
    assert "eyebrow" not in page


def eyebrow_doc():
    doc = fx.facts_with_ects_doc()
    doc["facts"] += [
        fx._fact("f_sm_fern", "study_models", "Fernstudium", "Du kannst im Fernstudium studieren.",
                 "approved", "Fernstudium"),
        fx._fact("f_sm_dual", "study_models", "Duales Studium", "Du kannst dual studieren.",
                 "approved", "Duales Studium")]
    for f in doc["facts"][-2:]:
        f["proposed_by"] = "rule:model_page"        # IU · 2's model-page rule (config eyebrow)
    return doc


def test_eyebrow_is_built_from_study_models_entries_in_fact_box_order(tmp_path):
    page = run_models(tmp_path, doc=eyebrow_doc())["page"]
    entries = [e for e in page["fact_box"] if e["field"] == "study_models"]
    assert len(entries) == 2
    assert page["eyebrow"] == {"text": " / ".join(e["value"] for e in entries),
                               "fact_ids": [e["fact_id"] for e in entries]}
    assert set(page["eyebrow"]) == {"text", "fact_ids"}
    assert page["eyebrow"]["text"] == "Duales Studium / Fernstudium"


def test_eyebrow_drops_a_rejected_value_and_vanishes_when_none_is_left(tmp_path):
    page = run_models(tmp_path, doc=eyebrow_doc(), verdicts={"box:f_sm_dual": "unsupported"})["page"]
    assert page["eyebrow"] == {"text": "Fernstudium", "fact_ids": ["f_sm_fern"]}
    page = run_models(tmp_path, doc=eyebrow_doc(),
                      verdicts={"box:f_sm_dual": "unsupported", "box:f_sm_fern": "unsupported"})["page"]
    assert "eyebrow" not in page


def test_study_models_do_not_add_judge_items(tmp_path):
    runner = FakeRunner()
    src = fx.make_sources(tmp_path)
    build_page(fx.PROGRAMME, fx.facts_with_ects_doc(), runner, settings=fx.settings(),
               build_cfg=fx.build_cfg(), models=M, source_urls=src, sources_cfg=fx.SOURCES_CFG,
               keyword_map=fx.keyword_map_primary())
    judge_in = json.loads(next(c for c in runner.calls if c["role"] == "judge")["user"])
    ids = [i["id"] for i in judge_in["sentences"]]
    assert not [i for i in ids if i.startswith(("study", "hero", "eyebrow"))]
    assert sorted(i for i in ids if i.startswith("box:")) == sorted(
        f"box:{e['fact_id']}" for e in fx.good_fact_box())


@pytest.mark.parametrize("plant", [p for p in MODEL_PLANTS if "rejected" in p.name], ids=lambda p: p.stem)
def test_a_value_the_judge_rejects_is_not_in_study_models(plant, tmp_path):
    ns = load(plant)
    assert ns["leaks"](ns["NAIVE_PAGE"])
    page = run_models(tmp_path, verdicts=ns["REJECTED"])["page"]
    assert ns["leaks"](page) == []
    assert not any(e["fact_id"] == "f_price_fern" for e in page["fact_box"])      # dropped there too
    fern = by_model(page["study_models"])["Fernstudium"]
    assert fern["duration"] == "36, 48 oder 72 Monate"                            # the rest stays


def test_a_model_whose_every_value_is_rejected_may_leave_with_its_values(tmp_path):
    verdicts = {"box:f_price_dual": "unsupported"}
    page = run_models(tmp_path, verdicts=verdicts)["page"]
    dual = by_model(page["study_models"]).get("Duales Studium")
    assert dual is None or dual["price"] is None                      # never the rejected value
    assert "699 €" not in json.dumps([page["study_models"], page.get("eyebrow")], ensure_ascii=False)


@pytest.mark.parametrize("plant", [p for p in MODEL_PLANTS if "promo" in p.name], ids=lambda p: p.stem)
def test_promo_note_never_reaches_page_json(plant, tmp_path):
    ns = load(plant)
    assert ns["leaks"](ns["NAIVE_PAGE"])
    page = run_models(tmp_path, doc=ns["doc"]())["page"]
    assert ns["leaks"](page) == []
    assert by_model(page["study_models"])["Fernstudium"]["price"] == "359 €"
    assert "299" not in json.dumps(page["fact_box"], ensure_ascii=False)


def test_no_study_model_means_empty_list_and_no_eyebrow(tmp_path):
    doc = fx.fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f.get("model") is None]
    out = fx.good_writer_output()
    keep = {"hero", "admission", "recognition", "next_step"}
    out["sections"] = [s for s in out["sections"] if s["key"] in keep]
    page = run_models(tmp_path, doc=doc, writer_outputs=[out])["page"]
    assert page["study_models"] == []
    assert "eyebrow" not in page


# ---- gaps: a missing value stays null, is listed, and is never borrowed ----

def test_gaps_are_empty_lists_without_model_gaps():
    assert all(m["gaps"] == [] for m in sm(copy.deepcopy(fx.good_fact_box())))


def test_gaps_come_from_the_rows_of_that_model():
    gaps = [fx.model_gap("duration", "Duales Studium"), fx.model_gap("ects", "Duales Studium"),
            fx.model_gap("price", "Other Model")]
    models = by_model(sm(copy.deepcopy(fx.good_fact_box()), gaps))
    assert models["Duales Studium"]["gaps"] == ["duration", "ects"]
    assert models["Duales Studium"]["duration"] is None and models["Duales Studium"]["ects"] is None
    assert models["Fernstudium"]["gaps"] == []
    assert models["Fernstudium"]["duration"] == "36, 48 oder 72 Monate"


@pytest.mark.parametrize("plant", [p for p in MODEL_PLANTS if "borrowed" in p.name], ids=lambda p: p.stem)
def test_a_tile_never_shows_another_models_value(plant):
    ns = load(plant)
    assert ns["leaks"](ns["NAIVE_MODELS"])                  # the plant can fire
    assert ns["leaks"](sm(ns["fact_box"](), ns["model_gaps"]())) == []


def test_gaps_through_build_page(tmp_path):
    doc = fx.facts_with_ects_doc()
    doc["model_gaps"] = [fx.model_gap("duration", "Duales Studium"), fx.model_gap("ects", "Duales Studium")]
    page = run_models(tmp_path, doc=doc)["page"]
    dual = by_model(page["study_models"])["Duales Studium"]
    assert dual["gaps"] == ["duration", "ects"]
    assert dual["duration"] is None and dual["ects"] is None
    assert not (dual["fact_ids"].get("duration") or dual["fact_ids"].get("ects"))
    assert dual["price"] == "699 €"
    assert by_model(page["study_models"])["Fernstudium"]["gaps"] == []


# ---------- code-reviewer findings (2026-12-02) ----------

def test_require_any_per_field():
    cfg = {"career_fields": ["typisch"], "public_funding": ["BAföG"]}
    assert status(ext(ext_page(fx.GOOD_EXTERNAL_SENTENCE), require_any=cfg)) == "pass"
    assert status(ext(ext_page("Beratung und Betreuung sind häufig."), require_any=cfg)) == "fail"


def test_a_model_with_only_gaps_gets_a_tile():
    res = study_models([], [fx.model_gap("price", "Duales Studium")])
    assert len(res) == 1 and res[0]["model"] == "Duales Studium"
    assert res[0]["price"] is None and res[0]["gaps"] == ["price"]


def test_study_model_fields_come_from_the_argument():
    box = [fx.box_entry("price", "Fernstudium", "1 €"), fx.box_entry("ects", "Fernstudium", "180")]
    res = study_models(box, None, ("price",))
    assert "ects" not in res[0] and res[0]["price"] == "1 €"


# ---------- eyebrow from model-page facts only (Control 2026-12-02, IU · 2 marker) ----------

def test_eyebrow_uses_only_facts_with_the_configured_marker():
    from pipeline.build.loop import eyebrow
    box = [fx.box_entry("study_models", None, "Duales Studium, Duales myStudium"),
           fx.box_entry("study_models", "Duales Studium", "Duales Studium"),
           fx.box_entry("study_models", "Fernstudium", "Fernstudium")]
    facts = {e["fact_id"]: {"id": e["fact_id"], "field": "study_models",
                            "proposed_by": "rule:model_page" if e["model"] else None} for e in box}
    got = eyebrow(box, facts, "rule:model_page")
    assert got["text"] == "Duales Studium / Fernstudium"
    assert got["fact_ids"] == [box[1]["fact_id"], box[2]["fact_id"]]
    assert eyebrow(box[:1], facts, "rule:model_page") is None          # no marked fact left
    assert eyebrow(box, facts, None)["text"].count("/") == 2           # no marker: all entries


def test_config_names_the_eyebrow_marker():
    assert fx.real_build_cfg()["eyebrow"]["proposed_by"] == "rule:model_page"


# ---------- next_degree is an outside-world field too (Stefan via Control, 2026-12-02) ----------

def test_config_frames_next_degree_with_its_own_words():
    cfg = fx.real_build_cfg()["external_framing"]
    assert "next_degree" in cfg["fields"]
    assert set(cfg["require_any"]["next_degree"]) >= {"typisch", "weiterführend", "möglich"}


def test_planted_next_degree_sentence_said_as_an_iu_outcome_fails():
    # PLANTS: a BERUFENET next_degree fact said as a promise ("Du wirst danach … Master …").
    # Must fail external_framing with the real config.
    f = fx.external_fact("f_next_ext", field="next_degree")
    page = ext_page("Nach dem Studium machst Du den Master.", fact_ids=["f_next_ext"])
    from pipeline.build.gates import check_external_framing
    r = check_external_framing(page, {"f_next_ext": f}, fx.real_build_cfg()["external_framing"])
    assert status(r) == "fail"


def test_a_well_framed_next_degree_sentence_passes():
    f = fx.external_fact("f_next_ext", field="next_degree")
    page = ext_page("Ein weiterführender Master ist möglich.", fact_ids=["f_next_ext"])
    from pipeline.build.gates import check_external_framing
    r = check_external_framing(page, {"f_next_ext": f}, fx.real_build_cfg()["external_framing"])
    assert status(r) == "pass", r.issues

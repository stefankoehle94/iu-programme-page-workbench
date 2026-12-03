"""Two spec sections (docs/superpowers/specs/2026-12-02-page-build-design.md), tests first:
  1. "Keyword skipped when its backing fact is a gap"
  2. "Section headings with the programme name"
Offline, no models. Helpers: tests/planted_errors/build/fixtures_headings.py.
Plants: tests/planted_errors/build_headings/*.py (each starts "# PLANTS: ... Must ...").

Contracts pinned (the planned code):
  inputs.keyword_plan(keyword_map, usable, sections, all_facts=None, decisions=None)
      -> {head, sections, faq_questions, skipped}; skipped rows {keyword, target, section, reason}
  inputs.heading_for(section_cfg, programme_name, keyword_map, build_cfg) -> (heading, used_template, why)
  gates.check_headings(page, html, keyword_map, build_cfg, programme_name) -> CheckResult "headings", "gate"
  gates.run_gates(..., build_cfg=, programme_name=) returns it
  config/build.yaml: heading_template per question section, heading_words, question_words,
      required_checks has "headings"
  report.json: headings = [{section, heading, template_used, why}]
"""
import json
import re
import runpy
from pathlib import Path

import pytest

from pipeline.build.gates import check_no_keyword_stuffing, run_gates, status
from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_headings as hx
from tests.test_build_keywords_faq import gate as report_gate
from tests.test_build_loop import FakeRunner, M

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_headings"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
SKIP_PLANTS = [p for p in PLANTS if p.name.startswith("skip_")]
NOT_RUN_PLANTS = [p for p in PLANTS if p.name.startswith("no_question")]
GATE_PLANTS = [p for p in PLANTS if p not in SKIP_PLANTS + NOT_RUN_PLANTS]


def words(text):
    return re.findall(r"[a-zäöüß]+", text.lower())


# =====================================================================================
# 1. keyword_plan: skipped when its backing fact is a gap
# =====================================================================================

def test_the_real_bug_keyword_backed_by_a_gap_fact_is_skipped_although_the_section_has_other_facts():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr"])]
    plan = hx.plan_for([hx.recognition_entry()], decisions=decisions)
    assert hx.skipped_keywords(plan) == [hx.KW_RECOGNITION]
    row = plan["skipped"][0]
    assert set(row) >= {"keyword", "target", "section", "reason"}
    assert (row["target"], row["section"]) == ("heading", "recognition")
    assert row["reason"].startswith("no fact:") and "state_recognition" in row["reason"]
    assert hx.KW_RECOGNITION not in plan["sections"].get("recognition", [])
    assert hx.KW_RECOGNITION not in plan["faq_questions"] + plan["head"]


def test_without_the_decision_the_old_section_rule_keeps_the_keyword():
    # the same entry, fact_ids null, no log: nothing says what backs it, recognition has degree + ects
    plan = hx.plan_for([hx.recognition_entry()], decisions=[])
    assert plan["skipped"] == []
    assert hx.KW_RECOGNITION in plan["sections"]["recognition"]


def test_decisions_none_behaves_like_an_empty_log():
    plan = hx.plan_for([hx.recognition_entry()], decisions=None)
    assert plan["skipped"] == [] and hx.KW_RECOGNITION in plan["sections"]["recognition"]


def test_fact_ids_on_the_entry_win_over_the_log_gap_on_the_entry():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_deg"])]       # log: usable
    plan = hx.plan_for([hx.recognition_entry(fact_ids=["f_sr"])], decisions=decisions)  # entry: gap
    assert hx.skipped_keywords(plan) == [hx.KW_RECOGNITION]
    assert plan["skipped"][0]["reason"].startswith("no fact:")


def test_fact_ids_on_the_entry_win_over_the_log_usable_on_the_entry():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr"])]        # log: gap
    plan = hx.plan_for([hx.recognition_entry(fact_ids=["f_deg"])], decisions=decisions)  # entry: usable
    assert plan["skipped"] == []
    assert hx.KW_RECOGNITION in plan["sections"]["recognition"]


def test_a_usable_backing_fact_keeps_the_keyword():
    sr2 = {**hx._f("f_sr2", "state_recognition", "approved"),
           "quote": "Der Studiengang ist staatlich anerkannt."}    # the fact says the claim
    facts = hx.recognition_facts([sr2])
    plan = hx.plan_for([hx.recognition_entry(fact_ids=["f_sr2"])], all_facts=facts)
    assert plan["skipped"] == []
    assert hx.KW_RECOGNITION in plan["sections"]["recognition"]


def test_backing_id_rejected_but_another_usable_fact_of_the_same_field_keeps_the_keyword():
    facts = hx.recognition_facts([hx._f("f_sr_other", "state_recognition", "auto_accepted")])
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr"])]        # f_sr rejected, f_sr_other usable
    plan = hx.plan_for([hx.recognition_entry()], all_facts=facts, decisions=decisions)
    assert plan["skipped"] == []
    assert hx.KW_RECOGNITION in plan["sections"]["recognition"]


def test_one_usable_backing_id_among_several_is_enough():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr", "f_deg"])]
    plan = hx.plan_for([hx.recognition_entry()], decisions=decisions)
    assert plan["skipped"] == []


def test_all_backing_ids_unusable_names_every_backing_field_in_the_reason():
    facts = hx.recognition_facts([hx._f("f_acc", "accreditation", "needs_review")])
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr", "f_acc"])]
    plan = hx.plan_for([hx.recognition_entry()], all_facts=facts, decisions=decisions)
    reason = plan["skipped"][0]["reason"]
    assert reason.startswith("no fact:") and "state_recognition" in reason and "accreditation" in reason


def test_decision_id_names_the_decision_that_is_used_not_a_later_pick():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr"], at="2026-12-02T00:00:00Z"),
                 hx.pick("d_later", hx.KW_RECOGNITION, ["f_deg"], at="2026-12-02T09:00:00Z")]
    plan = hx.plan_for([hx.recognition_entry(decision_id="d_kw_sr")], decisions=decisions)
    assert hx.skipped_keywords(plan) == [hx.KW_RECOGNITION]


def test_without_a_matching_decision_id_the_latest_seo_pick_for_the_keyword_is_used():
    old = hx.pick("d_old", hx.KW_RECOGNITION, ["f_deg"], at="2026-12-01T10:00:00Z")      # usable
    new = hx.pick("d_new", hx.KW_RECOGNITION, ["f_sr"], at="2026-12-02T10:00:00Z")       # gap, latest
    other = hx.pick("d_other", "ein anderes Keyword", ["f_deg"], at="2026-12-02T11:00:00Z")
    for log in ([old, new, other], [new, other, old]):                   # latest by time, not list order
        plan = hx.plan_for([hx.recognition_entry(decision_id="d_not_in_the_log")], decisions=log)
        assert hx.skipped_keywords(plan) == [hx.KW_RECOGNITION], log


def test_the_latest_pick_can_be_usable_while_an_older_one_was_a_gap():
    old = hx.pick("d_old", hx.KW_RECOGNITION, ["f_sr"], at="2026-12-01T10:00:00Z")
    new = hx.pick("d_new", hx.KW_RECOGNITION, ["f_deg"], at="2026-12-02T10:00:00Z")
    plan = hx.plan_for([hx.recognition_entry(decision_id=None)], decisions=[old, new])
    assert plan["skipped"] == []


def test_a_non_pick_decision_for_the_keyword_is_not_used():
    drop = hx.pick("d_drop", hx.KW_RECOGNITION, ["f_sr"])
    drop["action"] = "drop"
    plan = hx.plan_for([hx.recognition_entry(decision_id=None)], decisions=[drop])
    assert plan["skipped"] == []


def test_a_keyword_that_is_not_must_appear_is_never_reported_as_skipped():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr"])]
    plan = hx.plan_for([hx.recognition_entry(must_appear=False)], decisions=decisions)
    assert plan["skipped"] == []


def test_a_gap_backed_faq_keyword_is_skipped_and_not_asked_as_a_question():
    q = "Ist Testprogramm staatlich anerkannt?"
    entry = fx.keyword_entry(q, "faq", section="recognition", priority="secondary",
                             fact_ids=["f_sr"], decision_id=None)
    plan = hx.plan_for([entry])
    assert hx.skipped_keywords(plan) == [q] and q not in plan["faq_questions"]


def test_old_section_rule_still_skips_a_section_without_any_usable_fact():
    entry = fx.keyword_entry("Testprogramm Berufe", "heading", section="career", fact_ids=None,
                             decision_id=None)
    plan = hx.plan_for([entry])                               # career_fields not usable
    assert hx.skipped_keywords(plan) == ["Testprogramm Berufe"]
    assert plan["skipped"][0]["reason"].startswith("no fact:")


def test_old_section_rule_keeps_a_section_with_a_usable_fact_when_nothing_backs_it():
    entry = fx.keyword_entry("Testprogramm Abschluss", "heading", section="recognition",
                             fact_ids=None, decision_id=None)
    plan = hx.plan_for([entry])
    assert plan["skipped"] == [] and "Testprogramm Abschluss" in plan["sections"]["recognition"]


def test_empty_fact_ids_list_counts_as_no_backing_ids():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_sr"])]
    plan = hx.plan_for([hx.recognition_entry(fact_ids=[])], decisions=decisions)
    assert hx.skipped_keywords(plan) == [hx.KW_RECOGNITION]   # [] falls back to the log


def test_calling_keyword_plan_without_the_new_arguments_is_unchanged():
    from pipeline.build.inputs import keyword_plan
    facts = hx.recognition_facts()
    km = fx.keyword_map([hx.recognition_entry()])
    plan = keyword_plan(km, hx.usable_of(facts), fx.build_cfg()["sections"])
    assert plan["skipped"] == [] and hx.KW_RECOGNITION in plan["sections"]["recognition"]


# ---- through the build loop ----

def loop_run(tmp_path, doc, out, entry, cfg=None, runner=None):
    km = fx.keyword_map_primary([entry])
    runner = runner or FakeRunner(writer_outputs=[out], reviser_outputs=[out])
    # state_recognition is a top fact: its gap alone makes an exception. Leave it out of the
    # top facts here, so these tests see only the keyword skip.
    top = [f for f in fx.settings()["top_facts"] if f != "state_recognition"]
    return build_page(fx.PROGRAMME, doc, runner, settings=fx.settings(top_facts=top),
                      build_cfg=cfg or fx.kw_build_cfg(), models=M,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                      keyword_map=km)


def gap_entry():
    return fx.keyword_entry(hx.KW_RECOGNITION, "heading", section="recognition",
                            priority="secondary", fact_ids=["f_recog"])


def test_loop_skips_the_gap_backed_keyword_and_keyword_fit_does_not_count_it(tmp_path):
    result = loop_run(tmp_path, hx.doc_state_recognition_gap(),
                      hx.writer_output_recognition_without_gap(), gap_entry())
    report = result["report"]
    assert [k["keyword"] for k in report["keywords_skipped"]] == [hx.KW_RECOGNITION]
    assert report["keywords_skipped"][0]["reason"].startswith("no fact:")
    fit = report_gate(result, "keyword_fit")
    assert fit["status"] == "pass", fit
    assert hx.KW_RECOGNITION not in json.dumps(report["rounds"][0]["failed"])
    assert result["status"] == "auto_released", report["decision"]


def test_loop_control_the_same_keyword_with_a_usable_backing_fact_is_not_skipped_and_is_missing(tmp_path):
    out = fx.good_writer_output()                                  # cites f_recog, which is approved here
    result = loop_run(tmp_path, fx.fact_doc(), out, gap_entry())
    assert result["report"]["keywords_skipped"] == []
    assert report_gate(result, "keyword_fit")["status"] == "fail"  # the page doesn't say it


# =====================================================================================
# 2. heading_for
# =====================================================================================

def hf(key, km=None, cfg=None, name=hx.NAME):
    from pipeline.build.inputs import heading_for
    cfg = cfg or hx.heading_cfg()
    return heading_for(hx.section_cfg(cfg, key), name, km, cfg)


def test_template_is_used_when_all_its_words_are_allowed():
    heading, used, why = hf("admission", fx.keyword_map_primary())
    assert heading == "Kann ich Testprogramm studieren?" and used is True
    assert isinstance(why, str) and why


def test_template_words_may_come_from_the_base_heading_and_heading_words():
    for key in ("time_model", "recognition", "career"):
        heading, used, _ = hf(key, fx.keyword_map_primary())
        assert (heading, used) == (hx.FILLED[key], True), key


def test_plain_heading_when_a_template_word_is_not_backed_by_the_map():
    heading, used, why = hf("cost", fx.keyword_map_primary())          # no "Kosten" in the map
    assert heading == "Was kostet das Studium?" and used is False
    assert isinstance(why, str) and "kosten" in why.lower()


def test_template_is_used_once_the_map_has_a_cost_keyword_with_the_word():
    heading, used, _ = hf("cost", hx.map_with_cost_word())
    assert (heading, used) == (hx.FILLED["cost"], True)


@pytest.mark.parametrize("entry", [
    fx.keyword_entry("Kosten Studium", "section", section="cost"),      # target section also counts
    fx.keyword_entry("Studium Kosten", "heading", section="cost", must_appear=False),
])
def test_a_section_or_heading_keyword_of_this_section_backs_the_word(entry):
    assert hf("cost", fx.keyword_map_primary([entry]))[1] is True


def test_a_keyword_of_another_section_does_not_back_the_word():
    km = fx.keyword_map_primary([fx.keyword_entry("Kosten Studium", "heading", section="admission")])
    assert hf("cost", km) == ("Was kostet das Studium?", False, hf("cost", km)[2])


def test_a_faq_keyword_of_this_section_does_not_back_the_word():
    km = fx.keyword_map_primary([fx.keyword_entry("Welche Kosten hat das Studium", "faq", section="cost")])
    assert hf("cost", km)[:2] == ("Was kostet das Studium?", False)


def test_no_keyword_map_still_allows_a_template_made_of_base_and_heading_words():
    assert hf("admission", None)[:2] == ("Kann ich Testprogramm studieren?", True)
    assert hf("cost", None)[:2] == ("Was kostet das Studium?", False)


def test_a_section_without_template_keeps_its_plain_heading():
    cfg = hx.heading_cfg()
    del hx.section_cfg(cfg, "admission")["heading_template"]
    heading, used, why = hf("admission", fx.keyword_map_primary(), cfg)
    assert (heading, used) == ("Kann ich das studieren?", False) and isinstance(why, str)


def test_programme_name_with_several_words_is_filled_in_whole():
    heading, used, _ = hf("admission", None, name="Soziale Arbeit")
    assert (heading, used) == ("Kann ich Soziale Arbeit studieren?", True)


def test_template_words_are_compared_case_insensitive():
    km = fx.keyword_map_primary([fx.keyword_entry("kosten studium", "heading", section="cost")])
    assert hf("cost", km)[1] is True


def test_heading_for_does_not_change_its_inputs():
    cfg, km = hx.heading_cfg(), hx.map_with_cost_word()
    before = json.dumps([cfg, km], sort_keys=True)
    hf("cost", km, cfg)
    assert json.dumps([cfg, km], sort_keys=True) == before


# =====================================================================================
# 3. check_headings (gate)
# =====================================================================================

def test_gate_passes_for_the_filled_templates_when_the_map_backs_the_words():
    r = hx.run_headings(hx.good_headings_page(), hx.map_with_cost_word())
    assert (r.name, r.kind) == ("headings", "gate")
    assert status(r) == "pass" and r.passed is True and r.issues == []


def test_gate_passes_for_the_plain_headings():
    r = hx.run_headings(hx.plain_headings_page(), fx.keyword_map_primary())
    assert status(r) == "pass" and r.issues == []


def test_gate_passes_for_the_known_good_page_unchanged():
    assert status(hx.run_headings(fx.good_page(), fx.keyword_map_primary())) == "pass"


def test_gate_passes_without_a_keyword_map_for_headings_made_of_allowed_words():
    assert status(hx.run_headings(hx.plain_headings_page(), None)) == "pass"


def test_gate_fails_for_a_heading_without_question_mark_and_names_the_section():
    page = hx.with_heading("admission", "Kann ich Testprogramm studieren")
    r = hx.run_headings(page, hx.map_with_cost_word())
    assert status(r) == "fail" and r.passed is False
    assert any("admission" in i for i in r.issues) and not r.issues[0].startswith("not run")


def test_gate_fails_for_a_heading_that_starts_with_a_non_question_word():
    page = hx.with_heading("cost", "Kosten hat das Studium Testprogramm?")
    r = hx.run_headings(page, hx.map_with_cost_word())
    assert status(r) == "fail" and any("cost" in i for i in r.issues)


def test_gate_fails_for_a_heading_with_a_word_that_is_not_in_the_map():
    page = hx.with_heading("career", "Was ist das Gehalt nach Testprogramm?")
    r = hx.run_headings(page, hx.map_with_cost_word())
    assert status(r) == "fail" and any("career" in i and "gehalt" in i.lower() for i in r.issues)


def test_gate_accepts_the_same_word_once_a_keyword_of_that_section_has_it():
    page = hx.with_heading("career", "Was ist das Gehalt nach Testprogramm?")
    km = fx.keyword_map_primary([hx.cost_heading_entry(),
                                 fx.keyword_entry("Gehalt nach Testprogramm", "heading", section="career")])
    assert status(hx.run_headings(page, km)) == "pass"


def test_gate_does_not_accept_a_word_from_a_keyword_of_another_section():
    page = hx.with_heading("career", "Was ist das Gehalt nach Testprogramm?")
    km = fx.keyword_map_primary([hx.cost_heading_entry(),
                                 fx.keyword_entry("Gehalt nach Testprogramm", "heading", section="admission")])
    assert status(hx.run_headings(page, km)) == "fail"


def test_gate_fails_for_the_cost_template_when_the_map_has_no_cost_word():
    r = hx.run_headings(hx.good_headings_page(), fx.keyword_map_primary())
    assert status(r) == "fail" and any("cost" in i for i in r.issues)


def test_gate_names_every_failing_section():
    page = hx.page_with_headings({"admission": "Kann ich Testprogramm studieren",
                                  "career": "Was ist das Gehalt nach Testprogramm?"})
    r = hx.run_headings(page, hx.map_with_cost_word())
    text = " ".join(r.issues)
    assert "admission" in text and "career" in text


def test_gate_reads_the_rendered_html():
    page = hx.good_headings_page()
    html = hx.html_of(page).replace("Kann ich Testprogramm studieren?", "Kann ich Testprogramm studieren")
    assert "Kann ich Testprogramm studieren</h2>" in html
    assert status(hx.run_headings(page, hx.map_with_cost_word(), html=html)) == "fail"


def test_gate_uses_the_programme_name_it_is_given():
    page = hx.page_with_headings({k: v.format(programme="Soziale Arbeit")
                                  for k, v in hx.TEMPLATES.items()})
    km = hx.map_with_cost_word()
    assert status(hx.run_headings(page, km, name="Soziale Arbeit")) == "pass"
    assert status(hx.run_headings(page, km, name="Testprogramm")) == "fail"      # "soziale arbeit" unknown


def test_gate_not_run_without_question_sections_on_the_page_never_pass():
    page = fx.good_page()
    page["sections"] = [s for s in page["sections"] if s["key"] in ("hero", "next_step")]
    r = hx.run_headings(page, hx.map_with_cost_word())
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run")


def test_gate_not_run_when_the_config_has_no_question_section():
    cfg = hx.heading_cfg()
    for s in cfg["sections"]:
        s["question"] = False
    r = hx.run_headings(hx.plain_headings_page(), hx.map_with_cost_word(), cfg=cfg)
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run")


def test_non_question_headings_are_not_checked():
    page = hx.good_headings_page()
    faq = next((s for s in page["sections"] if s["key"] == "next_step"), None)
    faq["heading"] = "Dein nächster Schritt"                 # not a question, not checked
    assert status(hx.run_headings(page, hx.map_with_cost_word())) == "pass"


def run_gates_with(cfg=None, name=hx.NAME, page=None, km=None, **extra):
    page = page or hx.good_headings_page()
    kw = dict(judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
              keyword_map=km or hx.map_with_cost_word())
    if cfg is not None:
        kw.update(build_cfg=cfg, programme_name=name)
    return run_gates(page, hx.html_of(page), fx.facts_by_id(), fx.ALLOWED,
                     {s: m["url"] for s, m in fx.SOURCE_META.items()}, fx.SOURCES_CFG,
                     **kw, **extra)


def test_run_gates_returns_the_headings_gate():
    by_name = {g.name: g for g in run_gates_with(hx.heading_cfg())}
    assert "headings" in by_name and by_name["headings"].kind == "gate"
    assert status(by_name["headings"]) == "pass"


def test_run_gates_headings_fails_for_a_planted_heading():
    page = hx.with_heading("admission", "Kann ich Testprogramm studieren")
    by_name = {g.name: g for g in run_gates_with(hx.heading_cfg(), page=page)}
    assert status(by_name["headings"]) == "fail"


def test_run_gates_without_build_cfg_never_passes_the_headings_gate():
    by_name = {g.name: g for g in run_gates_with(None)}
    assert "headings" in by_name and status(by_name["headings"]) == "not_run"
    assert by_name["headings"].passed is False


# ---- stuffing counts the heading + the body ----

def stuffed(heading_times, body_times, keyword="Studienstart"):
    page = fx.page_with_repeated_keyword(keyword, times=body_times, section="admission")
    heading = " und ".join([f"Wann ist {keyword}"] * heading_times) + "?" if heading_times else \
        "Kann ich das studieren?"
    page = hx.page_with_headings({"admission": heading}, page)
    km = fx.keyword_map([fx.keyword_entry(keyword, "section", section="admission")])
    return check_no_keyword_stuffing(page, fx.render_faq(page), km, limit=3)


def test_stuffing_counts_the_heading_and_the_body_together():
    r = stuffed(heading_times=2, body_times=2)               # 4 > 3
    assert status(r) == "fail" and any("Studienstart" in i and "admission" in i for i in r.issues)


def test_stuffing_heading_once_plus_body_twice_is_at_the_limit_and_passes():
    assert status(stuffed(heading_times=1, body_times=2)) == "pass"       # 3, not more than 3


def test_stuffing_body_alone_over_the_limit_still_fails():
    assert status(stuffed(heading_times=0, body_times=4)) == "fail"


# =====================================================================================
# 4. build loop: report, FAQ, judge input
# =====================================================================================

def head_run(tmp_path, km=None, cfg=None, runner=None, **kw):
    runner = runner or FakeRunner()
    km = km if km is not None else fx.keyword_loop_map()
    result = build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(),
                        build_cfg=cfg or hx.heading_cfg(), models=M,
                        source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                        keyword_map=km, **kw)
    return result, runner


def page_headings(page):
    return {s["key"]: s["heading"] for s in page["sections"]}


def test_loop_page_uses_the_template_where_words_fit_and_the_plain_heading_elsewhere(tmp_path):
    result, _ = head_run(tmp_path)
    h = page_headings(result["page"])
    assert h["admission"] == "Kann ich Testprogramm studieren?"
    assert h["cost"] == "Was kostet das Studium?"            # the map has no "Kosten" word
    assert "Kann ich Testprogramm studieren?" in result["html"]
    assert result["status"] == "auto_released", result["report"]["decision"]


def test_loop_page_uses_the_cost_template_when_the_map_has_the_word(tmp_path):
    result, _ = head_run(tmp_path, km=fx.keyword_map_primary([hx.cost_heading_entry()]))
    assert page_headings(result["page"])["cost"] == hx.FILLED["cost"]
    assert report_gate(result, "keyword_fit")["status"] == "pass"
    assert result["status"] == "auto_released", result["report"]["decision"]


def test_report_headings_log_every_choice_with_its_reason(tmp_path):
    result, _ = head_run(tmp_path)
    rows = {r["section"]: r for r in result["report"]["headings"]}
    assert set(rows) >= {"admission", "cost", "time_model", "recognition", "career"}
    for r in rows.values():
        assert set(r) >= {"section", "heading", "template_used", "why"}
        assert isinstance(r["why"], str) and r["why"]
    assert rows["admission"]["template_used"] is True
    assert rows["admission"]["heading"] == "Kann ich Testprogramm studieren?"
    assert rows["cost"]["template_used"] is False
    assert rows["cost"]["heading"] == "Was kostet das Studium?"
    page_h = page_headings(result["page"])
    assert all(page_h[k] == r["heading"] for k, r in rows.items())


def test_the_headings_gate_ran_and_passed_in_the_loop(tmp_path):
    result, _ = head_run(tmp_path)
    assert report_gate(result, "headings")["status"] == "pass"


def test_loop_without_templates_in_the_config_keeps_every_heading_as_before(tmp_path):
    cfg = fx.kw_build_cfg()
    for sec in cfg["sections"]:
        sec.pop("heading_template", None)            # the real config has templates now
    result, _ = head_run(tmp_path, cfg=cfg)
    base = {s["key"]: s["heading"] for s in cfg["sections"]}
    assert page_headings(result["page"]) == base


def test_faq_questions_stay_exactly_the_keyword_even_with_templates_on(tmp_path):
    cfg = hx.heading_cfg()
    cfg["sections"] = fx.faq_build_cfg()["sections"][:0] + [
        s for s in fx.faq_build_cfg()["sections"]]
    for s in cfg["sections"]:
        if s["key"] in hx.TEMPLATES:
            s["heading_template"] = hx.TEMPLATES[s["key"]]
    cfg["heading_words"], cfg["question_words"] = list(hx.HEADING_WORDS), list(hx.QUESTION_WORDS)
    cfg["required_checks"] = list(fx.faq_build_cfg()["required_checks"]) + ["headings"]
    runner = FakeRunner(writer_outputs=[fx.good_writer_output_faq()],
                        reviser_outputs=[fx.good_writer_output_faq()])
    result, _ = head_run(tmp_path, km=fx.keyword_map_faq(), cfg=cfg, runner=runner)
    faq = next(s for s in result["page"]["sections"] if s["key"] == "faq")
    assert [q["question"] for q in faq["faq"]] == [fx.FAQ_Q_ADMISSION, fx.FAQ_Q_COST]
    assert faq["heading"] == fx.FAQ_HEADING
    assert "{programme}" not in result["html"]
    h3 = [h.get_text() for h in fx.sources_soup(result["html"]).select('section[data-section="faq"] h3')]
    assert h3 == [fx.FAQ_Q_ADMISSION, fx.FAQ_Q_COST]
    assert "faq" not in [r["section"] for r in result["report"]["headings"]]


def test_faq_questions_are_not_changed_by_keyword_plan_when_headings_have_templates():
    plan = hx.plan_for([fx.keyword_entry(fx.FAQ_Q_COST, "faq", section="cost", fact_ids=None,
                                         decision_id=None)],
                       all_facts=[hx._f("f_price", "price", "approved")])
    assert plan["faq_questions"] == [fx.FAQ_Q_COST]


def test_judge_question_sections_use_the_page_headings(tmp_path):
    result, runner = head_run(tmp_path, km=fx.keyword_map_primary([hx.cost_heading_entry()]))
    payload = json.loads(next(c for c in runner.calls if c["role"] == "judge")["user"])
    qs = {q["key"]: q["heading"] for q in payload["question_sections"]}
    page_h = page_headings(result["page"])
    assert set(qs) == set(hx.TEMPLATES)
    assert qs == {k: page_h[k] for k in qs}
    assert qs["admission"] == "Kann ich Testprogramm studieren?"
    assert qs["cost"] == hx.FILLED["cost"]
    sec_heads = {s["key"]: s["heading"] for s in payload["sections"]}
    assert all(sec_heads[k] == v for k, v in qs.items())


def test_judge_question_sections_hold_the_plain_heading_when_the_template_is_not_used(tmp_path):
    _, runner = head_run(tmp_path)
    payload = json.loads(next(c for c in runner.calls if c["role"] == "judge")["user"])
    assert {q["key"]: q["heading"] for q in payload["question_sections"]}["cost"] == "Was kostet das Studium?"


# =====================================================================================
# 5. the real config/build.yaml
# =====================================================================================

def real_question_sections():
    return [s for s in fx.real_build_cfg()["sections"] if s.get("question")]


def test_config_every_question_section_has_a_heading_template():
    secs = real_question_sections()
    assert secs
    for s in secs:
        assert isinstance(s.get("heading_template"), str) and s["heading_template"], s["key"]
        assert s.get("heading"), s["key"]                      # the plain heading stays


def test_config_templates_hold_programme_once_and_end_with_a_question_mark():
    for s in real_question_sections():
        t = s["heading_template"]
        assert t.count("{programme}") == 1, s["key"]
        assert t.strip().endswith("?"), s["key"]
        assert t.count("{") == 1, s["key"]                     # no other placeholder


def test_config_templates_start_with_a_question_word():
    cfg = fx.real_build_cfg()
    qw = {w.lower() for w in cfg["question_words"]}
    for s in real_question_sections():
        assert words(s["heading_template"])[0] in qw, s["key"]


def test_config_plain_headings_start_with_a_question_word_so_they_pass_the_gate():
    cfg = fx.real_build_cfg()
    qw = {w.lower() for w in cfg["question_words"]}
    for s in real_question_sections():
        assert words(s["heading"])[0] in qw, s["key"]


def test_config_heading_words_and_question_words_are_lists_of_lowercase_words():
    cfg = fx.real_build_cfg()
    for key in ("heading_words", "question_words"):
        assert isinstance(cfg[key], list) and cfg[key], key
        assert all(isinstance(w, str) and w == w.lower() and re.fullmatch(r"[a-zäöüß]+", w) for w in cfg[key]), key


def test_config_requires_the_headings_gate_and_keeps_the_others():
    req = fx.real_build_cfg()["required_checks"]
    assert "headings" in req and {"keyword_fit", "no_keyword_stuffing", "tone_voice"} <= set(req)


def test_config_non_question_sections_have_no_template():
    for s in fx.real_build_cfg()["sections"]:
        if not s.get("question"):
            assert not s.get("heading_template"), s["key"]


# =====================================================================================
# 6. planted errors
# =====================================================================================

@pytest.mark.parametrize("plant", GATE_PLANTS, ids=lambda p: p.stem)
def test_gate_plant_fails_for_the_right_check(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    r = ns["result"](tmp_path)
    assert r.name == ns["CHECK"]
    assert status(r) == "fail", r
    assert r.issues and not r.issues[0].startswith("not run")


@pytest.mark.parametrize("plant", NOT_RUN_PLANTS, ids=lambda p: p.stem)
def test_not_run_plant_is_not_run_never_pass(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    r = ns["result"](tmp_path)
    assert r.name == ns["CHECK"]
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run")


@pytest.mark.parametrize("plant", SKIP_PLANTS, ids=lambda p: p.stem)
def test_skip_plant_is_skipped_with_a_no_fact_reason(plant):
    ns = runpy.run_path(str(plant))
    plan = ns["plan"]()
    rows = [r for r in plan["skipped"] if r["keyword"] == ns["KEYWORD"]]
    assert len(rows) == 1 and rows[0]["reason"].startswith("no fact:")
    assert ns["KEYWORD"] not in sum(plan["sections"].values(), []) + plan["faq_questions"] + plan["head"]


def test_planted_files_have_headers_and_cover_the_required_errors():
    assert {p.stem for p in PLANTS} >= {
        "template_without_question_mark", "template_without_question_word",
        "heading_word_not_from_map", "cost_template_without_cost_keyword", "no_question_section",
        "stuffing_heading_and_body", "skip_backing_fact_is_gap", "skip_entry_fact_ids_gap"}
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").split("\n\n")[0]
        assert first.startswith("# PLANTS:") and "Must" in first, p.name


def test_the_known_good_inputs_the_plants_start_from_pass():
    km = hx.map_with_cost_word()
    assert status(hx.run_headings(hx.good_headings_page(), km)) == "pass"
    assert status(stuffed(1, 2)) == "pass"
    plan = hx.plan_for([hx.recognition_entry(fact_ids=["f_deg"])])
    assert plan["skipped"] == []


# ---------- code-reviewer findings (2026-12-02) ----------

def test_backing_ids_unknown_to_the_fact_doc_do_not_skip():
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, ["f_gone_from_the_doc"])]
    plan = hx.plan_for([hx.recognition_entry()], decisions=decisions)
    assert plan["skipped"] == [] and hx.KW_RECOGNITION in plan["sections"]["recognition"]


def test_a_skipped_keyword_does_not_unlock_a_heading_template():
    from pipeline.build.inputs import heading_for
    cfg = hx.heading_cfg()
    km = hx.map_with_cost_word()
    sec = hx.section_cfg(cfg, "cost")
    assert heading_for(sec, hx.NAME, km, cfg)[1] is True
    assert heading_for(sec, hx.NAME, km, cfg, skipped=[hx.COST_KEYWORD])[1] is False


def test_headings_not_run_without_a_programme_name():
    r = hx.run_headings(hx.plain_headings_page(), fx.keyword_map_primary(), name=None)
    assert status(r) == "not_run"


def test_a_question_section_without_h2_is_an_issue():
    page = hx.good_headings_page()
    html = re.sub(r"<h2[^>]*>Kann ich Testprogramm studieren\?</h2>", "", hx.html_of(page))
    r = hx.run_headings(page, hx.map_with_cost_word(), html=html)
    assert status(r) == "fail" and any("admission" in i and "no heading" in i for i in r.issues)


def test_an_id_gone_from_the_fact_doc_is_skipped_by_the_field_in_the_id():
    # The real case after the fact rework: the backing id is no longer in the fact doc at all,
    # but its field (state_recognition) has no usable fact. Field read from the id format
    # f_{source}_{field}_{model}_{hash} (pipeline/facts.py) and config field keys.
    gone = "f_src_iu-de_bachelor_x_state_recognition_all_aa82d4"
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, [gone])]
    plan = hx.plan_for([hx.recognition_entry()], decisions=decisions)
    assert hx.skipped_keywords(plan) == [hx.KW_RECOGNITION]
    assert "state_recognition" in plan["skipped"][0]["reason"]
    assert "older than the facts" in plan["skipped"][0]["reason"]


def test_an_id_gone_from_the_fact_doc_whose_field_is_usable_is_not_skipped():
    gone = "f_src_iu-de_bachelor_x_degree_all_aa82d4"                 # degree is usable
    decisions = [hx.pick("d_kw_sr", hx.KW_RECOGNITION, [gone])]
    assert hx.plan_for([hx.recognition_entry()], decisions=decisions)["skipped"] == []

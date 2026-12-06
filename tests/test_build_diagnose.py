"""Diagnose -> targeted reviser loop + refinement rubric (docs/superpowers/specs/2026-12-02-page-build-design.md,
last section). Offline, no models. Tests first: the code is written after these.

Contracts pinned (details in tests/planted_errors/build/fixtures_diagnose.py):
  pipeline/build/diagnose.py
    diagnose(round_entry, page, build_cfg, rules, settings) -> [{kind, name, cause, where, instruction, rules}]
    refinement(page, build_cfg) -> {score, sections: {key: {score, failed: [check names]}}}
  config/build.yaml: rubric {max_words 12, min_sentences 2, max_sentences 5, min_section 75};
    guidelines rows for readability, coverage, headings and the five rubric names
  loop: round report keys "diagnosis" and "refinement"; reviser input failures["diagnosis"];
    a passing round with weak sections is a candidate (one more round); report["decision"]["diagnosis"]
  command.build(): decisions step "write", action "diagnose", subject "round <n>", who "pipeline"
Assumptions where the spec leaves room (listed in the report that came with these tests):
  - scored sections = question sections + next_step; hero, faq, content-less configs are not scored;
  - weak = score strictly below rubric.min_section; words are counted as whitespace-separated tokens;
  - next_step is scored on cta_clarity (the four other checks are for question sections);
  - the name of a rubric diagnosis item is not pinned (kind "rubric", where = [section key]).
Planted errors: tests/planted_errors/build_diagnose/*.py
"""
import copy
import json
import runpy
from pathlib import Path

import pytest

from pipeline.build.guidelines import rules_for
from pipeline.checks.text import load_rules
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_diagnose as fd
from tests.test_build_command import root  # noqa: F401  (pytest fixture)
from tests.test_build_loop import BAD_NUMBER, FakeRunner

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_diagnose"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
KINDS = {"gate", "score", "rubric"}
ITEM_KEYS = {"kind", "name", "cause", "where", "instruction", "rules"}
QUESTIONS = [s["key"] for s in fx.build_cfg()["sections"] if s.get("question")]


def plant(name):
    return runpy.run_path(str(PLANT_DIR / f"{name}.py"))


def refine(page, cfg=None):
    from pipeline.build.diagnose import refinement
    return refinement(page, cfg or fd.diag_cfg())


def diag(rnd, page, cfg=None):
    from pipeline.build.diagnose import diagnose
    return diagnose(rnd, page, cfg or fd.diag_cfg(), load_rules(), fx.settings())


def named(items, name):
    return [i for i in items if i["name"] == name]


# ---------- 0. every plant says what it plants ----------

@pytest.mark.parametrize("path", PLANTS, ids=[p.stem for p in PLANTS])
def test_every_plant_starts_with_plants_and_must(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and " Must " in first, first


# ---------- 1. config/build.yaml (the real file) ----------

def test_config_rubric_numbers():
    assert fx.real_build_cfg().get("rubric") == fd.RUBRIC


@pytest.mark.parametrize("key", ["readability", "coverage", "headings", *fd.RUBRIC_NAMES])
def test_config_guideline_row_exists_in_the_docs_word_for_word(key):
    cfg = fx.real_build_cfg()
    refs = (cfg.get("guidelines") or {}).get(key)
    assert refs, f"config/build.yaml guidelines has no rows for {key}"
    rows = rules_for([key], cfg)
    assert rows and not any(r.startswith("not run") for r in rows), rows
    for ref in refs:                               # each row is in its doc, character for character
        text = (fx.ROOT / ref["doc"]).read_text(encoding="utf-8")
        assert fd.doc_row(ref["doc"], ref["contains"]) in rows
        assert ref["contains"] in text


def test_config_readability_and_answer_rows_are_the_rows_the_spec_names():
    cfg = fx.real_build_cfg()
    assert rules_for(["readability"], cfg) == [fd.STYLE_ROW]
    assert rules_for(["coverage"], cfg) == [fd.ANSWER_ROW]
    assert rules_for(["answer_first"], cfg) == [fd.ANSWER_ROW]
    assert rules_for(["headings"], cfg) == [fd.doc_row(fd.SEO_DOC, fd.HEADINGS_START)]


def test_the_style_row_is_the_real_docs_line():
    assert fd.STYLE_ROW.startswith("Short sentences, everyday words")


# ---------- 2. refinement(): the rubric ----------

def test_refinement_shape_and_sections_scored():
    r = refine(fx.good_page())
    assert set(r) == {"score", "sections"} and 0 <= r["score"] <= 100
    assert set(r["sections"]) >= set(QUESTIONS) | {"next_step"}
    assert not {"hero", "faq"} & set(r["sections"])
    for v in r["sections"].values():
        assert set(v) == {"score", "failed"} and 0 <= v["score"] <= 100 and isinstance(v["failed"], list)


def test_refinement_page_score_is_the_mean_of_the_section_scores():
    r = refine(fx.good_page())
    scores = [v["score"] for v in r["sections"].values()]
    assert r["score"] == pytest.approx(sum(scores) / len(scores), abs=0.15)


def test_known_good_page_question_sections_each_fail_exactly_one_check():
    # good_writer_output: one fact sentence per section (not scannable), cost opens with framing
    s = refine(fx.good_page())["sections"]
    for key in ("admission", "time_model", "recognition", "career"):
        assert s[key]["failed"] == ["scannable"] and s[key]["score"] == 75
    assert s["cost"]["failed"] == ["answer_first"] and s["cost"]["score"] == 75


def test_cta_clarity_is_checked_on_next_step_only():
    s = refine(fx.good_page())["sections"]
    assert "cta_clarity" not in s["next_step"]["failed"]          # one framing sentence: clear
    assert not any("cta_clarity" in v["failed"] for k, v in s.items() if k != "next_step")


def test_a_fully_good_section_scores_100():
    page = fd.page_with({"admission": [("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"]),
                                       ("Das ist der Weg ins Studium.", [])]})
    assert refine(page)["sections"]["admission"] == {"score": 100, "failed": []}


@pytest.mark.parametrize("n, fails", [(12, False), (13, True)])
def test_short_sentences_limit_is_12_words(n, fails):
    sec = refine(plant("long_sentence_13_words")["page"](n))["sections"]["time_model"]
    assert ("short_sentences" in sec["failed"]) is fails


def test_short_sentences_limit_comes_from_config():
    page = plant("long_sentence_13_words")["page"](10)
    assert "short_sentences" not in refine(page)["sections"]["time_model"]["failed"]
    assert "short_sentences" in refine(page, fd.diag_cfg(max_words=9))["sections"]["time_model"]["failed"]


@pytest.mark.parametrize("n, fails", [(1, True), (2, False), (5, False), (6, True)])
def test_scannable_is_2_to_5_sentences(n, fails):
    sents = [("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])] + [(f"Satz Nummer {i}.", [])
                                                                                  for i in range(n - 1)]
    sec = refine(fd.page_with({"admission": sents}))["sections"]["admission"]
    assert ("scannable" in sec["failed"]) is fails


def test_answer_first_needs_a_fact_sentence_first():
    bad = fd.page_with({"admission": [("Hier erfährst Du es.", []),
                                      ("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]})
    good = fd.page_with({"admission": [("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"]),
                                       ("Hier erfährst Du mehr.", [])]})
    assert "answer_first" in refine(bad)["sections"]["admission"]["failed"]
    assert "answer_first" not in refine(good)["sections"]["admission"]["failed"]


def test_concrete_fact_needs_at_least_one_fact_sentence():
    bad = fd.page_with({"admission": [("Hier erfährst Du es.", []), ("Es ist einfach.", [])]})
    assert "concrete_fact" in refine(bad)["sections"]["admission"]["failed"]
    assert "concrete_fact" not in refine(fx.good_page())["sections"]["admission"]["failed"]


def test_cta_clarity_fails_for_two_sentences_and_for_a_fact_sentence():
    p = plant("cta_two_sentences")
    assert "cta_clarity" in refine(p["page_two_sentences"]())["sections"]["next_step"]["failed"]
    assert "cta_clarity" in refine(p["page_fact_sentence"]())["sections"]["next_step"]["failed"]


def test_an_empty_question_section_never_scores_full_marks():
    page = fd.page_with({"career": []})
    sec = refine(page)["sections"].get("career")
    assert sec is None or sec["score"] < 100          # not scored, or scored low: never vacuously 100


def test_refinement_does_not_change_the_page():
    page = fx.good_page()
    before = copy.deepcopy(page)
    refine(page)
    assert page == before


# ---------- 3. diagnose(): items ----------

def test_known_good_round_has_no_diagnosis(tmp_path):
    page, rnd, result = fd.one_round(fx.good_writer_output(), tmp_path)
    assert result["status"] == "auto_released"
    assert diag(rnd, page) == []


def test_every_item_has_the_pinned_shape(tmp_path):
    page, rnd = plant("readability_long_sentences")["result"](tmp_path)
    items = diag(rnd, page)
    assert items
    for i in items:
        assert set(i) == ITEM_KEYS and i["kind"] in KINDS
        assert i["name"] and i["cause"].strip() and i["instruction"].strip()
        assert isinstance(i["where"], list) and isinstance(i["rules"], list)
        assert all(isinstance(r, str) and r.strip() for r in i["rules"])


def test_diagnose_is_pure(tmp_path):
    page, rnd = plant("readability_long_sentences")["result"](tmp_path)
    p0, r0 = copy.deepcopy(page), copy.deepcopy(rnd)
    first = diag(rnd, page)
    assert (page, rnd) == (p0, r0) and diag(rnd, page) == first


def test_a_failing_gate_gives_one_item_with_its_issues_and_sentence_ids(tmp_path):
    page, rnd, _ = fd.one_round(BAD_NUMBER, tmp_path)
    gates = [i for i in diag(rnd, page) if i["kind"] == "gate"]
    assert sorted(i["name"] for i in gates) == sorted(rnd["failed"]) and "numbers_in_facts" in rnd["failed"]
    item = named(gates, "numbers_in_facts")[0]
    issues = next(g["issues"] for g in rnd["gates"] if g["name"] == "numbers_in_facts")
    assert issues[0] in item["cause"]
    price_id = next(s["id"] for sec in page["sections"] for s in sec["sentences"]
                    if s["text"] == plant("exception_without_diagnosis")["INVENTED"])
    assert price_id in item["where"]


def test_support_item_names_the_partly_sentence(tmp_path):
    page, rnd, _ = fd.one_round(fx.good_writer_output(), tmp_path, runner_kw={"verdicts": [{4: "partly"}]})
    item = named(diag(rnd, page), "support")
    assert len(item) == 1 and item[0]["kind"] == "score" and item[0]["where"] == ["s4"]
    assert "quote" in item[0]["instruction"].lower()


def test_coverage_item_names_the_sections_and_quotes_the_answer_first_row(tmp_path):
    page, rnd, _ = fd.one_round(fx.good_writer_output(), tmp_path, runner_kw={"coverage": "partly"})
    item = named(diag(rnd, page), "coverage")
    assert len(item) == 1 and item[0]["kind"] == "score"
    assert set(item[0]["where"]) == set(QUESTIONS)
    assert "first sentence" in item[0]["instruction"].lower()
    assert item[0]["rules"] == [fd.ANSWER_ROW]


def test_readability_item_for_hard_prose(tmp_path):
    page, rnd = plant("readability_long_sentences")["result"](tmp_path)
    item = named(diag(rnd, page), "readability")
    assert len(item) == 1 and item[0]["kind"] == "score"
    assert item[0]["rules"] == [fd.STYLE_ROW]
    assert "12" in item[0]["instruction"]
    long_ids = {s["id"] for sec in page["sections"] if sec["key"] in fd.LONG_SENTENCES
                for s in sec["sentences"]}
    allowed = set(fd.LONG_SENTENCES) | long_ids
    assert len(item[0]["where"]) == 3 and set(item[0]["where"]) <= allowed   # the 3 hardest paragraphs


def test_no_readability_item_when_the_prose_is_easy(tmp_path):
    page, rnd, _ = fd.one_round(fx.good_writer_output(), tmp_path)
    assert rnd["readability"]["prose_score"] >= 60 and not named(diag(rnd, page), "readability")


def test_keyword_items_name_the_missing_keywords_and_carry_rules(tmp_path):
    page, rnd, _ = fd.one_round(fx.keyword_poor_writer_output(), tmp_path, keyword_map=fx.keyword_loop_map,
                                cfg=fx.kw_build_cfg())
    items = diag(rnd, page, fx.kw_build_cfg())
    kw = [i for i in items if i["name"] == "keyword_fit"]
    assert kw and any("Zugang" in i["cause"] for i in kw)
    placement = named(items, "keyword_placement")
    assert placement and placement[0]["kind"] == "gate"


def test_weak_section_gives_a_rubric_item_with_the_answer_first_row(tmp_path):
    page, rnd = plant("answer_first_framing_first")["result"](tmp_path)
    assert rnd["failed"] == []                      # the page itself is green: only the rubric speaks
    sec = refine(page)["sections"]["cost"]
    assert {"answer_first", "concrete_fact"} <= set(sec["failed"]) and sec["score"] < 75
    items = [i for i in diag(rnd, page) if i["kind"] == "rubric"]
    assert [i["where"] for i in items] == [["cost"]]
    assert "answer_first" in items[0]["cause"] and "concrete_fact" in items[0]["cause"]
    assert fd.ANSWER_ROW in items[0]["rules"]


def test_a_section_exactly_at_min_section_is_not_weak(tmp_path):
    page, rnd, _ = fd.one_round(fd.framing_first_output(), tmp_path)
    assert refine(page)["sections"]["admission"] == {"score": 75, "failed": ["answer_first"]}
    assert not [i for i in diag(rnd, page) if i["kind"] == "rubric"]
    stricter = fd.diag_cfg(min_section=76)
    assert [i["where"] for i in diag(rnd, page, stricter) if i["kind"] == "rubric"]


def test_min_section_decides_which_sections_are_weak(tmp_path):
    page, rnd, _ = fd.one_round(fx.good_writer_output(), tmp_path)
    weak = {w for i in diag(rnd, page, fd.diag_cfg(min_section=76)) if i["kind"] == "rubric"
            for w in i["where"]}
    assert {"admission", "cost", "time_model", "recognition", "career"} <= weak


def test_missing_guideline_row_or_doc_is_sent_as_not_run(tmp_path):
    p = plant("missing_guideline_row")
    for label, (page, rnd, cfg, doc) in p["result"](tmp_path).items():
        item = named(diag(rnd, page, cfg), "readability")[0]
        assert item["rules"] == [f"not run: rule '{p['MISSING_ROW']}' not found in {doc}"], label


def test_a_found_row_is_never_reported_as_not_run(tmp_path):
    page, rnd = plant("readability_long_sentences")["result"](tmp_path)
    assert not any(r.startswith("not run") for i in diag(rnd, page) for r in i["rules"])


# ---------- 4. the loop ----------

def test_every_round_report_has_diagnosis_and_refinement(tmp_path):
    result = fd.run_loop(FakeRunner(), tmp_path)
    rnd = result["report"]["rounds"][0]
    assert rnd["diagnosis"] == [] and set(rnd["refinement"]) == {"score", "sections"}
    assert rnd["refinement"] == refine(result["page"])


def test_the_rubric_does_not_change_the_score(tmp_path):
    result = fd.run_loop(FakeRunner(), tmp_path)
    sc = result["report"]["rounds"][0]["score"]
    assert set(sc) == {"quality", "seo", "not_run", "keyword_fit", "total", "parts"}
    assert sc["total"] == pytest.approx(0.7 * sc["quality"] + 0.3 * sc["seo"], abs=0.15)


def test_the_reviser_gets_each_rounds_diagnosis(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = fd.run_loop(runner, tmp_path, max_rounds=3)
    rounds = result["report"]["rounds"]
    assert runner.count("reviser") == 2
    for k in (0, 1):
        sent = fd.reviser_diagnosis(runner, k)
        assert sent and sent == json.loads(json.dumps(rounds[k]["diagnosis"]))
        assert "numbers_in_facts" in [i["name"] for i in sent]


def test_a_passing_round_with_a_weak_section_gets_one_more_round(tmp_path):
    runner, result = plant("weak_but_passing_round_stops")["result"](tmp_path)
    rounds = result["report"]["rounds"]
    assert rounds[0]["failed"] == [] and rounds[0]["score"]["total"] >= fx.settings()["target_score"]
    assert rounds[0]["refinement"]["sections"]["cost"]["score"] < 75
    assert result["status"] == "auto_released" and result["report"]["passed_round"] == 2
    assert runner.count("reviser") == 1
    sent = fd.reviser_diagnosis(runner)
    assert [i["where"] for i in sent if i["kind"] == "rubric"] == [["cost"]]
    assert not [i for i in rounds[1]["diagnosis"] if i["kind"] == "rubric"]


def test_a_known_good_page_still_releases_in_round_1_without_the_reviser(tmp_path):
    runner = FakeRunner()
    result = fd.run_loop(runner, tmp_path)
    assert result["report"]["passed_round"] == 1 and runner.count("reviser") == 0


def test_a_page_that_stays_weak_is_released_not_an_exception_and_stops_spending(tmp_path):
    # code review 2026-12-02: a round that fixes nothing ends the loop (no more spend)
    runner = FakeRunner(writer_outputs=[fd.weak_cost_output()], reviser_outputs=[fd.weak_cost_output()])
    result = fd.run_loop(runner, tmp_path, max_rounds=3)
    # the same failures again: another approach, then it stops (job 1, the user 2026-12-06), and
    # the best page is released with the weak section open
    assert result["status"] == "auto_released" and runner.count("reviser") == 2
    assert result["report"]["passed_round"] == 3        # equal pages: the latest is kept


def test_a_weak_section_is_patched_and_the_unflagged_head_keeps_its_keywords(tmp_path):
    extra = fx.keyword_entry(fx.KW_NEVER_ON_PAGE, "head")
    km = lambda: fx.keyword_map_primary([extra])          # noqa: E731
    r1 = fd.weak_cost_output()
    r1["title"] = "Testprogramm studieren: Raumfahrttechnik"     # round 1: all keywords, one weak section
    runner = FakeRunner(writer_outputs=[r1], reviser_outputs=[fx.good_writer_output()])
    result = fd.run_loop(runner, tmp_path, keyword_map=km, max_rounds=2)
    rounds = result["report"]["rounds"]
    assert rounds[0]["failed"] == [] and rounds[0]["refinement"]["sections"]["cost"]["score"] < 75
    assert runner.count("reviser") == 1                    # the weak round did not release at once
    # the reviser patched the weak section only: the title (not flagged) kept its keyword
    assert result["status"] == "auto_released" and result["report"]["passed_round"] == 2
    assert result["page"]["title"] == r1["title"]


def test_an_exception_carries_the_kept_rounds_diagnosis(tmp_path):
    runner, result = plant("exception_without_diagnosis")["result"](tmp_path)
    report = result["report"]
    assert result["status"] == "exception"
    kept = report["rounds"][report["kept_round"] - 1]["diagnosis"]
    assert kept and report["decision"]["diagnosis"] == [{"name": i["name"], "cause": i["cause"]}
                                                          for i in kept]
    assert "numbers_in_facts" in [i["name"] for i in report["decision"]["diagnosis"]]


# ---------- 5. the plant that improves without outside input ----------

def test_smart_reviser_helper_only_helps_with_the_row():
    row_item = {"name": "readability", "rules": [fd.STYLE_ROW]}
    assert fd.helped_by_readability_diagnosis(json.dumps({"failures": {"diagnosis": [row_item]}}))
    for failures in ({}, {"diagnosis": []}, {"diagnosis": [{"name": "readability", "rules": []}]},
                     {"diagnosis": [{"name": "support", "rules": [fd.STYLE_ROW]}]},
                     {"diagnosis": [{"name": "readability", "rules": ["Short sentences"]}]}):
        assert not fd.helped_by_readability_diagnosis(json.dumps({"failures": failures}))


def test_page_improves_and_releases_without_outside_input(tmp_path):
    runner, result = plant("improves_without_outside_input")["result"](tmp_path)
    rounds = result["report"]["rounds"]
    assert result["status"] == "auto_released", result["report"]["decision"]
    assert result["report"]["passed_round"] == 2 and runner.count("reviser") == 1
    assert runner.helped == [True]
    assert rounds[1]["score"]["parts"]["readability"] > rounds[0]["score"]["parts"]["readability"]
    assert rounds[1]["readability"]["prose_score"] > rounds[0]["readability"]["prose_score"]
    assert rounds[1]["refinement"]["score"] > rounds[0]["refinement"]["score"]


def test_the_reviser_input_holds_the_instruction_and_the_row_word_for_word(tmp_path):
    runner, result = plant("improves_without_outside_input")["result"](tmp_path)
    user = next(c["user"] for c in runner.calls if c["role"] == "reviser")
    item = named(json.loads(user)["failures"]["diagnosis"], "readability")[0]
    assert item["instruction"].strip() and fd.STYLE_ROW in item["rules"]
    assert item["instruction"] == named(result["report"]["rounds"][0]["diagnosis"], "readability")[0]["instruction"]
    assert fd.STYLE_ROW in user


# ---------- 6. command.build(): the decision log ----------

def decisions_of(root_):
    path = root_ / "data/decisions/testprogramm.jsonl"
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] \
        if path.exists() else []
    return [d for d in rows if d["action"] == "diagnose"]


def test_build_logs_one_diagnose_decision_per_round_with_a_diagnosis(root):
    from pipeline.build.command import build
    code, _ = build("testprogramm", plant("diagnosis_not_logged")["runner"](), root=root)
    report = json.loads((root / "data/pages/testprogramm/report.json").read_text(encoding="utf-8"))
    with_items = [r["round"] for r in report["rounds"] if r["diagnosis"]]
    assert code == 0 and with_items == [1]
    logged = decisions_of(root)
    assert [d["subject"] for d in logged] == ["round 1"]
    d = logged[0]
    assert (d["step"], d["who"]) == ("write", "pipeline")
    assert "\n" not in d["reason"] and "readability" in d["reason"]
    assert isinstance(d["evidence"], dict) and "readability" in json.dumps(d["evidence"])


def test_build_logs_nothing_for_a_page_without_a_diagnosis(root):
    from pipeline.build.command import build
    assert build("testprogramm", FakeRunner(), root=root)[0] == 0
    assert decisions_of(root) == []


def test_the_rationale_lists_the_diagnose_decisions(root):
    from pipeline.build.command import build
    build("testprogramm", plant("diagnosis_not_logged")["runner"](), root=root)
    rationale = json.loads((root / "data/pages/testprogramm/rationale.json").read_text(encoding="utf-8"))
    rows = [r for r in rationale["decisions"] if isinstance(r, dict) and r.get("action") == "diagnose"]
    assert [r["subject"] for r in rows] == ["round 1"] and rows[0]["step"] == "write"
    assert rows[0]["reason"] == decisions_of(root)[0]["reason"]


def test_an_exception_build_logs_the_diagnosis_too(root):
    from pipeline.build.command import build
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    code, _ = build("testprogramm", runner, root=root)
    report = json.loads((root / "data/pages/testprogramm/report.json").read_text(encoding="utf-8"))
    assert code == 1 and report["decision"]["diagnosis"]
    assert [d["subject"] for d in decisions_of(root)] == [f"round {r['round']}" for r in report["rounds"]]



# ---------- code-reviewer findings (2026-12-02) ----------

def test_code_owned_items_are_not_sent_to_the_reviser(tmp_path):
    from pipeline.build.loop import build_page
    cfg = fd.diag_cfg()
    cfg["diagnose"] = {"code_owned": ["numbers_in_facts"]}   # pretend: code-built
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    extra = fx.keyword_entry(fx.KW_NEVER_ON_PAGE, "head")   # something the reviser CAN fix
    result = fd.run_loop(runner, tmp_path, cfg=cfg, max_rounds=2,
                         keyword_map=lambda: fx.keyword_map_primary([extra]))
    assert "numbers_in_facts" in [i["name"] for i in result["report"]["rounds"][0]["diagnosis"]]
    assert "numbers_in_facts" not in [i["name"] for i in fd.reviser_diagnosis(runner)]


def test_config_lists_the_code_owned_checks():
    assert {"headings", "page_design", "one_primary_cta"} <= set(
        fx.real_build_cfg()["diagnose"]["code_owned"])


def test_refinement_score_is_none_when_nothing_is_scored():
    page = fd.page_with({k: [] for k in QUESTIONS})
    page["sections"] = [s for s in page["sections"] if s["key"] != "next_step"]
    assert refine(page)["score"] is None


def test_a_rebuild_with_the_same_diagnosis_logs_nothing_new(root):
    from pipeline.build.command import build
    build("testprogramm", plant("diagnosis_not_logged")["runner"](), root=root)
    build("testprogramm", plant("diagnosis_not_logged")["runner"](), root=root)
    assert [d["subject"] for d in decisions_of(root)] == ["round 1"]

"""Every failed check carries what the agents tried, why they couldn't fix it, and ONE thing the
user can do, with its button (the user, 2026-12-02: "you are here to make conscious content
decisions"). A check the pipeline can fix itself never reaches the user unfixed: a writer-owned
check is only open after every round was spent on it. And the rationale says per section what
was chosen and why (facts, keywords, guidelines)."""
import pytest

from pipeline.build.open_checks import open_checks
from tests.planted_errors.build import fixtures as fx

CFG = fx.real_build_cfg()


def rnd(n, gates, agent=None):
    return {"round": n, "agent": agent or ("writer" if n == 1 else "reviser"),
            "gates": [{"name": k, "status": st, "issues": issues} for k, st, issues in gates]}


def report(rounds, **extra):
    return {"rounds": rounds, "kept_round": len(rounds), "status": "exception",
            "keywords_skipped": [], "decision": {"top_fact_gaps": []}, **extra}


def by_name(items):
    return {i["name"]: i for i in items}


def test_a_released_page_with_nothing_failing_has_no_open_check():
    r = report([rnd(1, [("claims_cited", "pass", [])])], status="auto_released", passed_round=1)
    assert open_checks(r, CFG, max_rounds=3) == []


def test_a_writer_check_says_what_each_round_tried_and_what_changed():
    r = report([rnd(1, [("tone_voice", "fail", ["a", "b", "c"])]),
                rnd(2, [("tone_voice", "fail", ["a", "b"])]),
                rnd(3, [("tone_voice", "fail", ["No jargon (judge): 'ganzheitlich'"])])])
    item = by_name(open_checks(r, CFG, max_rounds=3))["tone_voice"]
    assert item["group"] == "Tone & voice" and item["owner"] == "writer"
    assert [t["issues"] for t in item["tried"]] == [3, 2, 1]
    assert [t["agent"] for t in item["tried"]] == ["writer", "reviser", "reviser"]
    assert "3 → 2 → 1" in item["changed"]
    assert "3 round" in item["why_not_fixed"] and "ganzheitlich" in item["why_not_fixed"]
    assert item["user_action"]["label"] and item["user_action"]["button"]


def test_plant_a_writer_check_open_while_rounds_remain_is_flagged_as_a_pipeline_error():
    """Fixable by the pipeline, but it stopped early: that must never reach the user as theirs."""
    r = report([rnd(1, [("tone_voice", "fail", ["x"])])])
    item = by_name(open_checks(r, CFG, max_rounds=3))["tone_voice"]
    assert item["owner"] == "pipeline_error" and "stopped after 1 of 3" in item["why_not_fixed"]


def test_a_price_gap_asks_for_the_iu_page_or_accepting_the_gap():
    r = report([rnd(1, [("top_facts", "fail", ["price: gap"])])],
               decision={"top_fact_gaps": ["price"]})
    item = by_name(open_checks(r, CFG, max_rounds=3))["top_facts"]
    assert item["owner"] == "facts" and "price" in item["why_not_fixed"]
    assert item["user_action"] == {"label": "Upload the IU page that shows the price",
                                   "button": "upload_source"}
    assert item["also"] == [{"label": "Accept as gap", "button": "accept_gap"}]


def test_a_keyword_minimum_says_why_each_missing_keyword_was_not_placed():
    r = report([rnd(1, [("keyword_minimum", "fail", ["keywords below minimum (50 % < 75 %)"])])],
               keywords_skipped=[{"keyword": "testprogramm kosten", "section": "cost",
                                  "reason": "no fact: section 'cost' has no usable fact"}],
               keywords_missing=["testprogramm online"])
    item = by_name(open_checks(r, CFG, max_rounds=1))["keyword_minimum"]
    why = {k["keyword"]: k["why"] for k in item["keywords"]}
    assert "no usable fact" in why["testprogramm kosten"]
    assert "reviser" in why["testprogramm online"]
    assert item["user_action"]["button"]


def test_a_code_owned_check_says_the_reviser_cannot_change_it():
    r = report([rnd(1, [("headings", "fail", ["h2 too long"])])])
    item = by_name(open_checks(r, CFG, max_rounds=3))["headings"]
    assert item["owner"] == "code" and "built by code" in item["why_not_fixed"]


def test_unmet_readability_is_an_open_check_with_its_scores():
    r = report([rnd(1, []), rnd(2, [])], status="auto_released", passed_round=2,
               readability_unmet={"score": 48.0, "target": 60, "tried": [
                   {"round": 1, "score": 40.0}, {"round": 2, "score": 48.0}], "why": "x"})
    item = by_name(open_checks(r, CFG, max_rounds=2))["readability"]
    assert item["group"] == "Readability" and "40 → 48" in item["changed"]
    assert item["user_action"]["button"] == "accept_readability"


def test_not_run_checks_are_open_too_and_say_what_input_is_missing():
    r = report([rnd(1, [("keyword_fit", "not_run", ["not run: no keyword map for this page"])])])
    item = by_name(open_checks(r, CFG, max_rounds=3))["keyword_fit"]
    assert item["status"] == "not_run" and "no keyword map" in item["why_not_fixed"]


def test_every_check_in_a_group_has_an_owner_and_a_user_action_in_config():
    fixes = CFG["check_fixes"]
    members = [m for g in CFG["check_groups"] for c in g["checks"] for m in CFG["checks"][c]["members"]]
    for name in members:
        if True:
            assert name in fixes, name
            assert fixes[name]["owner"] in ("writer", "code", "facts", "keywords", "measure",
                                            "pipeline")
            assert fixes[name]["action"]["label"] and fixes[name]["action"]["button"]


# ---------- end to end ----------

def test_the_build_report_carries_open_checks(tmp_path):
    from tests.test_build_loop import FakeRunner, run
    result = run(FakeRunner(), tmp_path=tmp_path, keyword_map=None)    # keyword checks not run
    items = by_name(result["report"]["open_checks"])
    assert "keyword_fit" in items and items["keyword_fit"]["user_action"]["button"]


def test_a_blocked_release_hands_the_open_checks_to_the_inbox_card(tmp_path):
    import json
    from pipeline.create import create_page
    from pipeline.decisions import load_decisions, open_exceptions
    pages = tmp_path / "pages" / "x"
    pages.mkdir(parents=True)

    def runner(step, args):
        if step == "write":
            (pages / "report.json").write_text(json.dumps({
                "status": "exception", "decision": {"status": "exception", "reason": "r"},
                "rounds": [], "open_checks": [{"name": "top_facts", "user_action": {
                    "label": "Upload the IU page that shows the price",
                    "button": "upload_source"}}]}), encoding="utf-8")
        return 0, ""
    create_page("x", runner=runner, built={s: True for s in
                                           ("research", "facts", "images", "seo", "write")},
                decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages")
    card = next(e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
                if e["exception_kind"] == "release_blocked")
    assert card["evidence"]["open_checks"][0]["user_action"]["button"] == "upload_source"


# ---------- rationale: per section, what was chosen and why ----------

def test_each_section_row_names_its_facts_keywords_and_guidelines(tmp_path):
    from pipeline.build.rationale import build_rationale
    from tests.test_build_loop import FakeRunner, run
    result = run(FakeRunner(), tmp_path=tmp_path)
    r = build_rationale("testprogramm", result["report"], result["page"], fx.fact_doc(),
                        fx.keyword_map_primary(), [], fx.legacy_build_cfg(), fx.settings())
    rows = {x["section"]: x for x in r["sections"] if isinstance(x, dict)}
    adm = rows["admission"]
    assert adm["chosen"]["facts"] and all(f["quote"] for f in adm["chosen"]["facts"])
    assert "abitur" in [k.lower() for k in adm["chosen"]["keywords"]]
    assert adm["chosen"]["guidelines"] and not any(g.startswith("not run")
                                                   for g in adm["chosen"]["guidelines"])
    assert rows["next_step"]["chosen"]["guidelines"]


# ---------- review fixes ----------

def test_a_released_page_with_a_non_blocking_writer_check_is_not_a_pipeline_error():
    r = report([rnd(1, [("keyword_fit", "fail", ["kw x missing"])])], passed_round=1,
               decision={"status": "auto_released", "top_fact_gaps": []})
    r.pop("status")                          # the loop keeps the status in decision only
    item = by_name(open_checks(r, CFG, max_rounds=3))["keyword_fit"]
    assert item["owner"] != "pipeline_error" and "released" in item["why_not_fixed"]


def test_plant_an_exception_kept_early_is_a_pipeline_error_via_the_decision():
    r = report([rnd(1, [("tone_voice", "fail", ["x"])])],
               decision={"status": "exception", "top_fact_gaps": []})
    r.pop("status")
    assert by_name(open_checks(r, CFG, max_rounds=3))["tone_voice"]["owner"] == "pipeline_error"


def test_a_plain_string_skipped_keyword_does_not_crash():
    r = report([rnd(1, [("keyword_minimum", "fail", ["below"])])],
               keywords_skipped=["kw a"], keywords_missing=[])
    item = by_name(open_checks(r, CFG, max_rounds=1))["keyword_minimum"]
    assert item["keywords"][0]["keyword"] == "kw a"


# ---------- honest actions (Control relaying IU · 1–3, 2026-12-03) ----------

def test_keyword_placement_says_it_reruns_create_page():
    act = CFG["check_fixes"]["keyword_placement"]["action"]
    assert act["button"] == "run_keywords" and "Create page" in act["label"]


def test_plant_no_proof_on_page_is_a_pipeline_error_never_a_rebuild():
    """Rebuild reproduces it (the template puts proof on the page): not the user's to fix."""
    assert CFG["check_fixes"]["no_proof_on_page"]["action"]["button"] != "rebuild"
    r = report([rnd(1, [("no_proof_on_page", "fail", ["source URL in the page"])])])
    item = by_name(open_checks(r, CFG, max_rounds=1))["no_proof_on_page"]
    assert item["owner"] == "pipeline_error" and "pipeline bug" in item["why_not_fixed"]
    assert item["user_action"]["button"] == "report_bug"

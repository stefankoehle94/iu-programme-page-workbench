"""The stop card never says "Rebuild fixes it" for a finding a rebuild cannot fix (Control
2026-12-07, the Soziale Arbeit rebuild: "Nothing to decide: click Rebuild and the reviser fixes
it", yet the only way out was "Edit the style rule"). The recommendation is always one of the
card's own ways out."""
from app import advice, exception_view
from pipeline.build.open_checks import open_checks
from pipeline.build.stop_card import recommendation, stop_card
from tests.planted_errors.build import fixtures as fx

CFG = fx.real_build_cfg()
REBUILD = {"label": "Rebuild the page", "button": "rebuild"}
STYLE_RULE = {"label": "Edit the style rule", "button": "edit_rule"}


def item(name="tone_voice", action=STYLE_RULE, **kw):
    return {"name": name, "status": "fail", "owner": "writer", "user_action": dict(action),
            "also": [], "why_not_fixed": "6 round(s) of revising", **kw}


def test_plant_an_edit_rule_way_out_is_never_recommended_as_a_rebuild():
    rec = recommendation(item())
    assert rec["button"] == "edit_rule" and rec["label"] == "Edit the style rule"
    assert "click Rebuild" not in rec["text"] and "reviser fixes it" not in rec["text"]
    assert "Edit the style rule" in rec["text"] and "Rebuild would not fix it" in rec["text"]


def test_plant_a_check_the_loop_already_failed_to_fix_is_not_a_plain_rebuild():
    rec = recommendation(item("numbers_in_facts", REBUILD, stalled=True))
    assert "Nothing to decide" not in rec["text"] and "fixes it" not in rec["text"]
    assert rec["button"] == "rebuild" and "already tried" in rec["text"]


def test_plant_a_fix_the_facts_tier_blocks_names_what_it_breaks():
    rec = recommendation(item(stalled=True, blocked_by="facts_allowed"))
    assert "facts_allowed" in rec["text"] and rec["button"] == "edit_rule"
    assert "click Rebuild" not in rec["text"]


def test_a_fresh_failure_is_still_a_plain_rebuild():
    rec = recommendation(item("numbers_in_facts", REBUILD))
    assert rec["text"] == "Nothing to decide: click Rebuild and the reviser fixes it."


def test_the_advice_of_a_failed_row_follows_its_own_button():
    row = {"name": "tone_voice", "status": "fail", "issues": ["Jargon (judge): 'Kompetenzen'"],
           "open": item()}
    a = advice.for_check(row, [], {}, research=None)
    assert a["button"] == "edit_rule" and "click Rebuild" not in a["recommendation"]
    assert "Edit the style rule" in a["recommendation"]


def test_the_exception_card_does_not_send_an_unfixable_check_to_rebuild():
    exc = {"exception_kind": "open_checks", "reason": "no pass",
           "evidence": {"open_checks": [item()]}}
    a = exception_view._advice(exc, [], {}, {})
    assert "click Rebuild" not in a["recommendation"] and "Edit the style rule" in a["recommendation"]
    exc["evidence"]["open_checks"] = [item("numbers_in_facts", REBUILD)]
    assert "click Rebuild" in exception_view._advice(exc, [], {}, {})["recommendation"]


def _rnd(n, st="fail"):
    return {"round": n, "agent": "writer" if n == 1 else "reviser",
            "gates": [{"name": "tone_voice", "status": st, "issues": ["x"]}]}


def test_open_checks_marks_a_check_the_loop_gave_up_on_as_stalled():
    report = {"rounds": [_rnd(1), _rnd(2), _rnd(3)], "kept_round": 3, "status": "exception",
              "stopped": "no progress: the same failures again after another approach (tone_voice)",
              "keywords_skipped": [], "decision": {"top_fact_gaps": []},
              "escalation": {"conflict": {"fixed": "tone_voice", "broke": "facts_allowed",
                                          "result": "reverted", "round": 3}}}
    [it] = [i for i in open_checks(report, CFG, max_rounds=6) if i["name"] == "tone_voice"]
    assert it["stalled"] and it["blocked_by"] == "facts_allowed"


def test_a_check_open_after_one_round_is_not_stalled():
    report = {"rounds": [_rnd(1)], "kept_round": 1, "status": "exception", "keywords_skipped": [],
              "decision": {"top_fact_gaps": []}}
    [it] = open_checks(report, CFG, max_rounds=6)
    assert not it.get("stalled")


def test_the_stop_card_carries_the_recommendation_of_its_one_action():
    report = {"rounds": [_rnd(1), _rnd(2)], "kept_round": 2, "status": "exception",
              "stopped": "no progress: the same failures again after another approach (tone_voice)",
              "keywords_skipped": [], "decision": {"top_fact_gaps": []},
              "open_checks": [item(stalled=True)]}
    card = stop_card(report, CFG)
    assert card["action"]["button"] == "edit_rule"
    assert "click Rebuild" not in card["recommendation"]
    assert card["open"][0]["recommendation"] == card["recommendation"]


def test_plant_a_pipeline_bug_is_reported_never_rebuilt():
    rec = recommendation(item("no_proof_on_page", REBUILD, owner="pipeline_error"))
    assert rec["button"] == "report_bug" and "Report it" in rec["text"]
    assert "click Rebuild" not in rec["text"]


def test_plant_a_check_that_did_not_run_says_run_it_again_not_a_rebuild_cannot_fix_it():
    rec = recommendation(item("no_unsupported", STYLE_RULE, status="not_run"))
    assert rec["button"] == "rebuild" and "did not run" in rec["text"]
    assert "would not fix it" not in rec["text"] and "Edit the style rule" not in rec["text"]


def test_the_readability_item_built_after_the_rounds_ran_out_is_stalled():
    report = {"rounds": [_rnd(1, "pass")], "kept_round": 1, "status": "exception",
              "keywords_skipped": [], "decision": {"top_fact_gaps": []},
              "readability_unmet": {"score": 40.0, "target": 50, "tried": [{"round": 1, "score": 40.0}],
                                    "hardest": []}}
    [it] = [i for i in open_checks(report, CFG, max_rounds=1) if i["name"] == "readability"]
    assert it["stalled"] is True

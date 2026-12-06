"""The user's plan (2026-12-03), items 3 and 7: every open check is routed to whoever can fix
it (writing → the reviser, a missing fact → Facts research, code/template → the pipeline
team); only a source/host approval or spend reaches the user. When the loop stops without a
release: ONE card with what each round tried, why it stopped, and one action with its button."""
from pipeline.build.inputs import load_build_config
from pipeline.build.stop_card import route, stop_card
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import BAD_NUMBER, FakeRunner, run

CFG = load_build_config()


def test_routing_in_config_covers_every_owner():
    owners = {f["owner"] for f in CFG["check_fixes"].values()}
    assert owners <= set(CFG["routing"]), owners - set(CFG["routing"])
    assert CFG["routing"]["writer"] == "reviser" and CFG["routing"]["facts"] == "facts_research"


def test_route_of_an_open_check():
    assert route({"owner": "writer"}, CFG) == "reviser"
    assert route({"owner": "facts"}, CFG) == "facts_research"
    assert route({"owner": "pipeline_error"}, CFG) == "pipeline_team"


def test_released_page_has_no_stop_card(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)
    assert result["status"] == "auto_released" and "stop_card" not in result["report"]


def test_plant_stopped_page_gets_one_card_with_rounds_reason_and_one_action(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = run(runner, tmp_path=tmp_path, max_rounds=6)
    card = result["report"]["stop_card"]
    assert [r["round"] for r in card["rounds"]] == [1, 2, 3]
    assert all("numbers_in_facts" in r["failed"] for r in card["rounds"])
    assert "no progress" in card["stopped"]
    assert card["action"]["label"] and card["action"]["button"]
    assert card["routes"]["numbers_in_facts"] == "reviser"


def test_writer_check_open_after_a_no_progress_stop_is_not_a_pipeline_error(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = run(runner, tmp_path=tmp_path, max_rounds=6)
    item = next(i for i in result["report"]["open_checks"] if i["name"] == "numbers_in_facts")
    assert item["owner"] == "writer" and "no progress" in item["why_not_fixed"]


def test_a_missing_fact_is_routed_to_facts_and_the_action_is_the_source(tmp_path):
    doc = fx.fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f["field"] != "price"]
    result = run(FakeRunner(), doc=doc, tmp_path=tmp_path)
    card = result["report"]["stop_card"]
    assert card["routes"]["top_facts"] == "facts_research"
    assert card["action"]["button"] in ("upload_source", "accept_gap")      # a source: the user's


def test_the_create_page_card_carries_the_stop_card(tmp_path):
    from tests.test_create import FakeRunner as CreateRunner, go, report
    from pipeline.decisions import load_decisions, open_exceptions
    card = {"title": "Not released", "stopped": "no progress in 2 rounds after round 1",
            "rounds": [{"round": 1}], "routes": {}, "action": {"label": "x", "button": "rebuild"}}
    report(tmp_path, "exception", "no pass", kept_round=1, rounds=[{"round": 1, "failed": ["du"]}],
           stopped=card["stopped"], stop_card=card)
    go(tmp_path, CreateRunner({"write": 1}))
    ex = open_exceptions(load_decisions(tmp_path / "dec", "x"))[0]
    assert ex["evidence"]["stop_card"] == card


def test_the_rounds_of_the_card_compare_with_the_last_kept_round_not_a_reverted_one():
    rep = {"rounds": [{"round": 1, "failed": ["a", "b"]},
                      {"round": 2, "failed": ["a", "b", "c"], "rejected": "broke c"},
                      {"round": 3, "failed": ["a"]}]}
    from pipeline.build.stop_card import _rounds
    got = _rounds(rep)
    assert got[1]["new"] == ["c"] and got[1]["rejected"]
    assert got[2]["fixed"] == ["b"] and got[2]["new"] == []      # against round 1, not round 2

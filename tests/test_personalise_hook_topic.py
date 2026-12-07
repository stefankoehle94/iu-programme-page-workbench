"""Task V1: the judge says, per alternative hook, whether it speaks to its interest's topic; the
gate `hook_matches_interest` reads those verdicts. Planted error: a cost hook about flexibility.
A missing verdict is "not run", never a pass; a failing alternative is soft (dropped, never
blocks); the default hook ("the programme in general") is always applicable. Fakes only."""
import copy
import json

from jsonschema import Draft202012Validator

from pipeline.build.agents import JUDGE_SCHEMA
from pipeline.build.gates import status
from pipeline.build.loop import _complete_judge, _failed_hooks, _judge_payload
from pipeline.personalise.checks import check_hook_matches_interest
from tests.test_personalise_hooks import CFG, CLEAN, _page

COST_BAD = "Studiere flexibel, wann und wo es zu Dir passt."


def _judge(topics=None, hooks=("default", "no_abitur", "cost")):
    """A judge answer with a framing verdict per hook and a topic verdict for the alternatives
    (topics: interest -> on_topic | off_topic | None = no verdict)."""
    topics = topics or {}
    sents = []
    for name in hooks:
        v = {"id": f"hook:{name}", "verdict": "framing_ok", "reason": "ok"}
        if name != "default" and topics.get(name, "on_topic") is not None:
            v["topic"] = topics.get(name, "on_topic")
        sents.append(v)
    return {"sentences": sents, "coverage": []}


# ---------- the check ----------

def test_planted_cost_hook_about_flexibility_fails_and_names_the_hook():
    page = _page(dict(CLEAN, cost=COST_BAD))
    judge = _judge({"cost": "off_topic"})
    judge["sentences"][2]["reason"] = "talks about flexibility, not about cost"
    res = check_hook_matches_interest(page, judge)
    assert status(res) == "fail" and res.kind == "gate" and res.name == "hook_matches_interest"
    assert any("hook:cost" in i and "flexibility" in i for i in res.issues)
    assert not any("hook:no_abitur" in i for i in res.issues)


def test_known_good_hooks_pass():
    res = check_hook_matches_interest(_page(CLEAN), _judge())
    assert status(res) == "pass" and res.issues == []


def test_missing_topic_verdict_is_not_run_never_a_pass():
    res = check_hook_matches_interest(_page(CLEAN), _judge({"cost": None}))
    assert status(res) == "not_run" and "hook:cost" in " ".join(res.issues)


def test_no_judge_answer_is_not_run():
    assert status(check_hook_matches_interest(_page(CLEAN), None)) == "not_run"


def test_a_failing_hook_wins_over_a_missing_verdict():
    res = check_hook_matches_interest(_page(CLEAN), _judge({"cost": "off_topic", "no_abitur": None}))
    assert status(res) == "fail" and any("hook:cost" in i for i in res.issues)


def test_default_hook_is_always_applicable_and_a_default_only_page_is_not_run():
    page = {"hero": {"hook": {"text": CLEAN["default"]}}}
    res = check_hook_matches_interest(page, _judge(hooks=("default",)))
    assert status(res) == "not_run"        # nothing alternative to look at: no pass by default
    # a verdict on the default hook (even off topic) is not read
    res = check_hook_matches_interest(_page(CLEAN), {"sentences": [
        {"id": "hook:default", "verdict": "framing_ok", "reason": "x", "topic": "off_topic"},
        {"id": "hook:no_abitur", "verdict": "framing_ok", "reason": "x", "topic": "on_topic"},
        {"id": "hook:cost", "verdict": "framing_ok", "reason": "x", "topic": "on_topic"}]})
    assert status(res) == "pass"


def test_a_garbled_topic_value_is_not_a_pass():
    judge = _judge()
    judge["sentences"][2]["topic"] = "maybe"
    assert status(check_hook_matches_interest(_page(CLEAN), judge)) == "not_run"


# ---------- schema and payload ----------

def test_judge_schema_accepts_a_topic_verdict_and_keeps_it_optional():
    ok = {"tone": [], "coverage": [], "sentences": [
        {"id": "hook:cost", "verdict": "framing_ok", "reason": "x", "topic": "off_topic"}]}
    assert not list(Draft202012Validator(JUDGE_SCHEMA).iter_errors(ok))
    del ok["sentences"][0]["topic"]
    assert not list(Draft202012Validator(JUDGE_SCHEMA).iter_errors(ok))
    ok["sentences"][0]["topic"] = "sideways"
    assert list(Draft202012Validator(JUDGE_SCHEMA).iter_errors(ok))


def test_judge_payload_gives_each_alternative_hook_its_interest_topic():
    items = {i["id"]: i for i in _judge_payload(_page(CLEAN), {}, {})["sentences"]
             if str(i["id"]).startswith("hook:")}
    assert items["hook:cost"]["interest_topic"] == "what it costs and how to fund it"
    assert items["hook:no_abitur"]["interest_topic"] == "studying without Abitur"
    assert "interest_topic" not in items["hook:default"]


def test_topic_verdict_survives_complete_judge():
    page = _page(CLEAN)
    judge = {"sentences": [{"id": "title", "verdict": "framing_ok", "reason": "x"},
                           {"id": "meta_description", "verdict": "framing_ok", "reason": "x"}]
             + _judge({"cost": "off_topic"})["sentences"], "coverage": []}
    out = {v["id"]: v for v in _complete_judge(judge, page)["sentences"]}
    assert out["hook:cost"]["topic"] == "off_topic"


# ---------- soft: a failing alternative is dropped, never blocks ----------

def test_failed_hooks_sees_an_off_topic_alternative_but_never_the_default():
    page = _page(CLEAN)
    verdict = _judge({"cost": "off_topic"})
    verdict["sentences"][0]["topic"] = "off_topic"                     # default: ignored
    failed = _failed_hooks(page, verdict, CFG)
    assert set(failed) == {"cost"} and "topic" in failed["cost"]


def test_off_topic_alternative_is_dropped_and_page_still_releases(tmp_path):
    from tests.test_personalise_hooks import _built
    from tests.test_build_loop import FakeRunner
    FakeRunner.off_topic = {"cost"}
    try:
        result = _built(tmp_path, {"default": CLEAN["default"], "cost": COST_BAD})
    finally:
        FakeRunner.off_topic = set()
    assert result["status"] == "auto_released", result["report"].get("reason")
    assert "cost" not in result["page"]["variants"]["slots"]["hero_hook"]["alternatives"]
    assert "cost" in result["report"]["hooks_dropped"]
    assert any(s["interest"] == "cost" and s["reason"].startswith("hook failed:")
               for s in result["page"]["variants"]["skipped"])


def test_an_on_topic_alternative_stays_and_the_check_ran(tmp_path):
    from tests.test_personalise_hooks import _built
    result = _built(tmp_path, {"default": CLEAN["default"], "cost": CLEAN["cost"]})
    assert result["status"] == "auto_released"
    assert "cost" in result["page"]["variants"]["slots"]["hero_hook"]["alternatives"]
    gates = {g["name"]: g["status"] for g in result["report"]["rounds"][0]["gates"]}
    assert gates["hook_matches_interest"] == "pass"


def test_a_failing_default_hook_still_blocks_even_with_topic_verdicts(tmp_path):
    from tests.test_personalise_hooks import _built
    # 2026-12-07: at the end a default hook with a claim is replaced by the plain fallback
    # question (config personalisation.yaml), so the page is released without the claim
    result = _built(tmp_path, {"default": "Ab 259 € im Monat", "cost": CLEAN["cost"]})
    assert result["status"] == "auto_released"
    assert "259" not in result["page"]["hero"]["hook"]["text"]
    assert result["report"]["default_hook_fallback"]["hook"] == result["page"]["hero"]["hook"]["text"]


def test_deepcopy_of_judge_is_not_mutated():
    judge = _judge({"cost": "off_topic"})
    before = copy.deepcopy(judge)
    check_hook_matches_interest(_page(CLEAN), judge)
    assert judge == before and json.dumps(judge)

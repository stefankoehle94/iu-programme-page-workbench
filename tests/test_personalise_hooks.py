"""Task A3: one hook per interest. Schema needs `hooks` with `default`; the judge sees one
`hook:<interest>` item per alternative in the hero; check_hook_framing checks every alternative
(issue starts `hook <interest>:`); a hook still failing after the loop is dropped and its interest
goes to `skipped` ("hook failed: ..."). Fixtures only, no live data."""
import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from pipeline.build.agents import WRITER_SCHEMA
from pipeline.build.basics_checks import check_hook_framing
from pipeline.build.gates import status
from pipeline.build.loop import _judge_payload, _complete_judge
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = read_yaml(ROOT / "config/build.yaml")
PLANTED = json.loads((ROOT / "tests/planted_errors/personalise/hook_with_number.json")
                     .read_text(encoding="utf-8"))

CLEAN = {"default": "Du begleitest Menschen in schwierigen Lagen.",
         "no_abitur": "Dein Weg ins Studium ist offen.",
         "cost": "Studieren, ohne dass dich das Geld bremst."}


def _page(hooks):
    page = {"title": "T", "meta_description": "M", "sections": [],
            "hero": {"hook": {"text": hooks["default"]}},
            "variants": {"slots": {"hero_hook": {"group": "interest", "alternatives": {
                k: {"text": v} for k, v in hooks.items()}}}, "rules": {}, "steps": {},
                "skipped": []}}
    return page


def _writer_out(**over):
    out = {"title": "t", "meta_description": "m", "sections": [],
           "hooks": dict(CLEAN)}
    out.update(over)
    return out


# ---------- writer schema ----------

def test_writer_schema_accepts_hooks_with_default():
    assert not list(Draft202012Validator(WRITER_SCHEMA).iter_errors(_writer_out()))


def test_writer_schema_requires_default_hook():
    no_default = _writer_out(hooks={"cost": "Studieren ohne Geldsorgen."})
    assert list(Draft202012Validator(WRITER_SCHEMA).iter_errors(no_default))
    # `hooks` itself stays optional (Control ruling 1: older outputs and non-overview pages have
    # no hook at all, or only the old `hook` string); once given, `default` is required
    assert not list(Draft202012Validator(WRITER_SCHEMA).iter_errors(
        {k: v for k, v in _writer_out().items() if k != "hooks"}))


def test_writer_schema_rejects_empty_hook_text():
    bad = _writer_out(hooks={"default": "ok", "cost": ""})
    assert list(Draft202012Validator(WRITER_SCHEMA).iter_errors(bad))


# ---------- judge payload ----------

def test_judge_payload_has_one_item_per_hook():
    items = _judge_payload(_page(CLEAN), {}, {})["sentences"]
    hooks = {i["id"]: i for i in items if str(i["id"]).startswith("hook")}
    assert set(hooks) == {"hook:default", "hook:no_abitur", "hook:cost"}
    for i in hooks.values():
        assert i["section"] == "hero" and i["type"] == "framing"
    assert hooks["hook:cost"]["text"] == CLEAN["cost"]


def test_judge_payload_without_variants_still_judges_the_hero_hook():
    page = _page(CLEAN)
    del page["variants"]
    ids = [i["id"] for i in _judge_payload(page, {}, {})["sentences"]]
    assert "hook:default" in ids


def test_missing_verdict_for_a_hook_alternative_fails_it():
    page = _page(CLEAN)
    judge = {"sentences": [{"id": "title", "verdict": "framing_ok", "reason": "x"},
                           {"id": "meta_description", "verdict": "framing_ok", "reason": "x"},
                           {"id": "hook:default", "verdict": "framing_ok", "reason": "x"}], "coverage": []}     # _complete_judge needs the key
    out = {v["id"]: v for v in _complete_judge(judge, page)["sentences"]}
    assert out["hook:cost"]["verdict"] == "framing_has_claim"
    assert out["hook:no_abitur"]["verdict"] == "framing_has_claim"
    assert out["hook:default"]["verdict"] == "framing_ok"


# ---------- check_hook_framing ----------

def test_hook_framing_fails_on_any_alternative():           # planted: hook_with_number.json
    r = check_hook_framing(copy.deepcopy(PLANTED), CFG)
    assert status(r) == "fail"
    assert any(i.startswith("hook cost:") for i in r.issues)
    assert not any(i.startswith(("hook default:", "hook no_abitur:")) for i in r.issues)


def test_hook_framing_flags_claim_word_in_an_alternative():
    hooks = dict(CLEAN, no_abitur="Garantiert dein Weg ins Studium.")
    r = check_hook_framing(_page(hooks), CFG)
    assert status(r) == "fail" and any(i.startswith("hook no_abitur:") for i in r.issues)


def test_hook_framing_flags_cited_facts_in_an_alternative():
    page = _page(CLEAN)
    page["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]["fact_ids"] = ["f_price"]
    r = check_hook_framing(page, CFG)
    assert status(r) == "fail" and any(i.startswith("hook cost:") for i in r.issues)


def test_hook_framing_passes_clean_alternatives():
    r = check_hook_framing(_page(CLEAN), CFG)
    assert status(r) == "pass" and r.issues == []


def test_hook_framing_default_only_page_still_works():
    page = {"hero": {"hook": {"text": CLEAN["default"]}}}
    assert status(check_hook_framing(page, CFG)) == "pass"
    page["hero"]["hook"]["text"] = "Ab 259 € im Monat"
    assert status(check_hook_framing(page, CFG)) == "fail"


# ---------- a hook still failing after the loop is dropped ----------

def test_failed_hook_is_dropped_and_interest_skipped():
    from pipeline.personalise.variants import drop_failed_hooks
    page = _page(CLEAN)
    drop_failed_hooks(page, {"cost": "the hook has a digit"})
    alts = page["variants"]["slots"]["hero_hook"]["alternatives"]
    assert "cost" not in alts and {"default", "no_abitur"} <= set(alts)
    skipped = {s["interest"]: s["reason"] for s in page["variants"]["skipped"]}
    assert skipped["cost"].startswith("hook failed:") and "digit" in skipped["cost"]


def test_failed_hook_removes_the_interests_rule_and_tool_alternative():
    from pipeline.personalise.variants import drop_failed_hooks
    page = _page(CLEAN)
    page["variants"]["rules"]["cost"] = {"move_up": None, "model_first": []}
    page["variants"]["slots"]["slot_tool"] = {"group": "interest", "alternatives": {
        "default": {"kind": "finder", "preset": {}}, "cost": {"kind": "finder", "preset": {}}}}
    drop_failed_hooks(page, {"cost": "x"})
    assert "cost" not in page["variants"]["rules"]
    assert "cost" not in page["variants"]["slots"]["slot_tool"]["alternatives"]


def test_no_failed_hooks_changes_nothing():
    from pipeline.personalise.variants import drop_failed_hooks
    page = _page(CLEAN)
    before = copy.deepcopy(page)
    drop_failed_hooks(page, {})
    assert page == before


# ---------- loop seams: the writer's interest list, hooks still failing after the loop ----------

def test_writer_gets_only_interests_whose_needs_hold():
    from pipeline.build.loop import _hook_interests
    facts = [{"id": "f1", "field": "price", "model": None, "quote": "q", "value": "259"}]
    rows = {r["interest"]: r for r in _hook_interests(facts)["interests"]}
    assert set(rows) == {"cost"} and rows["cost"]["topic"] and rows["cost"]["facts"][0]["id"] == "f1"
    assert _hook_interests([]) == {}              # nothing eligible = default hook only


def test_failed_hooks_from_code_check_and_judge_leave_default_alone():
    from pipeline.build.loop import _failed_hooks
    page = _page(dict(CLEAN, cost="Ab 259 € im Monat"))
    verdict = {"sentences": [{"id": "hook:no_abitur", "verdict": "framing_has_claim",
                              "reason": "promise"}]}
    failed = _failed_hooks(page, verdict, CFG)
    assert set(failed) == {"cost", "no_abitur"} and "promise" in failed["no_abitur"]
    assert _failed_hooks(_page(CLEAN), None, CFG) == {}


# ---------- through build_page: alternatives are soft, the default hook still blocks ----------

def _built(tmp_path, hooks):
    from tests.test_basics_prompts import basics_output, run_basics
    out = basics_output()
    out.pop("hook")
    out["hooks"] = hooks
    return run_basics(tmp_path, out)[0]


def test_a_failing_alternative_never_blocks_release_and_is_dropped(tmp_path):
    result = _built(tmp_path, {"default": CLEAN["default"], "cost": "Ab 259 € im Monat"})
    assert result["status"] == "auto_released", result["report"].get("reason")
    block = result["page"]["variants"]
    assert "cost" not in block["slots"]["hero_hook"]["alternatives"]
    assert any(s["interest"] == "cost" and s["reason"].startswith("hook failed:")
               for s in block["skipped"])
    assert [s["interest"] for s in block["skipped"]].count("cost") == 1
    assert "cost" in result["report"]["hooks_dropped"]
    assert not result["report"].get("stopped")
    last = result["report"]["rounds"][-1]
    assert "hook_framing" not in last["failed"]


def test_plant_dropping_hooks_never_keeps_a_worse_page(tmp_path, monkeypatch):
    from pipeline.build import fix_loop
    monkeypatch.setattr(fix_loop, "worse", lambda new, old: True)    # the extra round came out worse
    result = _built(tmp_path, {"default": CLEAN["default"], "cost": "Ab 259 € im Monat"})
    assert "hooks_dropped" not in result["report"]
    assert "cost" in result["page"]["variants"]["slots"]["hero_hook"]["alternatives"]


def test_a_clean_alternative_stays(tmp_path):
    result = _built(tmp_path, {"default": CLEAN["default"], "cost": CLEAN["cost"]})
    assert result["status"] == "auto_released"
    assert "cost" in result["page"]["variants"]["slots"]["hero_hook"]["alternatives"]
    assert "hooks_dropped" not in result["report"]


def test_a_failing_default_hook_still_blocks(tmp_path):
    # 2026-12-07: at the end a default hook with a claim is replaced by the plain fallback
    # question (config personalisation.yaml), so the page is released without the claim
    result = _built(tmp_path, {"default": "Ab 259 € im Monat", "cost": CLEAN["cost"]})
    assert result["status"] == "auto_released"
    assert "259" not in result["page"]["hero"]["hook"]["text"]
    assert result["report"]["default_hook_fallback"]["hook"] == result["page"]["hero"]["hook"]["text"]


# ---------- a failure only in one interest's own views drops that hook (final review I4) ----------

def test_a_tone_failure_only_in_cost_views_drops_the_cost_hook_and_releases(tmp_path):
    bad = "Nur heute: Studieren ohne Geldsorgen."      # pressure, but no number or claim
    assert status(check_hook_framing(_page({"default": CLEAN["default"], "cost": bad}), CFG)) == "pass"
    result = _built(tmp_path, {"default": CLEAN["default"], "cost": bad})
    assert result["status"] == "auto_released", result["report"].get("reason")
    block = result["page"]["variants"]
    assert "cost" not in block["slots"]["hero_hook"]["alternatives"]
    assert "cost" in result["report"]["hooks_dropped"]
    assert result["page"]["hero"]["hook"]["text"] == CLEAN["default"]      # the default is unchanged


def test_failed_hooks_sees_a_check_failing_only_in_one_interests_views():
    from pipeline.build.loop import _failed_hooks
    from pipeline.checks.text import CheckResult
    only_cost = CheckResult("tone_voice", "gate", False, None, ["x"],
                            input={"failing_views": ["view cost × exploring", "view cost × deciding"]})
    both = CheckResult("tone_voice", "gate", False, None, ["x"],
                       input={"failing_views": ["view cost × exploring", "view default × exploring"]})
    page = _page(CLEAN)
    assert set(_failed_hooks(page, None, CFG, [only_cost])) == {"cost"}
    assert _failed_hooks(page, None, CFG, [both]) == {}


def test_plant_fresh_check_flagging_only_an_alternative_hook_drops_it_and_releases(tmp_path):
    """2026-12-07: Psychologie passed every gate, then the fresh check flagged hook:no_abitur and
    the page was held back. An alternative hook is soft: it leaves; only the default blocks."""
    import json as _json
    from tests.test_basics_prompts import basics_output
    from pipeline.build.loop import build_page
    from tests.planted_errors.build import fixtures as fx
    from tests.test_build_loop import FakeRunner

    class FreshFlagsCost(FakeRunner):
        def __call__(self, *, system, user, schema, model):
            out = super().__call__(system=system, user=user, schema=schema, model=model)
            if "sentences" in out and _json.loads(user).get("fresh_check"):
                out["sentences"] = [v for v in out["sentences"] if v.get("id") != "hook:cost"] + [
                    {"id": "hook:cost", "verdict": "framing_has_claim", "reason": "planted claim"}]
            return out
    out = basics_output()
    out.pop("hook")
    out["hooks"] = {"default": CLEAN["default"], "cost": CLEAN["cost"]}
    cfg = fx.real_build_cfg()
    cfg["sections"] = [s for s in cfg["sections"] if s["key"] != "content"]
    result = build_page(fx.PROGRAMME, fx.fact_doc(), FreshFlagsCost(writer_outputs=[out], reviser_outputs=[out]),
                        settings=fx.settings(), build_cfg=cfg, models=fx.MODELS,
                        source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                        keyword_map=fx.keyword_map_primary(), glossary=fx.CLEAN_GLOSSARY)
    assert result["status"] == "auto_released", result["report"].get("reason")
    assert "cost" in result["report"]["hooks_dropped"]
    assert "cost" not in result["page"]["variants"]["slots"]["hero_hook"]["alternatives"]

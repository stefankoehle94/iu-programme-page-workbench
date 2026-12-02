"""Phase 8: auto-promote A/B winners (pipeline/experiments/promote.py).

Decided 2026-12-02: a clear winner under the frozen rule goes live by itself, logged; the user
can overrule afterwards. Option A: only REAL visitors may take a variant live; a SIMULATED
winner is logged "would_promote" and waits for the user.

Planted errors: tests/planted_errors/experiments/promote_*.py. Each defines plant(s) (changes
the scenario dict built by scenario()), EXPECT_STATUS and EXPECT_FAILED (check names that must
fail). All files in tmp_path.
"""
import copy
import json
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.checks.text import load_rules
from pipeline.decisions import append_decision, load_decisions, open_exceptions
from pipeline.experiments import propose
from pipeline.experiments.plan import plan_hash
from pipeline.experiments.promote import order_hash, overrule, page_hash, promote_winner
from tests.planted_errors.build import fixtures as bfx
from tests.planted_errors.experiments import fixtures as fx

PLANTS = sorted((Path(__file__).resolve().parent / "planted_errors" / "experiments")
                .glob("promote_*.py"))
EXP, VID = fx.SPEC["id"], "flow-quereinstieg"
SUBJECT = f"promote:{EXP}:{VID}"
BUILT_AT = "2026-12-02T11:00:00+00:00"
EVIDENCE = {"p_value": 0.0123, "cta_rate": {"flow": 0.09, "control": 0.05}}


# ---------- scenario ----------

def scenario(tmp_path, **override):
    """A real winner on a released, unchanged page: everything passes. Plants change it."""
    page = bfx.good_page()
    plan = fx.plan()
    plan["hash"] = plan_hash(plan["spec"], plan["rule"])
    order = [s["key"] for s in propose.reorder(page, "career")["sections"]]
    variant = {"id": VID, "intent": "quereinstieg", "based_on": "default",
               "section_order": order, "hero": "default", "cta": "default",
               "experiment": EXP, "status": "waiting_for_user"}
    s = {"plan": plan, "page": page, "variant": variant,
         "page_report": {"status": "auto_released", "built_at": BUILT_AT},
         "result": {"experiment": EXP, "simulated": False, "page_hash": page_hash(page),
                    "variant_hashes": {VID: order_hash(order)},
                    "decision": {"action": "winner", "winner": VID, "reason": "p<alpha",
                                 "evidence": copy.deepcopy(EVIDENCE)}},
         "current_spec": copy.deepcopy(plan["spec"]), "current_rule": copy.deepcopy(plan["rule"]),
         "facts": bfx.facts_by_id(), "auto_promote": True, "rehash": False,
         "pre": [], "pre_exception": True}
    s.update(override)
    return s


def prepare(tmp_path, s):
    """Write variants file + pre-existing decisions; return the keyword arguments."""
    kw = dict(variants_path=tmp_path / "variants" / f"{fx.SLUG}.yaml",
              decisions_dir=tmp_path / "decisions", exp_dir=tmp_path / "experiments")
    doc = {"stand_in": True, "variants": [copy.deepcopy(s["variant"])]}
    kw["variants_path"].parent.mkdir(parents=True)
    kw["variants_path"].write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False),
                                   encoding="utf-8")
    if s["pre_exception"]:
        append_decision(kw["decisions_dir"], fx.SLUG, step="tracking", subject=VID,
                        action="exception", exception_kind="ready_to_publish",
                        reason="Flow proposal is ready.", evidence={},
                        at="2026-12-02T11:30:00Z")
    for p in s["pre"]:
        append_decision(kw["decisions_dir"], fx.SLUG, **{"at": "2026-12-02T10:30:00Z", **p})
    if s["rehash"]:
        s["result"]["page_hash"] = page_hash(s["page"])
    return kw


def run(tmp_path, s, kw):
    return promote_winner(s["plan"], s["result"], page=s["page"], page_report=s["page_report"],
                          facts_by_id=s["facts"], allowed=bfx.ALLOWED,
                          source_urls=bfx.make_sources(tmp_path), sources_cfg=bfx.SOURCES_CFG,
                          rules=load_rules(), auto_promote=s["auto_promote"],
                          current_spec=s["current_spec"], current_rule=s["current_rule"],
                          at="2026-12-02T12:00:00Z", **kw)


def go(tmp_path, **override):
    s = scenario(tmp_path, **override)
    kw = prepare(tmp_path, s)
    return run(tmp_path, s, kw), s, kw


def decs(kw):
    return load_decisions(kw["decisions_dir"], fx.SLUG)


def by(kw, action, subject=SUBJECT):
    return [d for d in decs(kw) if d["action"] == action and d["subject"] == subject]


def doc(kw):
    return yaml.safe_load(kw["variants_path"].read_text("utf-8"))


def variant(kw):
    return doc(kw)["variants"][0]


def ready(kw, subject=VID):
    return [e for e in open_exceptions(decs(kw))
            if e["exception_kind"] == "ready_to_publish" and e["subject"] == subject]


def failed(out):
    return {c["name"] for c in out["checks"] if not c["passed"]}


def check(out, name):
    return next(c for c in out["checks"] if c["name"] == name)


def only_status_fields_changed(before_doc, kw):
    after = doc(kw)
    for d in (before_doc, after):
        for v in d["variants"]:
            for k in ("status", "previous_status", "promoted_by"):
                v.pop(k, None)
    return before_doc == after


# ---------- known good: a real winner goes live ----------

def test_real_winner_with_all_checks_goes_live(tmp_path):
    out, _, kw = go(tmp_path)
    assert out["status"] == "promoted" and out["decision_id"]
    v = variant(kw)
    assert v["status"] == "live" and v["previous_status"] == "waiting_for_user"
    assert v["promoted_by"] == out["decision_id"]


def test_all_named_checks_are_listed_and_passed(tmp_path):
    out, _, _ = go(tmp_path)
    names = {c["name"] for c in out["checks"]}
    assert {"plan_unchanged", "page_unchanged", "page_released", "no_blocking_exceptions",
            "same_core_facts", "facts_allowed", "numbers_in_facts", "du", "one_primary_cta",
            "no_pressure"} <= names
    assert all(c["passed"] and "detail" in c for c in out["checks"])


def test_promote_decision_is_logged_with_numbers_checks_and_hashes(tmp_path):
    out, s, kw = go(tmp_path)
    d = by(kw, "promote")
    assert len(d) == 1 and d[0]["id"] == out["decision_id"]
    assert d[0]["who"] == "pipeline" and d[0]["step"] == "tracking"
    blob = json.dumps(d[0]["evidence"], ensure_ascii=False)
    assert "0.0123" in blob and s["result"]["page_hash"] in blob and s["plan"]["hash"] in blob
    assert "same_core_facts" in blob and "plan_unchanged" in blob


def test_promotion_closes_the_ready_to_publish_exception(tmp_path):
    out, _, kw = go(tmp_path)
    assert ready(kw) == []
    r = [d for d in decs(kw) if d["action"] == "resolve"]
    assert len(r) == 1 and r[0]["who"] == "pipeline" and r[0]["subject"] == VID
    assert r[0]["overrules"] in {d["id"] for d in decs(kw) if d["action"] == "exception"}


def test_promotion_works_without_a_waiting_exception(tmp_path):
    out, _, kw = go(tmp_path, pre_exception=False)
    assert out["status"] == "promoted" and ready(kw) == []


def test_promotion_changes_nothing_but_the_status_fields(tmp_path):
    s = scenario(tmp_path)
    kw = prepare(tmp_path, s)
    before_doc = yaml.safe_load(kw["variants_path"].read_text("utf-8"))
    page_before = json.dumps(s["page"], sort_keys=True)
    run(tmp_path, s, kw)
    assert only_status_fields_changed(before_doc, kw)
    assert json.dumps(s["page"], sort_keys=True) == page_before


def test_page_hash_formula():
    import hashlib
    page = {"b": "ü", "a": [1]}
    blob = json.dumps(page, sort_keys=True, ensure_ascii=False).encode("utf-8")
    assert page_hash(page) == hashlib.sha256(blob).hexdigest()


# ---------- Test 1: the page that won is already live ----------

def test_default_winner_is_log_only(tmp_path):
    s = scenario(tmp_path)
    s["result"]["decision"]["winner"] = "default"
    kw = prepare(tmp_path, s)
    before = kw["variants_path"].read_text("utf-8")
    out = run(tmp_path, s, kw)
    assert out["status"] == "log_only"
    assert kw["variants_path"].read_text("utf-8") == before
    d = by(kw, "keep", f"promote:{EXP}")
    assert len(d) == 1 and d[0]["step"] == "tracking" and d[0]["who"] == "pipeline"
    assert "already" in d[0]["reason"].lower() and "live" in d[0]["reason"].lower()
    assert by(kw, "promote", SUBJECT) == []


def test_default_winner_without_a_variants_file_is_log_only(tmp_path):
    s = scenario(tmp_path)
    s["result"]["decision"]["winner"] = "default"
    kw = dict(variants_path=tmp_path / "none" / "x.yaml", decisions_dir=tmp_path / "decisions",
              exp_dir=tmp_path / "experiments")
    out = run(tmp_path, s, kw)
    assert out["status"] == "log_only" and not kw["variants_path"].exists()


# ---------- known good: second run changes nothing ----------

@pytest.mark.parametrize("override", [
    {}, {"auto_promote": False},
    {"result_simulated": True}, {"page_report": None}])
def test_running_twice_appends_no_second_decision_and_no_second_exception(tmp_path, override):
    override = dict(override)
    sim = override.pop("result_simulated", False)
    s = scenario(tmp_path, **override)
    s["result"]["simulated"] = sim
    kw = prepare(tmp_path, s)
    run(tmp_path, s, kw)
    first = decs(kw)
    run(tmp_path, s, kw)
    second = decs(kw)
    key = lambda d: (d["action"], d["subject"], d["reason"])
    for action in ("promote", "would_promote", "hold"):
        a = [key(d) for d in first if d["action"] == action]
        b = [key(d) for d in second if d["action"] == action]
        assert a == b, action
    assert len([d for d in second if d["action"] == "exception"]) == \
        len([d for d in first if d["action"] == "exception"])
    assert len(ready(kw)) <= 1


def test_running_twice_after_promotion_keeps_the_live_status(tmp_path):
    s = scenario(tmp_path)
    kw = prepare(tmp_path, s)
    run(tmp_path, s, kw)
    out = run(tmp_path, s, kw)
    assert variant(kw)["status"] == "live"
    assert len(by(kw, "promote")) == 1
    assert out["status"] in ("promoted", "not_promoted", "log_only")


# ---------- planted errors: none may go live ----------

@pytest.mark.parametrize("plant_file", PLANTS, ids=lambda p: p.stem)
def test_planted_error_never_goes_live(tmp_path, plant_file):
    ns = runpy.run_path(str(plant_file))
    s = scenario(tmp_path)
    ns["plant"](s)
    kw = prepare(tmp_path, s)
    before_doc = yaml.safe_load(kw["variants_path"].read_text("utf-8"))
    page_before = json.dumps(s["page"], sort_keys=True)
    out = run(tmp_path, s, kw)
    assert out["status"] == ns["EXPECT_STATUS"], out
    assert out["status"] != "promoted" and out["reason"]
    assert variant(kw)["status"] == "waiting_for_user"
    assert "live" not in json.dumps(doc(kw))
    assert by(kw, "promote") == []
    assert failed(out) >= set(ns["EXPECT_FAILED"])
    assert only_status_fields_changed(before_doc, kw)
    assert json.dumps(s["page"], sort_keys=True) == page_before


def test_every_planted_file_has_the_agreed_header():
    assert len(PLANTS) >= 13
    for p in PLANTS:
        lines = p.read_text("utf-8").splitlines()
        assert lines[0].startswith("# PLANTS:") and lines[1].startswith("# Must"), p.name


# ---------- rule 1: no clear winner writes nothing ----------

@pytest.mark.parametrize("name", ["hold", "not_run"])
def test_no_winner_writes_nothing(tmp_path, name):
    s = scenario(tmp_path, pre_exception=False)
    runpy.run_path(str(next(p for p in PLANTS if p.stem == f"promote_{name}")))["plant"](s)
    kw = prepare(tmp_path, s)
    before = kw["variants_path"].read_text("utf-8")
    out = run(tmp_path, s, kw)
    assert out["status"] == "not_promoted" and "no clear winner" in out["reason"].lower()
    assert decs(kw) == [] and kw["variants_path"].read_text("utf-8") == before


# ---------- simulated winner (option A) ----------

def test_simulated_winner_is_logged_as_would_promote_and_waits(tmp_path):
    s = scenario(tmp_path)
    s["result"]["simulated"] = True
    kw = prepare(tmp_path, s)
    out = run(tmp_path, s, kw)
    assert out["status"] == "would_promote"
    d = by(kw, "would_promote")
    assert len(d) == 1 and d[0]["reason"].startswith("SIMULATED")
    assert "same_core_facts" in json.dumps(d[0]["evidence"])
    assert len(ready(kw)) == 1 and variant(kw)["status"] == "waiting_for_user"


# ---------- exceptions are not duplicated, but created when missing ----------

@pytest.mark.parametrize("plant_name", ["page_changed", "auto_promote_off", "simulated_winner"])
def test_missing_ready_to_publish_is_created_once(tmp_path, plant_name):
    s = scenario(tmp_path, pre_exception=False)
    runpy.run_path(str(next(p for p in PLANTS if p.stem == f"promote_{plant_name}")))["plant"](s)
    kw = prepare(tmp_path, s)
    run(tmp_path, s, kw)
    run(tmp_path, s, kw)
    assert len(ready(kw)) == 1


def test_hold_names_the_failed_checks_in_reason_and_logs_hold(tmp_path):
    ns = runpy.run_path(str(next(p for p in PLANTS if p.stem == "promote_plan_hash_changed")))
    s = scenario(tmp_path)
    ns["plant"](s)
    kw = prepare(tmp_path, s)
    out = run(tmp_path, s, kw)
    h = by(kw, "hold")
    assert len(h) == 1 and "plan_unchanged" in h[0]["reason"] and h[0]["who"] == "pipeline"
    assert len(ready(kw)) == 1


def test_off_switch_logs_hold_with_reason_and_does_not_go_live(tmp_path):
    out, _, kw = go(tmp_path, auto_promote=False)
    assert out["status"] == "off"
    h = by(kw, "hold")
    assert len(h) == 1 and "switched off" in h[0]["reason"].lower()
    assert len(ready(kw)) == 1 and variant(kw)["status"] == "waiting_for_user"


def test_page_hash_missing_detail_says_not_run(tmp_path):
    s = scenario(tmp_path)
    del s["result"]["page_hash"]
    kw = prepare(tmp_path, s)
    out = run(tmp_path, s, kw)
    assert check(out, "page_unchanged")["detail"].startswith("not run")
    assert not check(out, "page_unchanged")["passed"]


def test_missing_report_detail_says_not_run(tmp_path):
    out, _, _ = go(tmp_path, page_report=None)
    assert check(out, "page_released")["detail"].startswith("not run")
    assert not check(out, "page_released")["passed"]


def test_order_mismatch_does_not_crash_and_fails_order_applies(tmp_path):
    s = scenario(tmp_path)
    s["variant"]["section_order"] = s["variant"]["section_order"] + ["ghost"]
    kw = prepare(tmp_path, s)
    out = run(tmp_path, s, kw)
    assert "order_applies" in failed(out) and out["status"] == "not_promoted"


def test_run_exception_from_an_older_build_does_not_block(tmp_path):
    s = scenario(tmp_path)
    s["pre"].append(dict(step="write", subject="run:write", action="exception",
                         exception_kind="release_blocked", reason="Old build.", evidence={},
                         at="2026-12-02T10:00:00Z"))
    kw = prepare(tmp_path, s)
    assert run(tmp_path, s, kw)["status"] == "promoted"


def test_other_ready_to_publish_exceptions_do_not_block(tmp_path):
    s = scenario(tmp_path)
    s["pre"].append(dict(step="tracking", subject="flow-other", action="exception",
                         exception_kind="ready_to_publish", reason="Other.", evidence={}))
    kw = prepare(tmp_path, s)
    assert run(tmp_path, s, kw)["status"] == "promoted"
    assert len(ready(kw, "flow-other")) == 1   # not closed by this promotion


# ---------- overrule ----------

def promoted(tmp_path):
    out, s, kw = go(tmp_path)
    assert out["status"] == "promoted"
    return out, s, kw


def do_overrule(out, kw, reason="Too risky for now."):
    return overrule(out["decision_id"], reason, slug=fx.SLUG, variants_path=kw["variants_path"],
                    decisions_dir=kw["decisions_dir"])


def test_overrule_restores_the_previous_status(tmp_path):
    out, _, kw = promoted(tmp_path)
    do_overrule(out, kw)
    v = variant(kw)
    assert v["status"] == "waiting_for_user" and v["status"] != "live"


def test_overrule_logs_a_user_restore_decision(tmp_path):
    out, _, kw = promoted(tmp_path)
    do_overrule(out, kw, "Too risky for now.")
    r = by(kw, "restore")
    assert len(r) == 1 and r[0]["who"] == "user" and r[0]["overrules"] == out["decision_id"]
    assert r[0]["reason"] == "Too risky for now." and r[0]["step"] == "tracking"


def test_overruled_variant_is_never_promoted_again(tmp_path):
    out, s, kw = promoted(tmp_path)
    do_overrule(out, kw)
    again = run(tmp_path, s, kw)
    assert again["status"] == "not_promoted" and "overruled" in again["reason"]
    assert variant(kw)["status"] == "waiting_for_user"
    assert len(by(kw, "promote")) == 1


def test_overrule_of_another_experiment_does_not_block(tmp_path):
    s = scenario(tmp_path)
    s["pre"].append(dict(step="tracking", subject=f"promote:exp-other:{VID}", action="restore",
                         who="user", reason="Other experiment.", evidence={}))
    kw = prepare(tmp_path, s)
    assert run(tmp_path, s, kw)["status"] == "promoted"


def test_overrule_changes_only_status_fields(tmp_path):
    out, s, kw = promoted(tmp_path)
    do_overrule(out, kw)
    v = variant(kw)
    assert "live" not in json.dumps(v)
    expected = {k: x for k, x in s["variant"].items()}
    assert {k: x for k, x in v.items() if k in expected and k != "status"} == \
        {k: x for k, x in expected.items() if k != "status"}


def test_overrule_unknown_id_is_an_error(tmp_path):
    _, _, kw = promoted(tmp_path)
    with pytest.raises(ValueError):
        overrule("d_doesnotexist", "why", slug=fx.SLUG, variants_path=kw["variants_path"],
                 decisions_dir=kw["decisions_dir"])


def test_overrule_of_a_non_promote_decision_is_an_error(tmp_path):
    out, _, kw = go(tmp_path, auto_promote=False)   # writes a "hold" decision
    hold = by(kw, "hold")[0]
    with pytest.raises(ValueError):
        overrule(hold["id"], "why", slug=fx.SLUG, variants_path=kw["variants_path"],
                 decisions_dir=kw["decisions_dir"])
    assert variant(kw)["status"] == "waiting_for_user"


@pytest.mark.parametrize("reason", ["", "   "])
def test_overrule_needs_a_reason(tmp_path, reason):
    out, _, kw = promoted(tmp_path)
    with pytest.raises(ValueError):
        do_overrule(out, kw, reason)
    assert variant(kw)["status"] == "live" and by(kw, "restore") == []


def test_overruling_twice_is_an_error(tmp_path):
    out, _, kw = promoted(tmp_path)
    do_overrule(out, kw)
    with pytest.raises(ValueError, match="already overruled"):
        do_overrule(out, kw, "again")
    assert len(by(kw, "restore")) == 1


# ---------- code review 2026-12-02 ----------

@pytest.mark.parametrize("value", ["missing", None, "yes", 0])
def test_planted_unknown_visitor_source_never_goes_live(tmp_path, value):
    s = scenario(tmp_path)
    if value == "missing":
        del s["result"]["simulated"]
    else:
        s["result"]["simulated"] = value
    kw = prepare(tmp_path, s)
    out = run(tmp_path, s, kw)
    assert out["status"] == "not_promoted" and variant(kw)["status"] == "waiting_for_user"
    assert check(out, "visitor_source")["detail"].startswith("not run")


def test_planted_variant_order_edited_after_the_test_never_goes_live(tmp_path):
    s = scenario(tmp_path)
    order = s["variant"]["section_order"]
    order[2], order[3] = order[3], order[2]       # same keys, other arrangement
    kw = prepare(tmp_path, s)
    out = run(tmp_path, s, kw)
    assert out["status"] == "not_promoted" and "variant_unchanged" in failed(out)


def test_missing_variant_hash_is_not_run_never_live(tmp_path):
    s = scenario(tmp_path)
    del s["result"]["variant_hashes"]
    kw = prepare(tmp_path, s)
    out = run(tmp_path, s, kw)
    assert out["status"] == "not_promoted"
    assert check(out, "variant_unchanged")["detail"].startswith("not run")


def test_overrule_puts_the_variant_back_in_the_users_queue(tmp_path):
    out, s, kw = go(tmp_path)
    overrule(out["decision_id"], "Not this order.", slug=fx.SLUG,
             variants_path=kw["variants_path"], decisions_dir=kw["decisions_dir"])
    assert len(ready(kw)) == 1


def test_overrule_logs_the_restore_before_changing_the_file(tmp_path, monkeypatch):
    import pipeline.experiments.promote as pm
    out, s, kw = go(tmp_path)

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(pm, "_save_variants", boom)
    with pytest.raises(OSError):
        overrule(out["decision_id"], "No.", slug=fx.SLUG, variants_path=kw["variants_path"],
                 decisions_dir=kw["decisions_dir"])
    monkeypatch.undo()
    # the log already blocks re-promotion, even though the file write failed
    again = run(tmp_path, s, kw)
    assert again["status"] == "not_promoted" and "overruled" in again["reason"]


def test_failed_file_write_then_rerun_gives_one_promote_decision(tmp_path, monkeypatch):
    import pipeline.experiments.promote as pm
    s = scenario(tmp_path)
    kw = prepare(tmp_path, s)

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(pm, "_save_variants", boom)
    with pytest.raises(OSError):
        run(tmp_path, s, kw)
    monkeypatch.undo()
    out = run(tmp_path, s, kw)
    assert out["status"] == "promoted" and variant(kw)["status"] == "live"
    assert len(by(kw, "promote")) == 1 and variant(kw)["promoted_by"] == by(kw, "promote")[0]["id"]


def test_variant_set_live_by_hand_is_not_touched(tmp_path):
    s = scenario(tmp_path)
    s["variant"]["status"] = "live"
    kw = prepare(tmp_path, s)
    before = kw["variants_path"].read_text("utf-8")
    out = run(tmp_path, s, kw)
    assert out["status"] == "not_promoted" and "not touched" in out["reason"]
    assert kw["variants_path"].read_text("utf-8") == before and by(kw, "promote") == []

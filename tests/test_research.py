"""Facts research hook for Build pages' "loop until release-worthy" (agreed with Build pages,
2026-12-03). Written BEFORE the code.

research(slug, fields, root) answers, per field: found / not_found / needs_hand_save /
needs_approval. A field with a live fact is found at once (no run). Otherwise the normal facts
step runs once (allowed hosts only) and each field is classified from the new fact file.
Unknown field keys are refused. The result is logged to data/requests/<slug>__facts.result.json.
Fixtures only: a fake facts runner writes the fact file.
"""
import json
from pathlib import Path

import pytest

from pipeline.research import exit_code, research

CFG = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["www.kmk.org"]}},
       "independent_fields": {"www.kmk.org": ["admission_legal_basis"]}}
RULES = [{"id": "hk", "fields": ["state_recognition"], "kind": "disabled",
          "reason": "site down; the user must approve another host"},
         {"id": "acc", "fields": ["accreditation"], "kind": "disabled", "needs_user": True,
          "reason": "only a hand-saved register page can prove it"}]


def _write(root, facts, waiting=None):
    d = root / "data" / "facts"
    d.mkdir(parents=True, exist_ok=True)
    (d / "x.json").write_text(json.dumps({"programme": "x", "facts": facts,
                                          "waiting_for_hand_saved": waiting or {}}),
                              encoding="utf-8")


def _fact(field, status="auto_accepted"):
    return {"id": f"f-{field}", "field": field, "value": "v", "status": status}


class Runner:
    def __init__(self, root, facts, waiting=None):
        self.root, self.facts, self.waiting, self.calls = root, facts, waiting, 0

    def __call__(self, slug):
        self.calls += 1
        _write(self.root, self.facts, self.waiting)


def _go(tmp_path, fields, before, after, waiting=None):
    _write(tmp_path, before)
    run = Runner(tmp_path, after, waiting)
    res = research("x", fields, root=tmp_path, run_facts=run, sources_cfg=CFG, rules=RULES)
    return res, run


def test_existing_fact_is_found_without_a_run(tmp_path):
    res, run = _go(tmp_path, ["price"], [_fact("price")], [])
    assert res["price"]["status"] == "found" and res["price"]["fact_ids"] == ["f-price"]
    assert run.calls == 0


def test_missing_field_runs_once_and_is_found(tmp_path):
    res, run = _go(tmp_path, ["price", "nc"], [], [_fact("price"), _fact("nc")])
    assert run.calls == 1
    assert {k: v["status"] for k, v in res.items()} == {"price": "found", "nc": "found"}


def test_rejected_or_conflict_fact_does_not_count(tmp_path):
    res, _ = _go(tmp_path, ["nc"], [], [_fact("nc", "rejected")])
    assert res["nc"]["status"] == "not_found"


def test_iu_field_still_missing_is_not_found(tmp_path):
    res, _ = _go(tmp_path, ["nc"], [], [])
    assert res["nc"]["status"] == "not_found"


def test_external_field_with_listed_host_is_not_found(tmp_path):
    res, _ = _go(tmp_path, ["admission_legal_basis"], [], [])
    assert res["admission_legal_basis"]["status"] == "not_found"


def test_external_field_without_any_allowed_host_needs_approval(tmp_path):
    res, _ = _go(tmp_path, ["state_recognition"], [], [])
    assert res["state_recognition"]["status"] == "needs_approval"
    assert "approve" in res["state_recognition"]["reason"]


def test_hand_saved_source_needs_the_user(tmp_path):
    w = {"accreditation": [{"url": "https://antrag.akkreditierungsrat.de/a", "file": "a.html"}]}
    res, _ = _go(tmp_path, ["accreditation"], [], [], waiting=w)
    assert res["accreditation"]["status"] == "needs_hand_save"
    assert res["accreditation"]["url"].startswith("https://antrag") and res["accreditation"]["file"]


def test_planted_unknown_field_is_refused(tmp_path):
    _write(tmp_path, [])
    with pytest.raises(ValueError):
        research("x", ["not_a_field"], root=tmp_path, run_facts=lambda s: None,
                 sources_cfg=CFG, rules=RULES)


def test_result_is_logged(tmp_path):
    _go(tmp_path, ["nc"], [], [_fact("nc")])
    log = json.loads((tmp_path / "data" / "requests" / "x__facts.result.json").read_text())
    assert log["slug"] == "x" and log["results"]["nc"]["status"] == "found"


def test_exit_codes():
    assert exit_code({"a": {"status": "found"}}) == 0
    assert exit_code({"a": {"status": "found"}, "b": {"status": "not_found"}}) == 3
    assert exit_code({"a": {"status": "not_found"}, "b": {"status": "needs_hand_save"}}) == 4
    assert exit_code({"a": {"status": "needs_approval"}}) == 4


def test_real_config_statuses(tmp_path):
    """Real config, nothing found: state_recognition has a live rule (Wissenschaftsrat) and
    career_demand an allowed host, so both are plain gaps; an IU field is not_found."""
    _write(tmp_path, [])
    res = research("x", ["state_recognition", "career_demand", "price"], root=tmp_path,
                   run_facts=lambda s: 0)
    assert {k: v["status"] for k, v in res.items()} == {
        "state_recognition": "not_found", "career_demand": "not_found", "price": "not_found"}


def test_disabled_rule_flagged_needs_user_asks_the_user(tmp_path):
    cfg = {**CFG, "independent_fields": {**CFG["independent_fields"],
                                         "akkreditierungsrat.de": ["accreditation"]}}
    _write(tmp_path, [])
    res = research("x", ["accreditation"], root=tmp_path, run_facts=lambda s: 0,
                   sources_cfg=cfg, rules=RULES)
    assert res["accreditation"]["status"] == "needs_approval"


def test_planted_failing_facts_step_is_never_a_gap(tmp_path):
    _write(tmp_path, [])
    with pytest.raises(RuntimeError, match="exit 2"):
        research("x", ["nc"], root=tmp_path, run_facts=lambda s: 2, sources_cfg=CFG, rules=RULES)
    assert not (tmp_path / "data" / "requests" / "x__facts.lock").exists()   # lock released


def test_busy_lock_refuses_a_second_run(tmp_path):
    from pipeline.research import ResearchBusy
    _write(tmp_path, [])
    lock = tmp_path / "data" / "requests" / "x__facts.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("123")
    with pytest.raises(ResearchBusy):
        research("x", ["nc"], root=tmp_path, run_facts=lambda s: 0, sources_cfg=CFG, rules=RULES)


def test_cli_exit_codes(monkeypatch):
    import pipeline.research as rmod
    from pipeline import run
    monkeypatch.setattr(rmod, "research", lambda slug, keys: {k: {"status": "not_found"}
                                                              for k in keys})
    assert run.main(["research", "--programme", "x", "--fields", "nc"]) == 3
    monkeypatch.setattr(rmod, "research", lambda slug, keys: {"nc": {"status": "needs_approval"}})
    assert run.main(["research", "--programme", "x", "--fields", "nc"]) == 4

    def boom(slug, keys):
        raise ValueError("unknown fact fields")
    monkeypatch.setattr(rmod, "research", boom)
    assert run.main(["research", "--programme", "x", "--fields", "zz"]) == 2


def test_proof_badge_field_missing_is_a_plain_gap(tmp_path):
    """rating/award are covered by the approved exception proof_badge_from_iu (the user
    2026-12-04): when iu.de shows none it is a gap, never a new approval card."""
    _write(tmp_path, [])
    res = research("x", ["rating", "award"], root=tmp_path, run_facts=lambda s: 0)
    assert {k: v["status"] for k, v in res.items()} == {"rating": "not_found",
                                                       "award": "not_found"}
    assert "proof_badge_from_iu" in res["rating"]["reason"]

"""Shared decision log (data/decisions/<slug>.jsonl): every agent decision with its reason and
evidence, every user overrule, every exception. Used by facts, keywords, build, tracking."""
import json

import pytest

from pipeline.decisions import (EXCEPTION_KINDS, STEPS, append_decision, latest, load_decisions,
                                open_exceptions)


def test_append_and_load(tmp_path):
    d = append_decision(tmp_path, "x", step="facts", subject="f_1", action="accept",
                        reason="Quote found word for word on tier-1 page.",
                        evidence={"quote_found": True, "tier": 1})
    assert d["who"] == "pipeline" and d["id"].startswith("d_") and d["at"].endswith("Z")
    rows = load_decisions(tmp_path, "x")
    assert rows == [d]
    json.loads((tmp_path / "x.jsonl").read_text(encoding="utf-8").splitlines()[0])


@pytest.mark.parametrize("bad", [
    {"reason": ""},                                    # PLANT: no reason
    {"step": "dreaming"},                              # PLANT: unknown step
    {"who": "Stefan"},                                 # PLANT: only pipeline / user
    {"evidence": "trust me"},                          # PLANT: evidence must be data
    {"action": "exception", "exception_kind": None},   # PLANT: exception without kind
])
def test_invalid_decisions_refused(tmp_path, bad):
    args = dict(step="facts", subject="f_1", action="accept", reason="ok because x",
                evidence={"a": 1})
    args.update(bad)
    with pytest.raises(ValueError):
        append_decision(tmp_path, "x", **args)
    assert not (tmp_path / "x.jsonl").exists()


def test_user_overrule_wins_in_latest(tmp_path):
    first = append_decision(tmp_path, "x", step="facts", subject="f_1", action="accept",
                            reason="all gates pass", evidence={})
    append_decision(tmp_path, "x", step="facts", subject="f_1", action="reject",
                    reason="outdated price", evidence={}, who="user", overrules=first["id"])
    assert latest(load_decisions(tmp_path, "x"))["f_1"]["action"] == "reject"


def test_overrule_must_point_to_existing_decision(tmp_path):
    """PLANT: an overrule of a decision that does not exist."""
    with pytest.raises(ValueError):
        append_decision(tmp_path, "x", step="facts", subject="f_1", action="reject",
                        reason="no", evidence={}, who="user", overrules="d_missing")


def test_open_exceptions_until_resolved(tmp_path):
    e = append_decision(tmp_path, "x", step="facts", subject="price", action="exception",
                        exception_kind="top_fact_gap", reason="No verified price.",
                        evidence={"field": "price"})
    assert [x["id"] for x in open_exceptions(load_decisions(tmp_path, "x"))] == [e["id"]]
    append_decision(tmp_path, "x", step="facts", subject="price", action="resolve",
                    reason="User added the price page.", evidence={}, who="user",
                    overrules=e["id"])
    assert open_exceptions(load_decisions(tmp_path, "x")) == []


def test_exception_kinds_and_steps_are_fixed():
    assert {"hard_fail_3x", "top_fact_gap", "unresolved_conflict", "ready_to_publish",
            "step_failed", "not_built", "release_blocked",
            "budget_cap", "stale_data", "spend_approval", "missing_facts"} == set(EXCEPTION_KINDS)
    assert STEPS[:3] == ("define", "research", "facts")


def test_missing_log_is_empty(tmp_path):
    assert load_decisions(tmp_path, "nothing") == []


def test_resolve_lines_do_not_count_as_the_subjects_decision(tmp_path):
    a = append_decision(tmp_path, "x", step="facts", subject="field:degree", action="gap",
                        reason="no fact", evidence={})
    e = append_decision(tmp_path, "x", step="facts", subject="field:degree", action="exception",
                        exception_kind="top_fact_gap", reason="missing", evidence={})
    append_decision(tmp_path, "x", step="facts", subject="field:degree", action="resolve",
                    reason="done", evidence={}, overrules=e["id"])
    assert latest(load_decisions(tmp_path, "x"))["field:degree"]["id"] == a["id"]


def test_stale_data_and_budget_cap_are_exception_kinds(tmp_path):
    """IU · 7 refresh loop: volumes older than 30 days without approval, or a fetch that keeps
    failing -> stale_data. Keyword research: a paid call over the cap -> budget_cap."""
    from pipeline.decisions import EXCEPTION_KINDS, append_decision
    for kind in ("stale_data", "budget_cap"):
        assert kind in EXCEPTION_KINDS
        append_decision(tmp_path, "x", step="research", subject=f"s-{kind}", action="exception",
                        exception_kind=kind, reason="r", evidence={})


def test_every_exception_kind_has_an_inbox_title_and_a_doc_line():
    from pathlib import Path
    from pipeline.decisions import EXCEPTION_KINDS
    root = Path(__file__).parent.parent
    main = (root / "app" / "main.py").read_text(encoding="utf-8")
    doc = (root / "docs" / "decision_log.md").read_text(encoding="utf-8")
    titles = main[main.index("EXC_TITLE = {"):main.index("}", main.index("EXC_TITLE = {"))]
    for kind in EXCEPTION_KINDS:
        assert f'"{kind}"' in titles, kind
        assert f"`{kind}`" in doc, kind


def test_open_exceptions_safe_returns_none_on_a_broken_log(tmp_path):
    """The Pages screen reads every programme's log: one half-written line must not take the
    whole screen down. The broken log is reported, never silently skipped."""
    from pipeline.decisions import load_decisions_safe
    (tmp_path / "x.jsonl").write_text('{"id": "d_1", "action": "accept"}\n{"broken\n')
    rows, err = load_decisions_safe(tmp_path, "x")
    assert rows is None and "line 2" in err

"""The keyword service honours the user's overrules (tests written first, 2026-12-02).

The app writes: append_decision(..., step="seo", subject=<keyword>, action=drop|keep_as_primary|
keep_as_secondary, who="user", overrules=<pipeline decision id>). The next run_keywords must obey
the user's LATEST such decision per keyword. Planted errors live in
tests/planted_errors/keyword_overrule_*.py (data modules); tests below are named
test_planted_* (must fail on a service that ignores overrules) or test_good_* (known-good).
"""
import copy
import importlib
import json

import pytest

from pipeline.decisions import append_decision, latest, load_decisions, open_exceptions
from pipeline.keywords.service import validate_keyword_file
from tests.test_keywords_service import (ALLOWED, FACTS, NOW, PROG, SECTION_KEYS,  # noqa: F401
                                         TEMPLATES, run)
from tests.test_keywords_service import facts_path, sources  # noqa: F401  (pytest fixtures)

PIPELINE_PRIMARY = "x-kurs studieren"
FERN = "x-kurs fernstudium"
ABI = "x-kurs studieren ohne abitur"


def plant(name):
    return importlib.import_module(f"tests.planted_errors.keyword_overrule_{name}")


def templates(limits=None):
    t = copy.deepcopy(TEMPLATES)
    if limits:
        t["limits"] = limits
    return t


def seo(tmp_path):
    return [d for d in load_decisions(tmp_path / "dec", "x") if d["step"] == "seo"]


def user_decide(tmp_path, keyword, action):
    """What the app writes: overrule the decision that counts now for this keyword."""
    prev = latest(seo(tmp_path))[keyword]
    return append_decision(tmp_path / "dec", "x", step="seo", subject=keyword, action=action,
                           reason=f"User: {action}.", evidence={}, who="user",
                           overrules=prev["id"])


def log_text(tmp_path):
    return (tmp_path / "dec" / "x.jsonl").read_text(encoding="utf-8")


def by_kw(d):
    return {k["keyword"]: k for k in d["keywords"]}


def primaries(d):
    return [k["keyword"] for k in d["keywords"] if k["priority"] == "primary"]


def after_user(tmp_path, keyword, user_id):
    """Pipeline lines about this subject written after the user's line."""
    lines = seo(tmp_path)
    pos = next(i for i, d in enumerate(lines) if d["id"] == user_id)
    return [d for d in lines[pos + 1:] if d["subject"] == keyword and d["who"] == "pipeline"]


def valid(tmp_path, d, facts=FACTS):
    return validate_keyword_file(d, SECTION_KEYS, load_decisions(tmp_path / "dec", "x"), facts,
                                 ALLOWED)


def pick_of(tmp_path, d, keyword):
    by_id = {x["id"]: x for x in load_decisions(tmp_path / "dec", "x")}
    return by_id[by_kw(d)[keyword]["decision_id"]]


def facts_with(tmp_path, fact_id, status):
    facts = [dict(f, status=status) if f["id"] == fact_id else f for f in FACTS]
    p = tmp_path / "facts_broken.json"
    p.write_text(json.dumps({"programme": "x", "facts": facts}), encoding="utf-8")
    return p, facts


def test_fixture_baseline_pipeline_primary_and_fern_backed(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    assert primaries(d) == [PIPELINE_PRIMARY] and FERN in by_kw(d) and ABI in by_kw(d)


# ---------- drop ----------

def test_planted_dropped_keyword_comes_back_after_rerun(tmp_path, sources, facts_path):
    p = plant("drop_comes_back")
    t = templates(p.LIMITS)
    d1 = run(tmp_path, sources, facts_path, templates=t)
    assert p.KEYWORD in by_kw(d1) and by_kw(d1)[p.KEYWORD]["priority"] == "secondary"
    user_decide(tmp_path, p.KEYWORD, p.ACTION)
    d2 = run(tmp_path, sources, facts_path, templates=t)
    assert p.KEYWORD not in by_kw(d2)
    on_disk = json.loads((tmp_path / "out" / "x.json").read_text("utf-8"))
    assert p.KEYWORD not in by_kw(on_disk)
    # its slot goes to the next candidate
    assert by_kw(d2)[FERN]["priority"] == "secondary"
    assert valid(tmp_path, d2) == []


def test_planted_pipeline_logs_over_the_users_drop(tmp_path, sources, facts_path):
    p = plant("pipeline_overwrites_drop")
    run(tmp_path, sources, facts_path)
    u = user_decide(tmp_path, p.KEYWORD, p.ACTION)
    for _ in range(2):                                    # this run and a later one
        run(tmp_path, sources, facts_path)
        assert latest(seo(tmp_path))[p.KEYWORD]["id"] == u["id"]
        assert latest(seo(tmp_path))[p.KEYWORD]["who"] == "user"
        assert after_user(tmp_path, p.KEYWORD, u["id"]) == []


def test_good_drop_survives_two_reruns_without_new_lines(tmp_path, sources, facts_path):
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, FERN, "drop")
    d1 = run(tmp_path, sources, facts_path)
    before = log_text(tmp_path)
    d2 = run(tmp_path, sources, facts_path)
    assert log_text(tmp_path) == before and d1 == d2
    assert FERN not in by_kw(d2) and valid(tmp_path, d2) == []


# ---------- keep_as_primary ----------

def test_planted_keep_as_primary_is_lost(tmp_path, sources, facts_path):
    p = plant("primary_lost")
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, p.KEYWORD, p.ACTION)
    d = run(tmp_path, sources, facts_path)
    assert primaries(d) == [p.KEYWORD]
    k = by_kw(d)[p.KEYWORD]
    assert (k["target"], k["section"], k["must_appear"]) == ("title", "head", True)


def test_planted_two_primaries_after_keep_as_primary(tmp_path, sources, facts_path):
    p = plant("two_primaries")
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, p.KEYWORD, p.ACTION)
    d = run(tmp_path, sources, facts_path)
    assert len(primaries(d)) == 1
    assert by_kw(d).get(p.PIPELINE_PRIMARY, {}).get("priority") != "primary"
    assert valid(tmp_path, d) == []


def test_good_keep_as_primary_logs_pick_with_user_overrule_evidence(tmp_path, sources, facts_path):
    run(tmp_path, sources, facts_path)
    u = user_decide(tmp_path, FERN, "keep_as_primary")
    d = run(tmp_path, sources, facts_path)
    pick = pick_of(tmp_path, d, FERN)
    assert (pick["action"], pick["who"]) == ("pick", "pipeline")
    assert pick["evidence"]["user_overrule"] == u["id"]
    assert pick["evidence"]["priority"] == "primary" and pick["evidence"]["fact_ids"]


def test_good_keep_as_primary_survives_two_reruns_without_new_lines(tmp_path, sources, facts_path):
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, FERN, "keep_as_primary")
    d1 = run(tmp_path, sources, facts_path)
    before = log_text(tmp_path)
    d2 = run(tmp_path, sources, facts_path)
    assert log_text(tmp_path) == before and d1 == d2
    assert primaries(d2) == [FERN] and valid(tmp_path, d2) == []


def test_planted_keep_as_primary_without_usable_fact_is_exception_not_in_file(
        tmp_path, sources, facts_path):
    p = plant("primary_fact_gone")
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, p.KEYWORD, p.ACTION)
    broken, facts = facts_with(tmp_path, p.BROKEN_FACT_ID, p.BROKEN_STATUS)
    for _ in range(2):                                    # twice: exception is logged once
        d = run(tmp_path, sources, broken)
        assert p.KEYWORD not in by_kw(d)
        assert valid(tmp_path, d, facts) == []
        mine = [e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
                if e["subject"] == p.KEYWORD]
        assert len(mine) == 1
        assert mine[0]["exception_kind"] == "unresolved_conflict" and mine[0]["reason"].strip()


# ---------- keep_as_secondary ----------

def test_good_keep_as_secondary_over_the_limit_stays_secondary(tmp_path, sources, facts_path):
    t = templates({"max_secondary": 1, "max_long_tail": 10})
    d0 = run(tmp_path, sources, facts_path, templates=t)
    assert by_kw(d0)[FERN]["priority"] == "long_tail"     # limit is full without it
    u = user_decide(tmp_path, FERN, "keep_as_secondary")
    d = run(tmp_path, sources, facts_path, templates=t)
    k = by_kw(d)[FERN]
    assert (k["priority"], k["must_appear"]) == ("secondary", True)
    assert [x["priority"] for x in d["keywords"]].count("secondary") == 2   # over max_secondary
    assert pick_of(tmp_path, d, FERN)["evidence"]["user_overrule"] == u["id"]
    assert valid(tmp_path, d) == []


def test_good_keep_as_secondary_survives_two_reruns_without_new_lines(tmp_path, sources,
                                                                      facts_path):
    t = templates({"max_secondary": 1, "max_long_tail": 10})
    run(tmp_path, sources, facts_path, templates=t)
    user_decide(tmp_path, FERN, "keep_as_secondary")
    d1 = run(tmp_path, sources, facts_path, templates=t)
    before = log_text(tmp_path)
    d2 = run(tmp_path, sources, facts_path, templates=t)
    assert log_text(tmp_path) == before and d1 == d2


def test_good_keep_as_secondary_on_primary_hands_primary_to_next_candidate(
        tmp_path, sources, facts_path):
    t = templates()
    t["templates"].append({"pattern": "{name} online", "topic": "basics",
                           "search_intent": "informational", "target": "title",
                           "primary_candidate": True,
                           "needs": [{"field": "study_models", "value_contains": "Fernstudium"}]})
    other = "x-kurs online"
    d0 = run(tmp_path, sources, facts_path, templates=t)
    assert primaries(d0) == [PIPELINE_PRIMARY]
    u = user_decide(tmp_path, PIPELINE_PRIMARY, "keep_as_secondary")
    d = run(tmp_path, sources, facts_path, templates=t)
    assert by_kw(d)[PIPELINE_PRIMARY]["priority"] == "secondary"
    assert by_kw(d)[PIPELINE_PRIMARY]["must_appear"] is True
    assert primaries(d) == [other]
    assert pick_of(tmp_path, d, PIPELINE_PRIMARY)["evidence"]["user_overrule"] == u["id"]
    assert valid(tmp_path, d) == []


def test_good_keep_as_secondary_on_primary_without_other_candidate_leaves_no_primary(
        tmp_path, sources, facts_path):
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, PIPELINE_PRIMARY, "keep_as_secondary")
    d = run(tmp_path, sources, facts_path)
    assert primaries(d) == []
    assert by_kw(d)[PIPELINE_PRIMARY]["priority"] == "secondary"


# ---------- latest user decision wins ----------

def test_good_latest_user_decision_wins_keep_then_drop(tmp_path, sources, facts_path):
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, FERN, "keep_as_primary")
    run(tmp_path, sources, facts_path)                    # pipeline pick lines now come after
    u2 = user_decide(tmp_path, FERN, "drop")
    d = run(tmp_path, sources, facts_path)
    assert FERN not in by_kw(d) and primaries(d) == [PIPELINE_PRIMARY]
    assert latest(seo(tmp_path))[FERN]["id"] == u2["id"]
    assert valid(tmp_path, d) == []


def test_good_user_decision_binding_even_with_pipeline_lines_after_it(tmp_path, sources,
                                                                       facts_path):
    # A pipeline line (here: a skip from a tighter limit) lands after the user's keep_as_secondary.
    t = templates({"max_secondary": 1, "max_long_tail": 10})
    run(tmp_path, sources, facts_path, templates=t)
    user_decide(tmp_path, FERN, "keep_as_secondary")
    run(tmp_path, sources, facts_path, templates=t)
    t0 = templates({"max_secondary": 0, "max_long_tail": 0})
    d = run(tmp_path, sources, facts_path, templates=t0)
    assert by_kw(d)[FERN]["priority"] == "secondary"
    assert valid(tmp_path, d) == []


# ---------- after code review ----------

def test_planted_two_keep_as_primary_latest_wins_no_crash(tmp_path, sources, facts_path):
    # PLANTED: user keeps A as primary, later B. Must not end with 2 primaries (crash).
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, FERN, "keep_as_primary")
    run(tmp_path, sources, facts_path)
    user_decide(tmp_path, ABI, "keep_as_primary")
    d = run(tmp_path, sources, facts_path)
    assert primaries(d) == [ABI]
    assert by_kw(d)[FERN]["priority"] == "secondary"
    assert valid(tmp_path, d) == []


def test_planted_keep_then_fact_lost_writes_no_false_drop(tmp_path, sources, facts_path):
    # PLANTED: kept keyword, good run, then its fact breaks; later runs must not log a
    # pipeline "drop ... not a candidate any more" for it.
    run(tmp_path, sources, facts_path)
    u = user_decide(tmp_path, FERN, "keep_as_secondary")
    run(tmp_path, sources, facts_path)                       # good facts: pick with overrule
    broken, facts = facts_with(tmp_path, "f_models", "needs_review")
    run(tmp_path, sources, broken)
    run(tmp_path, sources, broken)
    assert not [d for d in after_user(tmp_path, FERN, u["id"]) if d["action"] == "drop"]
    exc = [e for e in open_exceptions(load_decisions(tmp_path / "dec", "x")) if e["subject"] == FERN]
    assert len(exc) == 1

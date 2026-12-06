"""The build loop's pure parts (pipeline/build/fix_loop.py): check declarations in
config/build.yaml, the regression guard (what is kept, what is reverted), oscillation, patching
only flagged sections, the conflicts log and parallel LLM checks. The loop itself with a fake
runner is in tests/test_loop_conflicts.py."""
import json
import threading
import time

import pytest

from pipeline.build import fix_loop as fl
from pipeline.build.gates import run_gates  # noqa: F401  (names below must match its checks)
from tests.planted_errors.build import fixtures as fx

CFG = fx.real_build_cfg()


# ---------- check declarations (config/build.yaml loop.checks) ----------

def test_priority_order_is_hard_gate_then_facts_then_style_then_seo():
    assert [fl.tier(n, CFG) for n in ("claims_cited", "partly_backed", "readability", "keyword_fit")] \
        == ["hard_gate", "facts", "style_guide", "seo"]
    assert fl.rank("claims_cited", CFG) < fl.rank("partly_backed", CFG) \
        < fl.rank("readability", CFG) < fl.rank("keyword_fit", CFG)


def test_the_brief_s_hard_gates_are_hard_gates():
    for name in ("claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported",
                 "no_proof_on_page", "price_label", "external_framing", "no_risk_stats",
                 "mock_honest", "tone_hard"):
        assert fl.tier(name, CFG) == "hard_gate", name


def test_a_check_nobody_declared_gets_the_default_tier_never_a_crash():
    assert fl.tier("some_new_check", CFG) == CFG["loop"]["default_tier"]


def test_every_declaration_has_a_known_tier_cost_and_reads():
    tiers = set(CFG["loop"]["tiers"])
    for name, d in CFG["loop"]["checks"].items():
        assert d["tier"] in tiers, name
        assert d["cost"] in ("code", "llm"), name
        assert d["reads"], name


def test_reads_comes_from_config_not_from_a_code_list():
    assert fl.reads("price_label", CFG) == ["cost_time"]
    assert fl.reads("never_declared", CFG) == ["all"]


def test_order_sorts_by_priority_and_keeps_unknown_checks():
    got = fl.order({"keyword_fit", "readability", "mystery", "claims_cited"}, CFG)
    assert got[0] == "claims_cited"
    assert got.index("claims_cited") < got.index("readability") < got.index("keyword_fit")
    assert "mystery" in got


# ---------- the regression guard ----------

def test_guard_reverts_when_the_broken_check_outranks_the_fixed_one():
    g = fl.guard({"keyword_fit"}, {"readability"}, CFG)     # fixed seo, broke style_guide
    assert not g["keep"] and g["broke"] == ["readability"]


def test_guard_option_b_keep_when_the_broken_check_ranks_lower_than_the_best_fixed():
    g = fl.guard({"partly_backed", "keyword_fit"}, {"keyword_fit", "readability"}, CFG)
    # fixed partly_backed (facts); broke readability (style_guide, lower): keep
    assert g["keep"] and g["fixed"] == ["partly_backed"] and g["broke"] == ["readability"]
    assert g["top"] == "partly_backed"


def test_guard_reverts_when_a_hard_gate_breaks_whatever_was_fixed():
    g = fl.guard({"keyword_fit"}, {"claims_cited"}, CFG)
    assert not g["keep"] and g["broke"] == ["claims_cited"]


def test_guard_reverts_when_the_broken_check_has_equal_priority():
    g = fl.guard({"readability"}, {"headings"}, CFG)          # both style_guide
    assert not g["keep"]


def test_guard_reverts_when_something_broke_and_nothing_was_fixed():
    assert not fl.guard({"keyword_fit"}, {"keyword_fit", "readability"}, CFG)["keep"]


def test_guard_keeps_a_clean_patch():
    g = fl.guard({"readability", "keyword_fit"}, {"keyword_fit"}, CFG)
    assert g["keep"] and g["broke"] == [] and g["fixed"] == ["readability"]


def test_guard_does_not_count_the_fresh_check_as_fixed_or_broken_by_a_patch():
    g = fl.guard({"fresh_check"}, set(), CFG)
    assert g["keep"] and g["fixed"] == []


# ---------- oscillation ----------

def test_oscillation_other_approach_first_escalate_only_after_it():
    o = fl.Oscillation()
    s = frozenset({"keyword_fit", "readability"})
    assert o.step(s) == "ok"
    assert o.step(s) == "other"          # the same set twice: another approach first
    assert o.step(s) == "escalate"       # again after that: escalate


def test_oscillation_a_new_set_starts_fresh():
    o = fl.Oscillation()
    a, b = frozenset({"a"}), frozenset({"b"})
    assert [o.step(a), o.step(b), o.step(a)] == ["ok", "ok", "other"]


def test_other_approach_drops_only_checks_below_the_one_that_kept_breaking():
    rej = {"broke": ["readability"]}
    assert fl.waivable(["partly_backed", "readability", "keyword_fit"], rej, CFG) == ["keyword_fit"]
    assert fl.waivable(["keyword_fit"], rej, CFG) == []          # never everything
    assert fl.waivable(["keyword_fit", "headings"], None, CFG) == []
    assert fl.waivable(["keyword_fit", "claims_cited"], {"broke": ["claims_cited"]}, CFG) \
        == ["keyword_fit"]


# ---------- patch only the flagged sections ----------

def _page():
    return {"title": "T", "meta_description": "M",
            "sections": [{"key": "cost_time", "sentences": [{"id": "s1", "text": "Regulär kostet es 5 €."}]},
                         {"key": "why", "sentences": [{"id": "s2", "text": "Du kannst viel machen."}]},
                         {"key": "faq", "sentences": []}]}


def test_flagged_sections_by_sentence_id_text_and_key():
    page = _page()
    assert fl.flagged_sections(page, ids=["s2"]) == ["why"]
    assert fl.flagged_sections(page, texts=["no 'Regulär kostet es 5 €.' here"]) == ["cost_time"]
    assert fl.flagged_sections(page, keys=["cost_time", "why"]) == ["cost_time", "why"]
    assert fl.flagged_sections(page, texts=["the title is too long"]) == ["title"]
    assert fl.flagged_sections(page, ids=["s99"]) == []


def test_partial_page_has_only_flagged_sections_but_keeps_the_head():
    got = fl.partial_page(_page(), ["why"])
    assert [s["key"] for s in got["sections"]] == ["why"]
    assert got["title"] == "T" and got["meta_description"] == "M"


def test_merge_changes_only_flagged_sections_and_head_lines():
    base = {"title": "T", "meta_description": "M", "sections": [
        {"key": "cost_time", "sentences": ["A"]}, {"key": "why", "sentences": ["B"]}],
        "faq": [{"question": "Q", "sentences": []}]}
    fix = {"title": "T2", "meta_description": "M2", "sections": [
        {"key": "cost_time", "sentences": ["A2"]}, {"key": "why", "sentences": ["B2"]}],
        "faq": []}
    got = fl.merge(base, fix, ["why"])
    assert got["title"] == "T" and got["meta_description"] == "M"      # not flagged: kept
    assert got["sections"] == [{"key": "cost_time", "sentences": ["A"]},
                               {"key": "why", "sentences": ["B2"]}]
    assert got["faq"] == base["faq"]                                    # faq not flagged
    got = fl.merge(base, fix, ["title", "faq"])
    assert got["title"] == "T2" and got["meta_description"] == "M" and got["faq"] == []


def test_merge_planted_unflagged_section_in_the_fixer_answer_is_ignored():
    base = {"title": "T", "meta_description": "M",
            "sections": [{"key": "why", "sentences": ["old"]}]}
    fix = {"title": "T", "meta_description": "M", "sections": [{"key": "why", "sentences": ["sneaky"]}]}
    assert fl.merge(base, fix, [])["sections"] == base["sections"]


# ---------- the conflicts log ----------

def test_conflicts_log_appends_one_json_line_per_entry(tmp_path):
    path = tmp_path / "data" / "conflicts.jsonl"
    fl.log_conflict(path, {"fixed": "keyword_fit", "broke": "readability"})
    fl.log_conflict(path, {"fixed": "partly_backed", "broke": "headings"})
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert [x["fixed"] for x in lines] == ["keyword_fit", "partly_backed"]
    assert all("at" in x for x in lines)


def test_conflicts_log_without_a_path_writes_nothing():
    fl.log_conflict(None, {"fixed": "a", "broke": "b"})      # no crash, no file


# ---------- parallel LLM checks ----------

def test_run_parallel_runs_tasks_at_the_same_time_and_returns_each_result():
    started = threading.Barrier(2, timeout=5)

    def a():
        started.wait()          # both must be running at once, else the barrier times out
        return 1

    def b():
        started.wait()
        return 2
    assert fl.run_parallel({"a": a, "b": b}) == {"a": 1, "b": 2}


def test_run_parallel_raises_the_first_failure_after_all_finished():
    done = []

    def bad():
        raise ValueError("boom")

    def slow():
        time.sleep(0.05)
        done.append(1)
        return 1
    with pytest.raises(ValueError, match="boom"):
        fl.run_parallel({"bad": bad, "slow": slow})
    assert done == [1]


# ---------- declared checks match the real gates ----------

def test_every_gate_of_a_real_build_page_is_a_declared_or_default_tier_check():
    from tests.test_build_loop import FakeRunner, run
    import tempfile
    from pathlib import Path
    res = run(FakeRunner(), tmp_path=Path(tempfile.mkdtemp()))
    for g in res["report"]["rounds"][0]["gates"]:
        assert fl.tier(g["name"], CFG) in CFG["loop"]["tiers"]


# ---------- the judge rereads only changed text (pipeline/build/sticky.py) ----------

def test_verdict_memory_reuses_only_identical_sentences():
    from pipeline.build import sticky
    page = fx.good_page()
    judge = fx.judge_ok(page)
    judge["sentences"] += [{"id": k, "verdict": "framing_ok", "reason": "ok"}
                           for k in ("title", "meta_description")]
    mem = sticky.verdict_memory(judge, page, {})
    assert sticky.judge_scope(page, mem, {})["send"] == []                 # nothing changed
    same_text_new_facts = fx.edit_sentence(page, "s3", fact_ids=["f_price_fern", "f_dur"])
    sc = sticky.judge_scope(same_text_new_facts, mem, {})
    assert sc["changed"] == ["s3"] and sc["sections"] == ["cost"]          # facts are part of the key
    moved = fx.edit_sentence(page, "s3", text="Ganz anderer Satz.")
    assert sticky.judge_scope(moved, mem, {})["changed"] == ["s3"]


def test_merge_verdicts_keeps_old_verdicts_for_unchanged_text_and_takes_new_for_changed():
    from pipeline.build import sticky
    page = fx.good_page()
    judge = fx.judge_ok(page)
    mem = sticky.verdict_memory(judge, page, {})
    moved = fx.edit_sentence(page, "s3", text="Ganz anderer Satz.")
    sc = sticky.judge_scope(moved, mem, {})
    new = {"sentences": [{"id": "s3", "verdict": "partly", "reason": "x"}],
           "coverage": [{"section": "cost", "answer": "no", "reason": "x"}], "tone": []}
    merged = sticky.merge_verdicts(new, moved, mem, sc, {})
    by = {v["id"]: v["verdict"] for v in merged["sentences"]}
    assert by["s3"] == "partly" and by["s1"] == "supported"
    assert {c["section"]: c["answer"] for c in merged["coverage"]}["cost"] == "no"
    assert {c["section"]: c["answer"] for c in merged["coverage"]}["admission"] == "yes"

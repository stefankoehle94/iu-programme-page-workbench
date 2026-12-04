"""The user's plan (2026-12-03), item 2: evals that recheck every check. A check counts only
when it fails its planted-bad page and passes the known-good page; judge evals grade labelled
sentences and never pass without an answer."""
import json

import pytest

from pipeline.build import evals
from pipeline.build import gates as gates_mod
from tests.evals.check_cases import BAD, good
from tests.planted_errors.build import fixtures as fx

CFG = fx.legacy_build_cfg()   # the eval page has the legacy sections; the catalogue rows are the real ones


def test_every_workbench_check_has_an_eval():
    assert set(BAD) == set(CFG["checks"]), set(CFG["checks"]) ^ set(BAD)


def test_the_good_page_passes_every_check():
    st = evals.row_statuses(good(), CFG)
    assert all(v == "pass" for v in st.values()), {k: v for k, v in st.items() if v != "pass"}


@pytest.mark.parametrize("row", sorted(CFG["checks"]))
def test_each_check_fails_its_planted_bad_page(row):
    r = evals.check_eval(row, good(), BAD[row](), CFG)
    assert r["counts"], r


def test_plant_a_check_that_always_passes_is_caught(monkeypatch):
    """The eval exists to catch "checks passing that should not pass"."""
    monkeypatch.setattr(gates_mod, "check_numbers",
                        lambda page, facts: gates_mod.CheckResult("numbers_in_facts", "gate", True, None, []))
    r = evals.check_eval("numbers_in_facts", good(), BAD["numbers_in_facts"](), CFG)
    assert r["counts"] is False and r["bad"] == "pass"


# ---------- judge evals ----------

CASES = evals.load_labelled()


def test_labelled_cases_cover_every_verdict_and_tone():
    labels = {c["label"] for c in CASES}
    assert {"supported", "partly", "unsupported", "framing_ok", "framing_has_claim"} <= labels
    assert {"ok", "bad"} <= {c["tone"] for c in CASES if "tone" in c}
    assert len({c["id"] for c in CASES}) == len(CASES)


def _answer(verdict, tone=()):
    return {"sentences": [{"id": "s1", "verdict": verdict, "reason": "x"}], "coverage": [],
            "tone": [{"rule": "du", "id": "s1", "evidence": "Sie", "fix": "x"} for _ in tone]}


def test_without_cached_answers_every_case_is_not_run_never_passed():
    out = evals.judge_eval(CASES, {})
    assert out["passed"] == 0 and len(out["not_run"]) == len(CASES) and not out["failed"]


def test_a_correct_judge_passes_every_case():
    cache = {evals.case_key(c): _answer(c["label"], [1] if c.get("tone") == "bad" else ())
             for c in CASES}
    out = evals.judge_eval(CASES, cache)
    assert out["passed"] == len(CASES), out["failed"]


@pytest.mark.parametrize("case_id,wrong", [("partly_added_condition", "supported"),
                                           ("framing_hidden_claim", "framing_ok"),
                                           ("unsupported_invented_number", "partly")])
def test_plant_a_lenient_judge_is_caught(case_id, wrong):
    cache = {evals.case_key(c): _answer(wrong if c["id"] == case_id else c["label"],
                                        [1] if c.get("tone") == "bad" else ())
             for c in CASES}
    out = evals.judge_eval(CASES, cache)
    assert [r["id"] for r in out["failed"]] == [case_id]


def test_plant_a_judge_missing_tone_is_caught():
    cache = {evals.case_key(c): _answer(c["label"]) for c in CASES}
    out = evals.judge_eval(CASES, cache)
    assert {r["id"] for r in out["failed"]} == {c["id"] for c in CASES if c.get("tone") == "bad"}


def test_live_run_only_through_the_given_runner_and_writes_the_cache(tmp_path):
    calls = []

    def runner(*, system, user, schema, model):
        calls.append(model)
        return _answer("supported")
    out = evals.run_live(CASES[:2], runner, "judge-model", cache_path=tmp_path / "c.json")
    assert calls == ["judge-model"] * 2 and json.loads((tmp_path / "c.json").read_text())
    assert out["passed"] + len(out["failed"]) == 2


# ---------- the committed cache gates the suite (Control 2026-12-03) ----------

def test_cached_judge_answers_have_no_failure():
    """A failed cached case fails the suite; a case without an answer stays not run."""
    cache = json.loads(evals.CACHE.read_text(encoding="utf-8")) if evals.CACHE.exists() else {}
    out = evals.judge_eval(CASES, cache)
    assert not out["failed"], out["failed"]


def test_a_changed_judge_prompt_invalidates_the_cache():
    """Old answers never grade a new prompt: the key includes the judge prompt."""
    case = CASES[0]
    assert evals.case_key(case) != evals.case_key(case, prompt="other prompt")


def test_judge_prompt_names_formal_address_and_keyword_fragments():
    text = (evals.ROOT / "prompts" / "judge.md").read_text(encoding="utf-8")
    assert "Sie" in text and "keyword fragment" in text
    assert "not a reason for `partly`" in text

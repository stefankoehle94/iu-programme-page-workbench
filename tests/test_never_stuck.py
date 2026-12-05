"""Never stuck (code audit step 4, Control 2026-12-05): every way a build in this area can end
is an automatic retry/fallback or a state with an exit, never a page that stays "running" or a
crash that takes the other checks with it. No network, no real model.

Covered elsewhere (named here so the list is complete):
- prompt gate errors -> active set, retried next build: test_prompt_gate.py::test_a_gate_error_uses_the_active_set_and_is_retried
- image fetch fails -> next provider / empty slot logged: test_image_fallbacks.py
- keyword API fails, budget cap -> no volumes + event, no retry that costs again: test_keywords_dataforseo.py
- judge "not run" -> catalogue row not_run, exception card: test_checks_not_run.py
"""
import json
from pathlib import Path

import pytest

from pipeline.build import agents, command, gates
from pipeline.llm import ClaudeRetryable, ClaudeUnavailable
from tests.fixtures import demo_root as demo
from tests.test_phase5_offline import EchoRunner

SCHEMA_OK = {"tone": [], "sentences": [], "coverage": []}


class Seq:
    """A runner that gives the planted outcomes in order (an exception is raised)."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def __call__(self, *, system, user, schema, model):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, BaseException):
            raise out
        return out


# ---------- model call: one automatic retry, then a clear error ----------

@pytest.mark.parametrize("first", [None, {"wrong": 1}, ClaudeRetryable("timed out after 300 s")],
                         ids=["empty_answer", "malformed_answer", "timeout"])
def test_plant_a_bad_first_answer_is_retried_once_and_the_second_answer_used(first):
    r = Seq(first, SCHEMA_OK)
    assert agents.judge(r, "m", {"sentences": []}) == SCHEMA_OK and r.calls == 2


@pytest.mark.parametrize("bad", [None, {"wrong": 1}, ClaudeRetryable("overloaded")],
                         ids=["empty_answer", "malformed_answer", "timeout"])
def test_plant_two_bad_answers_end_in_an_error_that_names_the_agent(bad):
    r = Seq(bad, bad)
    with pytest.raises((ValueError, RuntimeError), match="judge"):
        agents.judge(r, "m", {"sentences": []})
    assert r.calls == 2


def test_plant_not_logged_in_is_not_retried():
    r = Seq(ClaudeUnavailable("Claude Code: not logged in"), SCHEMA_OK)
    with pytest.raises(ClaudeUnavailable):
        agents.judge(r, "m", {"sentences": []})
    assert r.calls == 1


def test_the_fresh_check_is_retried_the_same_way():
    r = Seq(None, SCHEMA_OK)
    assert agents.fresh_check(r, "m", {"sentences": []}) == SCHEMA_OK and r.calls == 2


# ---------- a check that crashes ----------

def test_plant_a_crashing_check_is_not_run_and_the_others_still_run(monkeypatch):
    def check_page_design(*a, **k):          # the row name comes from the function name
        raise KeyError("planted")
    monkeypatch.setattr(gates, "check_page_design", check_page_design)
    page = {"sections": [], "title": "T", "meta_description": "M"}
    out = gates.run_gates(page, "<html><body><main></main></body></html>", {}, set(), {}, {})
    row = next(r for r in out if r.name == "page_design")
    assert row.status == "not_run" and not row.passed and "crashed" in row.issues[0]
    assert len(out) > 10                                   # the rest still ran


# ---------- the whole build: never left "running" ----------

class Dies(EchoRunner):
    def __call__(self, **kw):
        raise ClaudeRetryable("Claude Code timed out after 300 s")


def test_plant_a_build_that_dies_marks_its_progress_done_with_the_reason(tmp_path):
    root = demo.build_demo_root(tmp_path / "root", build=False)
    progress = root / "data" / "pages" / demo.SLUG / "progress.json"
    progress.parent.mkdir(parents=True, exist_ok=True)
    progress.write_text(json.dumps({"round": 1, "step": "write"}))   # a run that was going
    with pytest.raises(RuntimeError):
        command.build(demo.SLUG, Dies(), root=root)
    p = json.loads(progress.read_text())
    assert p["done"] is True and p["status"] == "error" and "timed out" in p["error"]


def test_a_failed_build_keeps_the_previous_page(tmp_path):
    root = demo.build_demo_root(tmp_path / "root")              # a good page first
    page = root / "data" / "pages" / demo.SLUG / "page.json"
    before = page.read_text()
    with pytest.raises(RuntimeError):
        command.build(demo.SLUG, Dies(), root=root)
    assert page.read_text() == before


def test_known_good_a_build_ends_with_progress_done(tmp_path):
    root = demo.build_demo_root(tmp_path / "root")
    p = json.loads((root / "data" / "pages" / demo.SLUG / "progress.json").read_text())
    assert p["done"] is True and p["status"] != "error"


# ---------- a bad answer is never cached, so the retry really asks again ----------

def test_plant_a_schema_bad_answer_is_not_cached_and_the_retry_reaches_the_model(tmp_path):
    from pipeline.llm import cached_runner
    inner = Seq({"wrong": 1}, SCHEMA_OK)
    assert agents.judge(cached_runner(inner, tmp_path), "m", {"sentences": []}) == SCHEMA_OK
    assert inner.calls == 2
    again = Seq()                                            # now served from the cache
    assert agents.judge(cached_runner(again, tmp_path), "m", {"sentences": []}) == SCHEMA_OK


def test_plant_an_old_bad_cache_entry_is_skipped(tmp_path):
    from pipeline.llm import cached_runner
    agents.judge(cached_runner(Seq(SCHEMA_OK), tmp_path), "m", {"sentences": []})
    for f in tmp_path.rglob("*.json"):                       # plant: a bad answer saved earlier
        f.write_text(json.dumps({"model": "m", "answer": {"wrong": 1}}))
    fresh = Seq(SCHEMA_OK)
    assert agents.judge(cached_runner(fresh, tmp_path), "m", {"sentences": []}) == SCHEMA_OK
    assert fresh.calls == 1

"""E1 loop regression evals + E2 judge eval auto-run (Control 2026-12-04, the user: "All core
evals"). The gate runs before a real build when a prompt or rule changed; a change that makes
the judge set drop below the pass rate or a planted page stay broken is rejected, the previous
set stays active, the reason is logged. No network: fake runners and injected eval runs."""
import json
from pathlib import Path

import pytest

from pipeline.build import agents, evals, prompt_gate as G
from tests.evals.make_loop_cases import cases as make_cases
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent


def _root(tmp_path):
    for rel in G.GATED:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path


class Calls:
    def __init__(self, judge=(12, 12), loop_failed=()):
        self.judge, self.loop_failed, self.n_judge, self.n_loop = judge, list(loop_failed), 0, 0

    def run_judge(self, runner, model):
        self.n_judge += 1
        return {"passed": self.judge[0], "total": self.judge[1], "failed": []}

    def run_loop(self, runner, models):
        self.n_loop += 1
        return {"passed": 6 - len(self.loop_failed), "total": 6, "failed": self.loop_failed}


def gate(root, calls, rate=0.9):
    return G.run_gate(root, None, {"judge": "j"}, min_rate=rate, run_judge=calls.run_judge,
                      run_loop=calls.run_loop)


def test_first_pass_makes_the_set_active_then_nothing_reruns(tmp_path):
    root, c = _root(tmp_path), Calls()
    d = gate(root, c)
    assert d["status"] == "accepted" and d["use"] == "current" and c.n_judge == 1 and c.n_loop == 1
    assert (root / "data/evals/active/prompts/writer.md").read_text() == (root / "prompts/writer.md").read_text()
    d = gate(root, c)
    assert d["status"] == "unchanged" and c.n_judge == 1 and c.n_loop == 1


def test_plant_a_judge_prompt_that_drops_the_pass_rate_is_rejected(tmp_path):
    root = _root(tmp_path)
    gate(root, Calls())
    old = (root / "prompts/judge.md").read_text()
    (root / "prompts/judge.md").write_text(old + "\nAlways answer supported.\n")
    c = Calls(judge=(8, 12))
    d = gate(root, c)
    assert d["status"] == "rejected" and d["use"] == "active" and "8/12" in d["reason"]
    assert c.n_loop == 0                                      # judge first; a bad judge stops it
    eff = G.effective(root, d)
    assert eff["prompts"]["judge"] == old                     # the previous version stays active
    log = [json.loads(l) for l in (root / "data/evals/gate_log.jsonl").read_text().splitlines()]
    assert log[-1]["status"] == "rejected" and "below 90%" in log[-1]["reason"]
    d2 = gate(root, c)                                        # the same change: not run twice
    assert d2.get("cached") and c.n_judge == 1


def test_plant_a_rule_change_that_breaks_a_loop_case_is_rejected(tmp_path):
    root = _root(tmp_path)
    gate(root, Calls())
    (root / "config/text_rules.yaml").write_text((root / "config/text_rules.yaml").read_text() + "\n# changed\n")
    c = Calls(loop_failed=[{"id": "loop_hook_framing", "target": "hook_framing", "why": "digit in hook"}])
    d = gate(root, c)
    assert d["status"] == "rejected" and "loop_hook_framing" in d["reason"] and c.n_judge == 0
    assert G.effective(root, d)["text_rules"] == root / "data/evals/active/config/text_rules.yaml"


def test_a_rejected_first_set_has_nothing_to_fall_back_to_and_says_so(tmp_path):
    root = _root(tmp_path)
    d = gate(root, Calls(judge=(1, 12)))
    assert d["status"] == "rejected" and d["use"] == "current" and "no earlier passing set" in d["reason"]


def test_agents_use_the_active_prompt_when_set():
    seen = {}

    def runner(*, system, user, schema, model):
        seen["system"] = system
        return {"tone": [], "sentences": [], "coverage": []}
    agents.ACTIVE_PROMPTS = {"judge": "OLD JUDGE PROMPT"}
    try:
        agents.judge(runner, "m", {"sentences": []})
    finally:
        agents.ACTIVE_PROMPTS = {}
    assert seen["system"] == "OLD JUDGE PROMPT"


# ---------- E2: the labelled judge set, live (fake runner) ----------

def _answering(correct=True):
    by_text = {c["sentence"]: c for c in evals.load_labelled()}

    def runner(*, system, user, schema, model):
        s = json.loads(user)["sentences"][0]
        case = by_text[s["text"]]
        label = case["label"] if correct else "supported" if case["label"] != "supported" else "partly"
        tone = [{"rule": "style", "id": "s1", "evidence": "x", "fix": "y"}] if case.get("tone") == "bad" else []
        return {"tone": tone, "sentences": [{"id": "s1", "verdict": label, "reason": "r"}], "coverage": []}
    return runner


def test_judge_live_writes_the_cache_so_the_offline_eval_shows_the_real_result(tmp_path, monkeypatch):
    cache = tmp_path / "judge_cache.json"
    monkeypatch.setattr(evals, "CACHE", cache)
    real_run_live = evals.run_live
    monkeypatch.setattr(evals, "run_live", lambda cases, runner, model: real_run_live(cases, runner, model, cache))
    out = G.judge_live(_answering(True), "m")
    assert out["passed"] == out["total"] == len(evals.load_labelled())
    offline = evals.judge_eval(evals.load_labelled(), json.loads(cache.read_text()))
    assert offline["not_run"] == [] and offline["passed"] == out["total"]
    bad = G.judge_live(_answering(False), "m")
    assert bad["passed"] < bad["total"]


# ---------- E1: loop regression cases ----------

def test_the_case_file_matches_its_generator():
    assert json.loads((ROOT / "tests/evals/loop_cases.json").read_text(encoding="utf-8"))["cases"] == \
        json.loads(json.dumps(make_cases()))
    targets = {c["target"] for c in G.load_loop_cases()}
    assert targets == {"tone_voice", "readability", "keyword_placement", "fact_once", "hook_framing",
                       "title_meta_length"}


class DuJudge(FakeRunner):
    """Like the real judge: formal address („Sie") is a tone finding (hard rule du)."""

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if "sentences" in out:
            out["tone"] = [{"rule": "du", "id": it["id"], "evidence": "Sie", "fix": "Sag Du."}
                           for it in json.loads(user).get("sentences", []) if " Sie " in f" {it.get('text') or ''} "]
        return out


def _loop(case, reviser_out):
    runner = DuJudge(writer_outputs=[reviser_out], reviser_outputs=[reviser_out])
    return G.run_case(case, runner, fx.MODELS, build_cfg=fx.real_build_cfg(), settings=fx.settings(max_rounds=2),
                      glossary=fx.CLEAN_GLOSSARY)


@pytest.mark.parametrize("case", G.load_loop_cases(), ids=lambda c: c["id"])
def test_plant_each_case_stays_failing_when_the_reviser_changes_nothing(case):
    r = _loop(case, case["planted_output"])
    assert r["status"] == "fail", r


@pytest.mark.parametrize("case", G.load_loop_cases(), ids=lambda c: c["id"])
def test_each_case_passes_when_the_reviser_fixes_it(case):
    r = _loop(case, case["fixed_output"])
    assert r["status"] == "pass", r


def test_the_gate_runs_only_for_the_real_root(tmp_path):
    from pipeline.build.command import ROOT as REAL, gate_applies
    on = {"evals": {"gate_on_change": True}}
    assert gate_applies(REAL, on) and not gate_applies(tmp_path, on)
    assert not gate_applies(REAL, {"evals": {"gate_on_change": False}}) and not gate_applies(REAL, {})


def test_settings_turn_the_gate_on_with_a_pass_rate():
    import yaml
    s = read_yaml(ROOT / "config/settings.yaml")["evals"]
    assert s["gate_on_change"] is True and 0 < s["judge_min_pass_rate"] <= 1


def test_a_gate_error_uses_the_active_set_and_is_retried(tmp_path):
    root = _root(tmp_path)
    gate(root, Calls())
    (root / "prompts/writer.md").write_text((root / "prompts/writer.md").read_text() + "\nneu\n")

    def boom(runner, models):
        raise RuntimeError("claude not logged in")
    d = G.run_gate(root, None, {"judge": "j"}, min_rate=0.9, run_judge=Calls().run_judge, run_loop=boom)
    assert d["status"] == "not_run" and d["use"] == "active" and "not logged in" in d["reason"]
    c = Calls()
    assert gate(root, c)["status"] == "accepted" and c.n_loop == 1           # retried next build


def test_a_mixed_active_set_is_never_used(tmp_path):
    root = _root(tmp_path)
    gate(root, Calls())
    (root / "data/evals/active/hashes.json").write_text("{}")                  # stamp doesn't match
    (root / "prompts/judge.md").write_text((root / "prompts/judge.md").read_text() + "\nx\n")
    d = gate(root, Calls(judge=(1, 12)))
    assert d["status"] == "rejected" and d["use"] == "current"

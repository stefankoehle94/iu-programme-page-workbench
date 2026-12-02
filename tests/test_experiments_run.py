"""Phase 8: run one experiment end to end (pipeline/experiments/run.py), all in tmp_path.

Arms: current = "control", challenger = "default" (the two variants config/simulation.yaml
has visitor behaviour for). Small baseline/mde, so the plan needs only a few visitors.
"""
import copy
import json

import pytest
import yaml

from pipeline.decisions import load_decisions
from pipeline.experiments.plan import load_plan
from pipeline.experiments.run import run_experiment
from pipeline.tracking.events import ROOT, append_events, load_tracking_config, read_events
from tests.planted_errors.experiments import fixtures as fx

SECTIONS = {"default": ["hero", "cost", "career", "next_step"], "control": []}


@pytest.fixture(scope="module")
def sim_cfg():
    return yaml.safe_load((ROOT / "config" / "simulation.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tracking_cfg():
    return load_tracking_config()


def run(tmp_path, sim_cfg, tracking_cfg, spec=None, rule=None, name="w"):
    base = tmp_path / name
    kwargs = dict(exp_dir=base / "experiments", events_path=base / "events.jsonl",
                  decisions_dir=base / "decisions", sim_cfg=sim_cfg, tracking_cfg=tracking_cfg,
                  sections=SECTIONS)
    result = run_experiment(spec or fx.spec(), rule or fx.rule(), **kwargs)
    return result, kwargs


def real_event():
    return {"event": "page_view", "page": fx.SLUG, "variant": "control", "intent": "none",
            "view_id": "real-1", "ts": "2026-12-01T08:00:00Z", "simulated": False}


def test_run_writes_plan_result_report_and_log(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    exp = kw["exp_dir"] / "exp-cta-1"
    assert all((exp / f).is_file() for f in ("plan.json", "result.json", "report.md"))
    assert (kw["exp_dir"] / "log.jsonl").is_file()


def test_run_freezes_the_plan_it_used(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    assert load_plan(kw["exp_dir"], "exp-cta-1")["spec"] == fx.spec()


def test_run_simulates_exactly_the_planned_visits(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    plan = load_plan(kw["exp_dir"], "exp-cta-1")
    views = [e for e in read_events(kw["events_path"]) if e["event"] == "page_view"]
    assert len(views) == plan["visits"]


def test_run_events_are_simulated_and_in_one_run(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    events = read_events(kw["events_path"])
    assert events and all(e["simulated"] is True for e in events)
    assert len({e["run_id"] for e in events}) == 1


def test_run_only_uses_the_two_arms(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    assert {e["variant"] for e in read_events(kw["events_path"])} <= {"control", "default"}


def test_run_uses_the_spec_split(tmp_path, sim_cfg, tracking_cfg):
    spec = fx.spec(split={"control": 0.9, "default": 0.1})
    _, kw = run(tmp_path, sim_cfg, tracking_cfg, spec=spec)
    views = [e["variant"] for e in read_events(kw["events_path"]) if e["event"] == "page_view"]
    assert views.count("control") > views.count("default") * 3


def test_run_does_not_change_the_callers_sim_config(tmp_path, sim_cfg, tracking_cfg):
    before = copy.deepcopy(sim_cfg)
    run(tmp_path, sim_cfg, tracking_cfg)
    assert sim_cfg == before


def test_run_report_first_line_says_simulated(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    text = (kw["exp_dir"] / "exp-cta-1" / "report.md").read_text(encoding="utf-8")
    assert text.splitlines()[0].startswith("SIMULATED")


def test_run_report_lists_what_was_not_measured(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    text = (kw["exp_dir"] / "exp-cta-1" / "report.md").read_text(encoding="utf-8")
    assert "Not measured" in text and "Time on page" in text


def test_run_result_carries_stats_and_a_decision(tmp_path, sim_cfg, tracking_cfg):
    result, kw = run(tmp_path, sim_cfg, tracking_cfg)
    on_disk = json.loads((kw["exp_dir"] / "exp-cta-1" / "result.json").read_text(encoding="utf-8"))
    assert result["decision"]["action"] in ("winner", "hold", "not_run")
    assert on_disk["decision"] == result["decision"]
    assert set(on_disk["stats"]) <= {"control", "default"}


def test_run_stats_views_add_up_to_the_planned_visits(tmp_path, sim_cfg, tracking_cfg):
    result, kw = run(tmp_path, sim_cfg, tracking_cfg)
    plan = load_plan(kw["exp_dir"], "exp-cta-1")
    assert sum(a["views"] for a in result["stats"].values()) == plan["visits"]


def test_run_decision_is_logged_in_the_decision_log_for_tracking(tmp_path, sim_cfg, tracking_cfg):
    result, kw = run(tmp_path, sim_cfg, tracking_cfg)
    decisions = load_decisions(kw["decisions_dir"], fx.SLUG)
    assert len(decisions) == 1
    d = decisions[0]
    assert (d["step"], d["subject"], d["who"]) == ("tracking", "exp-cta-1", "pipeline")
    assert d["reason"].strip()


def test_run_decision_action_matches_the_result(tmp_path, sim_cfg, tracking_cfg):
    result, kw = run(tmp_path, sim_cfg, tracking_cfg)
    expected = {"winner": "winner", "hold": "hold", "not_run": "hold"}[result["decision"]["action"]]
    assert load_decisions(kw["decisions_dir"], fx.SLUG)[0]["action"] == expected


def test_run_decision_evidence_has_the_thresholds(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    ev = load_decisions(kw["decisions_dir"], fx.SLUG)[0]["evidence"]
    assert ev["alpha"] == 0.05 and ev["power"] == 0.8 and ev["guardrail_tolerance"] == 0.02
    assert "min_per_arm" in ev


def test_run_log_has_a_freeze_line_then_a_result_line(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    lines = [json.loads(l) for l in (kw["exp_dir"] / "log.jsonl").read_text("utf-8").splitlines()]
    assert [l["kind"] for l in lines] == ["freeze", "result"]
    assert all(l["experiment"] == "exp-cta-1" and l["at"] for l in lines)


def test_run_second_call_raises_already_ran(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    with pytest.raises(ValueError, match="already ran"):
        run_experiment(fx.spec(), fx.rule(), **kw)


def test_run_second_call_changes_nothing(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    files = [kw["exp_dir"] / "exp-cta-1" / "result.json", kw["events_path"],
             kw["exp_dir"] / "log.jsonl", kw["decisions_dir"] / f"{fx.SLUG}.jsonl"]
    before = [f.read_bytes() for f in files]
    with pytest.raises(ValueError):
        run_experiment(fx.spec(), fx.rule(), **kw)
    assert [f.read_bytes() for f in files] == before


def test_run_with_a_changed_spec_after_the_first_run_is_refused(tmp_path, sim_cfg, tracking_cfg):
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    with pytest.raises(ValueError):
        run_experiment(fx.spec(mde=0.3), fx.rule(), **kw)


def test_run_invalid_spec_raises_and_writes_nothing(tmp_path, sim_cfg, tracking_cfg):
    with pytest.raises(ValueError):
        run(tmp_path, sim_cfg, tracking_cfg, spec=fx.spec(hypothesis=""))
    base = tmp_path / "w"
    assert not (base / "events.jsonl").exists()
    assert not (base / "decisions").exists() or list((base / "decisions").iterdir()) == []


def test_run_same_seed_in_fresh_dirs_gives_the_same_numbers(tmp_path, sim_cfg, tracking_cfg):
    a, kw_a = run(tmp_path, sim_cfg, tracking_cfg, name="a")
    b, kw_b = run(tmp_path, sim_cfg, tracking_cfg, name="b")
    assert a["stats"] == b["stats"]
    assert a["decision"] == b["decision"]
    read = lambda kw: json.loads((kw["exp_dir"] / "exp-cta-1" / "result.json").read_text("utf-8"))
    assert read(kw_a)["stats"] == read(kw_b)["stats"]
    assert read(kw_a)["decision"] == read(kw_b)["decision"]


def test_run_same_seed_gives_the_same_events(tmp_path, sim_cfg, tracking_cfg):
    _, kw_a = run(tmp_path, sim_cfg, tracking_cfg, name="a")
    _, kw_b = run(tmp_path, sim_cfg, tracking_cfg, name="b")
    assert read_events(kw_a["events_path"]) == read_events(kw_b["events_path"])


def test_run_another_seed_gives_other_events(tmp_path, sim_cfg, tracking_cfg):
    _, kw_a = run(tmp_path, sim_cfg, tracking_cfg, name="a")
    _, kw_b = run(tmp_path, sim_cfg, tracking_cfg, spec=fx.spec(seed=8), name="b")
    assert read_events(kw_a["events_path"]) != read_events(kw_b["events_path"])


def test_run_keeps_real_events_already_in_the_file(tmp_path, sim_cfg, tracking_cfg):
    base = tmp_path / "w"
    append_events(base / "events.jsonl", [real_event()])
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    real = read_events(kw["events_path"], simulated=False)
    assert real == [real_event()]


def test_run_does_not_count_real_events(tmp_path, sim_cfg, tracking_cfg):
    base = tmp_path / "w"
    append_events(base / "events.jsonl", [{**real_event(), "view_id": f"real-{i}"} for i in range(30)])
    result, kw = run(tmp_path, sim_cfg, tracking_cfg)
    plan = load_plan(kw["exp_dir"], "exp-cta-1")
    assert sum(a["views"] for a in result["stats"].values()) == plan["visits"]


def test_run_keeps_simulated_events_of_other_runs(tmp_path, sim_cfg, tracking_cfg):
    other = {**real_event(), "simulated": True, "run_id": "sim-other-seed1", "view_id": "sim-x"}
    append_events(tmp_path / "w" / "events.jsonl", [other])
    _, kw = run(tmp_path, sim_cfg, tracking_cfg)
    assert other in read_events(kw["events_path"])


def test_crash_before_the_end_leaves_no_result_so_the_test_can_run(tmp_path, sim_cfg,
                                                                    tracking_cfg, monkeypatch):
    import pipeline.experiments.run as run_mod

    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(run_mod, "append_decision", boom)
    with pytest.raises(RuntimeError):
        run(tmp_path, sim_cfg, tracking_cfg)
    assert not (tmp_path / "w" / "experiments" / "exp-cta-1" / "result.json").exists()


def test_run_stores_the_tested_page_and_variant_hashes(tmp_path, sim_cfg, tracking_cfg):
    base = tmp_path / "w"
    result = run_experiment(fx.spec(), fx.rule(), exp_dir=base / "experiments",
                            events_path=base / "events.jsonl", decisions_dir=base / "decisions",
                            sim_cfg=sim_cfg, tracking_cfg=tracking_cfg, sections=SECTIONS,
                            page_hash="p" * 64, variant_hashes={"default": "v" * 64})
    assert result["page_hash"] == "p" * 64 and result["variant_hashes"] == {"default": "v" * 64}

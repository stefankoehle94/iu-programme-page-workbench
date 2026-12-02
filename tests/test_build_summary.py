"""The one-line summary of `build` names the round that decided (Control 2026-12-02: the Soziale
Arbeit rebuild printed round 3 "failed claims_cited" while round 1 was released)."""
from pipeline.build import command
import pytest

from tests.fixtures import demo_root as demo
from tests.test_phase5_offline import EchoRunner

SLUG = demo.SLUG


@pytest.fixture
def root(tmp_path):
    return demo.build_demo_root(tmp_path / "root", build=False)


def fake(passed_round=None, kept_round=None):
    def _fake(programme, fact_doc_, runner, **kw):
        rounds = [{"round": n, "failed": f, "gates": [], "score": {"total": t}, "diagnosis": []}
                  for n, f, t in ((1, [], 85.1), (2, ["x"], 70.0), (3, ["claims_cited"], 87.9))]
        status = "auto_released" if passed_round else "exception"
        report = {"programme": programme["slug"], "models": {}, "gaps": [], "usable_facts": 1,
                  "rounds": rounds, "passed_round": passed_round, "kept_round": kept_round,
                  "decision": {"status": status, "reason": "r", "top_fact_gaps": [],
                               "not_run": [], "note": ""}, "accepted_gaps": []}
        return {"status": status, "page": None, "html": None, "report": report}
    return _fake


def test_summary_shows_the_released_round_not_the_last_one(root, monkeypatch):
    monkeypatch.setattr(command, "build_page", fake(passed_round=1))
    _, summary = command.build(SLUG, EchoRunner(), root=root)
    assert "round 1 of 3" in summary and "score 85.1" in summary
    assert "claims_cited" not in summary and "87.9" not in summary


def test_summary_shows_the_kept_round_of_an_exception(root, monkeypatch):
    monkeypatch.setattr(command, "build_page", fake(kept_round=2))
    _, summary = command.build(SLUG, EchoRunner(), root=root)
    assert "round 2 of 3" in summary and "score 70.0" in summary and "failed gates ['x']" in summary

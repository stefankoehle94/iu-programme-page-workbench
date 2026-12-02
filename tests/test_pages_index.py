"""One row per programme for the Overview (reset 2026-12-02: one overview page per programme),
and the plain decision buttons on a card. "No page yet" is the normal start."""
import json

import pytest

from app.pages_index import choices_for, programme_rows, resolve_kwargs
from pipeline.decisions import append_decision, load_decisions, open_exceptions

PROGS = [{"slug": "p1", "name": "Programme One", "degree": "B.A.", "hub_url": "https://www.iu.de/bachelor/p1/"},
         {"slug": "p2", "name": "Programme Two", "degree": "B.Sc."}]


def _page(root, slug, status="auto_released", score=85.0):
    d = root / "data" / "pages" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.html").write_text("<html><body>p</body></html>")
    (d / "report.json").write_text(json.dumps({
        "status": status, "built_at": "2026-12-02T16:59:00+00:00", "kept_round": 1,
        "rounds": [{"score": {"total": score}, "gates": []}],
        "decision": {"status": status, "reason": "keywords below minimum"}}))


@pytest.fixture
def root(tmp_path):
    _page(tmp_path, "p1", status="exception", score=70.0)
    append_decision(tmp_path / "data" / "decisions", "p1", step="write", subject="run:write",
                    action="exception", exception_kind="hard_fail_3x",
                    reason="no pass after 3 rounds", evidence={})
    return tmp_path


def _rows(root):
    return {r["programme"]: r for r in programme_rows(PROGS, root)}


def test_one_row_per_programme_in_config_order(root):
    assert [r["programme"] for r in programme_rows(PROGS, root)] == ["p1", "p2"]


def test_built_page_row(root):
    r = _rows(root)["p1"]
    assert r["status"] == "held back" and r["score"] == 70.0 and r["url"].endswith("/p1/")
    assert [e["reason"] for e in r["open_items"]] == ["no pass after 3 rounds"]


def test_plant_programme_without_a_page_reads_no_page_yet(root):
    """PLANT: an empty programme must read 'no page yet', never released or 0 problems = fine."""
    r = _rows(root)["p2"]
    assert r["status"] == "no page yet" and r["score"] is None and r["path"] is None


def test_plant_report_without_status_is_unknown_not_released(root):
    (root / "data/pages/p1/report.json").write_text(json.dumps({"rounds": []}))
    assert _rows(root)["p1"]["status"] == "status unknown"


def test_plant_broken_log_is_flagged(root):
    (root / "data/decisions/p1.jsonl").write_text("{broken\n")
    assert _rows(root)["p1"]["log_broken"]


@pytest.mark.parametrize("choice,closes", [("approve", True), ("reject", True), ("comment", False)])
def test_resolve_in_place_logs_and_closes_only_on_a_decision(root, choice, closes):
    exc = open_exceptions(load_decisions(root / "data/decisions", "p1"))[0]
    for kw in resolve_kwargs(exc, choice, "checked it"):
        append_decision(root / "data/decisions", "p1", **kw)
    log = load_decisions(root / "data/decisions", "p1")
    assert log[-1]["who"] == "user" and "checked it" in log[-1]["reason"]
    assert (exc["id"] not in {e["id"] for e in open_exceptions(log)}) is closes


def test_reason_is_optional_comment_needs_text(root):
    exc = open_exceptions(load_decisions(root / "data/decisions", "p1"))[0]
    assert resolve_kwargs(exc, "approve", " ")[0]["reason"] == "Approved by the user"
    with pytest.raises(ValueError):
        resolve_kwargs(exc, "comment", "")


def test_gap_card_closes_as_known_gap_never_approved():
    exc = {"id": "x", "step": "facts", "subject": "field:price", "exception_kind": "top_fact_gap"}
    assert [c[0] for c in choices_for(exc)] == ["accept_gap", "comment"]
    assert resolve_kwargs(exc, "accept_gap", "")[0]["reason"].startswith("Closed as a known gap")
    with pytest.raises(ValueError):
        resolve_kwargs(exc, "approve", "x")

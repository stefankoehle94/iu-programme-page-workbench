"""Programme monitor (v3 step 2, approved by the user 2026-12-02: "Yes, build v3"): chips per
programme, the last agent run in one line, and what the agents did per page with the reason from
the report. Read only; nothing missing is ever shown as fine."""
import json

import pytest

from app.monitor import agent_rows, chips_html, run_line, why_line


def _page(root, slug, rel, status="auto_released", score=85.0, rounds=(), built_at="2026-12-02T16:59:00+00:00",
          kept=None):
    d = root / "data" / "pages" / slug / rel
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.html").write_text("<html><body>p</body></html>")
    rr = [{"round": i + 1, "agent": "writer" if i == 0 else "reviser", "score": {"total": score},
           "diagnosis": [{"kind": "gate", "name": n, "cause": f"{n} cause"} for n in names]
           + [{"kind": "score", "name": "support", "cause": "partly"}]}
          for i, names in enumerate(rounds or [()])]
    (d / "report.json").write_text(json.dumps({
        "status": status, "built_at": built_at, "kept_round": kept or len(rr), "rounds": rr,
        "decision": {"status": status, "reason": "keywords below minimum" if status != "auto_released" else ""}}))


@pytest.fixture
def root(tmp_path):
    _page(tmp_path, "a", "", rounds=[("price_label",), ()], built_at="2026-12-02T16:56:00+00:00")
    _page(tmp_path, "a", "study_model/fs", status="exception", score=84.9,
          rounds=[("keyword_minimum",), ("price_label", "keyword_minimum"), ("keyword_minimum",)])
    _page(tmp_path, "a", "variant/fs--x", rounds=[()], built_at="2026-12-02T17:17:00+00:00")
    (tmp_path / "data/pages/a/tree.json").write_text(json.dumps({"programme": "a", "pages": [
        {"request_id": "a__overview", "page_type": "overview", "scope": "", "label": "Bachelor A",
         "path": "data/pages/a/default.html"},
        {"request_id": "a__sm__fs", "page_type": "study_model", "scope": "fs", "label": "Fernstudium Bachelor A",
         "path": "data/pages/a/study_model/fs/default.html"},
        {"request_id": "a__v__x", "page_type": "variant", "scope": "fs/x", "label": "X Bachelor A",
         "path": "data/pages/a/variant/fs--x/default.html"},
        {"request_id": "a__sm__ds", "page_type": "study_model", "scope": "ds", "label": "Duales Studium Bachelor A",
         "path": "data/pages/a/study_model/ds/default.html"}]}))
    from pipeline.page_selection import seed, set_switch
    seed("a", [{"layer": "study_model", "scope": "fs"}, {"layer": "study_model", "scope": "ds"},
               {"layer": "variant", "scope": "fs/x"}], tmp_path)
    set_switch("a", "variant", "fs/x", False, "", tmp_path, tmp_path / "data" / "decisions")
    return tmp_path


def test_rows_cover_every_page_in_the_tree_with_result(root):
    rows = {r["key"]: r for r in agent_rows("a", root)}
    assert rows["overview:"]["result"] == "Released" and rows["overview:"]["score"] == 85.0
    assert rows["study_model:fs"]["result"] == "Held back"
    assert rows["study_model:fs"]["action"].endswith("· 3 rounds")


def test_plant_removed_page_is_not_shown_as_released(root):
    """PLANT: a released page the user removed still read 'Released'."""
    assert {r["key"]: r for r in agent_rows("a", root)}["variant:fs/x"]["result"] == "Removed by you"


def test_plant_unbuilt_page_is_not_shown_as_released(root):
    """PLANT: a tree page with no file must read 'Not built', never a result."""
    r = {r["key"]: r for r in agent_rows("a", root)}["study_model:ds"]
    assert r["result"] == "Not built" and r["score"] is None and r["action"] == "—"


def test_why_names_fixed_and_still_failing_gates():
    rep = {"kept_round": 3, "rounds": [
        {"diagnosis": [{"kind": "gate", "name": "keyword_minimum"}]},
        {"diagnosis": [{"kind": "gate", "name": "price_label"}, {"kind": "gate", "name": "keyword_minimum"}]},
        {"diagnosis": [{"kind": "gate", "name": "keyword_minimum"}]}]}
    w = why_line(rep)
    assert "Keyword minimum missed in rounds 1–3: still failing" in w
    assert "Price sentence without its label" in w and "fixed in round 3" in w


def test_why_without_gate_failures_says_so():
    assert why_line({"rounds": [{"diagnosis": [{"kind": "score", "name": "support"}]}]}) == \
        "All checks passed in round 1."


def test_plant_why_without_rounds_is_not_run():
    """PLANT: a report with no rounds must not read 'all checks passed'."""
    assert why_line({}).startswith("not run")


def test_run_line_counts_rounds_and_window(root):
    from datetime import datetime
    hm = lambda s: datetime.fromisoformat(s).astimezone().strftime("%H:%M")  # local, like the rest
    line = run_line(agent_rows("a", root))
    assert f"{hm('2026-12-02T16:56:00+00:00')}–{hm('2026-12-02T17:17:00+00:00')}" in line and "3 pages" in line and "6 writer/reviser rounds" in line
    assert "1 released" in line and "1 held back" in line and "1 removed by you" in line


def test_run_line_with_nothing_built():
    assert run_line([]) == "No agent run yet."


def test_chips_link_each_programme_and_mark_current():
    html = chips_html([{"slug": "a", "name": "A", "state": "waits for you", "waits": 2, "held": 1, "built": 3},
                       {"slug": "b", "name": "B<x>", "state": "all released", "waits": 0, "held": 0, "built": 1}],
                      current="a")
    assert "?screen=workspace&amp;page=a" in html and "A · 2 wait" in html
    assert "B&lt;x&gt; · all released" in html and "aria-current" in html


def test_plant_problem_only_in_a_later_round_than_the_kept_one_is_not_fixed_in_round_4():
    """PLANT (real data): 3 rounds, kept round 2, price label only in round 3 -> said 'fixed in round 4'."""
    rep = {"kept_round": 2, "rounds": [{"diagnosis": []}, {"diagnosis": []},
                                       {"diagnosis": [{"kind": "gate", "name": "price_label"}]}]}
    w = why_line(rep)
    assert "round 4" not in w and "not in the kept round 2" in w


def test_workspace_caption_counts_held_pages_like_the_overview():
    from app.monitor import waits_caption
    assert waits_caption({"exceptions": [], "held_pages": [{"label": "Fernstudium"}], "log_broken": False}) \
        == "1 page held back waits for you: Fernstudium"
    assert waits_caption({"exceptions": [], "held_pages": [], "log_broken": False}) == ""
    assert "can't be read" in waits_caption({"exceptions": [], "held_pages": [], "log_broken": True})


def test_plant_round_without_diagnosis_is_not_run_not_passed():
    """PLANT (review): a round with no diagnosis list read 'All checks passed'."""
    w = why_line({"rounds": [{"round": 1}, {"diagnosis": []}]})
    assert w.startswith("not run") and "round 1" in w


def test_plant_held_back_without_gate_failure_names_its_reason():
    """PLANT (review): 'Held back' next to 'All checks passed' with no reason."""
    w = why_line({"status": "exception", "decision": {"reason": "top facts are gaps: price"},
                  "rounds": [{"diagnosis": []}]})
    assert "All checks passed" not in w and "held back: top facts are gaps: price" in w


def test_plant_built_page_without_status_is_unknown_not_held(root):
    rep = root / "data/pages/a/default.html"
    (rep.parent / "report.json").write_text(json.dumps({"rounds": [{"diagnosis": []}]}))
    r = {r["key"]: r for r in agent_rows("a", root)}["overview:"]
    assert r["result"] == "Status unknown (not run)"


def test_run_line_over_two_days_shows_dates():
    from datetime import datetime, timezone
    rows = [{"built": True, "switch": None, "rounds": 1, "result": "Released",
             "built_at": datetime(2026, 12, d, 12, tzinfo=timezone.utc)} for d in (1, 2)]
    line = run_line(rows)
    assert "01.12." in line and "02.12." in line

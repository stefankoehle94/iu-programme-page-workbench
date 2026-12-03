"""The user, 2026-12-03: "Yes, lead with checks". A held-back page says which checks hold it back
first; the score is a small second line ("picks the best draft, never releases a page alone").
A score that meets its target never stands next to "held back" without the blocking checks."""
import json

from app import page_checks as pc

CFG = {"checks": {
    "tone_voice": {"label": "Tone & voice", "members": ["tone_voice"]},
    "numbers_in_facts": {"label": "Numbers come from facts", "members": ["numbers_in_facts"]},
    "title_meta_h1": {"label": "Title, meta and H1", "members": ["keyword_placement", "seo"]}}}


def _gate(name, status, kind="gate"):
    return {"name": name, "kind": kind, "status": status, "passed": status == "pass", "issues": ["x"]}


REPORT = {"status": "exception", "kept_round": 1, "rounds": [{"score": {"total": 87.9}, "gates": [
    _gate("tone_voice", "fail"), _gate("numbers_in_facts", "fail"), _gate("keyword_placement", "pass"),
    _gate("seo", "fail", kind="score")]}]}


def test_blockers_are_failed_gates_by_catalogue_label():
    assert pc.blocking_labels(REPORT, CFG) == ["Tone & voice", "Numbers come from facts"]


def test_plant_score_above_target_never_leads_when_held_back():
    """PLANT: score 87.9 (target 80) + 2 failed gates: the header names the gates first."""
    h = pc.page_sentence("held back", 0, 2, 87.9, 80, "today", blockers=["Tone & voice", "Numbers come from facts"])
    first, second = h.split("wb-score-line")[0], h.split("wb-score-line")[1]
    assert "Held back by 2 checks: Tone &amp; voice, Numbers come from facts" in first
    assert "87.9" not in first
    assert "Score 87.9 · picks the best draft, never releases a page alone" in second


def test_released_page_keeps_score_with_target():
    h = pc.page_sentence("released", 0, 0, 85.5, 80, None, blockers=[])
    assert "score 85.5 (target 80)" in h and "Held back by" not in h


def test_overview_row_leads_with_checks():
    from app.overview import programme_table_html
    h = programme_table_html([{"programme": "p", "name": "X", "status": "held back", "score": 87.9,
                               "open_items": [], "log_broken": False, "built_at": None,
                               "blockers": ["Tone & voice", "Numbers come from facts"]}], target=80)
    cell = h.split("<td>")[2]
    assert cell.index("by 2 checks: Tone &amp; voice, Numbers come from facts") < cell.index("87.9")
    assert "(target 80)" not in cell


def test_programme_rows_carry_the_blockers(tmp_path):
    import yaml
    from app.pages_index import programme_rows
    (tmp_path / "config").mkdir()
    (tmp_path / "config/build.yaml").write_text(yaml.safe_dump(CFG))
    d = tmp_path / "data/pages/p"
    d.mkdir(parents=True)
    (d / "default.html").write_text("<html></html>")
    (d / "report.json").write_text(json.dumps(REPORT))
    row = programme_rows([{"slug": "p", "name": "X"}], tmp_path)[0]
    assert row["blockers"] == ["Tone & voice", "Numbers come from facts"]

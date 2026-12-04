"""E4: the extractor is measured against labelled facts for two programmes (the user approved
"All core evals" 2026-12-04). This suite re-scores the RECORDED real run offline and blocks a
prompt change without a fresh run, or a run below the config thresholds. Written BEFORE the
code (scoring and gate); the recorded run comes from `python -m pipeline.run extractor-evals`."""
import copy
import json
from pathlib import Path

from pipeline import extractor_evals as ee

ROOT = Path(__file__).resolve().parent.parent
CASE = {"id": "c", "labels": [{"field": "ects", "must": ["180"]},
                              {"field": "duration", "must": ["36", "48"]}]}


def _record():
    p = ROOT / ee.load_config()["record"]
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def test_perfect_proposals_score_one():
    s = ee.score([{"field": "ects", "value": "180 ECTS"},
                  {"field": "duration", "value": "36 oder 48 Monate"}], CASE)
    assert s["precision"] == 1.0 and s["recall"] == 1.0


def test_planted_wrong_value_lowers_precision_and_recall():
    s = ee.score([{"field": "ects", "value": "120 ECTS"},
                  {"field": "duration", "value": "36 oder 48 Monate"}], CASE)
    assert s["precision"] == 0.5 and s["recall"] == 0.5 and s["wrong"][0]["value"] == "120 ECTS"


def test_planted_missing_fact_lowers_recall_only():
    s = ee.score([{"field": "ects", "value": "180 ECTS"}], CASE)
    assert s["precision"] == 1.0 and s["recall"] == 0.5 and s["missed"][0]["field"] == "duration"


def test_unlabelled_fields_are_not_counted():
    s = ee.score([{"field": "ects", "value": "180"}, {"field": "duration", "value": "36, 48"},
                  {"field": "price", "value": "anything"}], CASE)
    assert s["precision"] == 1.0


def test_labels_are_on_the_page():
    """Labels are read from the page, never made up: every must-word is in the page text."""
    for case in ee.load_cases():
        text = ee.case_text(case)
        for lb in case["labels"]:
            assert all(w in text for w in lb["must"]), (case["id"], lb)


def test_two_programmes_are_labelled():
    progs = {c["meta"]["programme"] for c in ee.load_cases()}
    assert {"soziale-arbeit", "psychologie"} <= progs


def test_gate_blocks_a_prompt_change_without_a_run(tmp_path):
    rec = copy.deepcopy(_record())
    assert rec, "no recorded run: python -m pipeline.run extractor-evals"
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "extractor.md").write_text("changed prompt", encoding="utf-8")
    problems = ee.gate(rec, root=tmp_path)
    assert any("prompt changed" in p for p in problems)


def test_gate_blocks_a_run_below_the_threshold():
    rec = copy.deepcopy(_record())
    for cid in rec["cases"]:
        rec["cases"][cid] = []                     # PLANTED: the extractor found nothing
    assert any("recall" in p for p in ee.gate(rec))


def test_current_extractor_prompt_is_cleared_by_the_recorded_run():
    """THE gate: fails when prompts/extractor.md changed without a fresh eval run, or the
    recorded run is below config/extractor_evals.yaml."""
    assert ee.gate(_record()) == []


def test_run_evals_records_hash_and_scores_with_a_fake_extractor():
    class Fake:
        model = "fake"

        def extract(self, sid, text, fields):
            return [{"field": "degree", "value": "B.A.", "quote": "B.A.", "model": None}]
    rec = ee.run_evals(Fake(), sources_cfg={})
    assert rec["prompt_hash"] == ee.prompt_hash() and set(rec["cases"]) == {
        c["id"] for c in ee.load_cases()}
    assert 0 < rec["scores"]["recall"] < 1


# ---- code review 2026-12-04 ----

def test_hallucinated_quote_counts_as_wrong():
    s = ee.score([{"field": "ects", "value": "180", "quote": "nicht auf der Seite"},
                  {"field": "duration", "value": "36, 48", "quote": "36 oder 48"}], CASE,
                 text="Es sind 36 oder 48 Monate.")
    assert s["fp"] == 1 and s["recall"] == 0.5


def test_label_without_must_words_is_refused():
    import pytest
    with pytest.raises(ValueError):
        ee.score([], {"id": "x", "labels": [{"field": "ects", "must": []}]})


def test_config_cannot_drop_the_extractor_prompt_from_the_hash():
    cfg = {**ee.load_config(), "prompt_files": []}
    assert ee.prompt_hash(cfg) == ee.prompt_hash()


def test_field_hints_are_part_of_the_hash(monkeypatch):
    import pipeline.facts as facts
    before = ee.prompt_hash()
    orig = facts.load_fields
    monkeypatch.setattr(facts, "load_fields", lambda *a, **k: [
        {**f, "hint": "anders"} if f["key"] == "price" else f for f in orig()])
    assert ee.prompt_hash() != before

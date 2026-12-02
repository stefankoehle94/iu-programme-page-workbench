"""app.facts: load and edit facts with logged reasons (Handover §8)."""
import json

import pytest

from app.facts import load_facts, quote_in_source, update_fact


def fact(i="f1", **kw):
    base = {"id": i, "programme": "x", "model": "m", "field": "dauer", "value": "6 Semester",
            "quote": "Regelstudienzeit 6 Semester", "source_id": "src_a", "risk": "low",
            "status": "approved"}
    return {**base, **kw}


@pytest.fixture
def env(tmp_path):
    facts, src = tmp_path / "facts", tmp_path / "sources"
    facts.mkdir()
    (src / "src_a").mkdir(parents=True)
    (src / "src_a" / "text.txt").write_text("Die Regelstudienzeit\n 6   Semester gilt. Und 180 ECTS.\n",
                                           encoding="utf-8")
    (src / "src_b").mkdir()
    (src / "src_b" / "text.txt").write_text("Anderer Text mit 7 Semester.", encoding="utf-8")
    doc = {"programme": "x", "facts": [fact(), fact("f2", field="ects", value="180", quote="180 ECTS")],
           "gaps": []}
    (facts / "x.json").write_text(json.dumps(doc), encoding="utf-8")
    return facts, src, tmp_path / "log.jsonl"


def stored(facts, i="f1"):
    doc = json.loads((facts / "x.json").read_text(encoding="utf-8"))
    return next(f for f in doc["facts"] if f["id"] == i)


# ---------- load ----------

def test_load_facts_with_file(env):
    facts, _, _ = env
    rows = load_facts(facts)
    assert [r["id"] for r in rows] == ["f1", "f2"] and rows[0]["file"] == "x.json"


def test_load_facts_missing_dir(tmp_path):
    assert load_facts(tmp_path / "nope") == []


# ---------- quote ----------

def test_quote_found_whitespace_normalised(env):
    _, src, _ = env
    assert quote_in_source("Regelstudienzeit 6 Semester", "src_a", src)


def test_quote_not_found(env):
    _, src, _ = env
    assert not quote_in_source("Regelstudienzeit 8 Semester", "src_a", src)


def test_quote_unknown_source(env):
    _, src, _ = env
    assert not quote_in_source("Regelstudienzeit", "src_zzz", src)


# ---------- update ----------

def test_update_ok_logs(env):
    facts, src, log = env
    rec = update_fact(facts, src, "f1", {"status": "rejected"}, "Stefan checked", log)
    assert stored(facts)["status"] == "rejected" and isinstance(rec, dict)
    line = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert {"at", "who", "fact_id", "changes", "before", "reason"} <= set(line)
    assert line["fact_id"] == "f1" and line["before"]["status"] == "approved"


def test_update_valid_quote_keeps_status(env):
    facts, src, log = env
    update_fact(facts, src, "f1", {"quote": "Und 180 ECTS"}, "better quote", log)
    assert stored(facts)["quote"] == "Und 180 ECTS" and stored(facts)["status"] == "approved"


def test_plant_new_quote_not_in_source_forces_needs_source(env):
    """PLANT: edited quote that is not in the source."""
    facts, src, log = env
    update_fact(facts, src, "f1", {"quote": "Erfundenes Zitat"}, "typo?", log)
    assert stored(facts)["quote"] == "Erfundenes Zitat"
    assert stored(facts)["status"] == "needs_source"


def test_plant_new_source_without_quote_forces_needs_source(env):
    """PLANT: source changed to one that does not contain the existing quote."""
    facts, src, log = env
    update_fact(facts, src, "f1", {"source_id": "src_b"}, "moved", log)
    assert stored(facts)["status"] == "needs_source"


def test_plant_forced_status_beats_requested_status(env):
    """PLANT: asking for 'approved' together with an unfound quote."""
    facts, src, log = env
    update_fact(facts, src, "f1", {"quote": "Nope", "status": "approved"}, "r", log)
    assert stored(facts)["status"] == "needs_source"


@pytest.mark.parametrize("fid,changes,reason", [
    ("f1", {"status": "rejected"}, ""),         # PLANT: empty reason
    ("f1", {"status": "rejected"}, "  "),       # PLANT: blank reason
    ("nope", {"status": "rejected"}, "r"),      # PLANT: unknown fact id
    ("f1", {"id": "f9"}, "r"),                  # PLANT: unknown change key
    ("f1", {"status": "maybe"}, "r"),           # PLANT: bad status
])
def test_plant_rejected_nothing_written(env, fid, changes, reason):
    """PLANT: empty reason, unknown id, unknown key, bad status."""
    facts, src, log = env
    before = (facts / "x.json").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        update_fact(facts, src, fid, changes, reason, log)
    assert (facts / "x.json").read_text(encoding="utf-8") == before
    assert not log.exists()


def test_value_change_resets_to_needs_review(env):
    """An edited value is no longer what was approved: status goes to needs_review."""
    facts, src, log = env
    update_fact(facts, src, "f1", {"value": "7 Semester"}, "typo", log)
    assert stored(facts)["status"] == "needs_review"


def test_update_marks_fact_as_human_decided(env):
    """A workbench edit sets decided_by, so a rerun of `facts` keeps it."""
    facts, src, log = env
    update_fact(facts, src, "f1", {"status": "approved"}, "checked", log)
    assert stored(facts)["decided_by"] == "Stefan"

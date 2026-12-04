"""A brief fact (data/briefs/<slug>.yaml, stated by a role; the Workbench's missing-facts card
saves the user's answers this way) comes out of the facts step as auto_accepted, with the reason
"stated by <role> in the Workbench", and satisfies the facts gate for a top field (Control's
question, 2026-12-04). Fixtures only.
"""
import json
import shutil
from pathlib import Path

import yaml

from pipeline.brief_source import brief_raws, snapshot_brief
from pipeline.fact_decide import auto_decide
from pipeline.facts import build_fact_file, load_fields

ROOT = Path(__file__).resolve().parent.parent
ROLE = "IU Studiengangsleitung"
BRIEF = {"programme": "neu", "name": "Neu", "degree": "B.Sc.", "provided_by": ROLE,
         "provided_at": "2026-12-04",
         "fields": {"price": [{"model": "Fernstudium Vollzeit",
                               "text": "Im Fernstudium Vollzeit kostet das Studium 399 € im Monat."}]}}


def _decided(tmp_path, brief=BRIEF):
    b, s = tmp_path / "data" / "briefs", tmp_path / "data" / "sources"
    b.mkdir(parents=True)
    s.mkdir(parents=True)
    (b / "neu.yaml").write_text(yaml.safe_dump(brief, allow_unicode=True), encoding="utf-8")
    bid, problems = snapshot_brief("neu", b, s)
    assert bid and not problems
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    doc = build_fact_file("neu", brief_raws("neu", b, bid), load_fields(), s, cfg)
    return auto_decide(doc, load_fields(), s, "B.Sc.", [])


def test_brief_fact_is_auto_accepted_with_the_role(tmp_path):
    doc, decisions = _decided(tmp_path)
    price = next(f for f in doc["facts"] if f["field"] == "price")
    assert price["status"] == "auto_accepted"
    d = next(x for x in decisions if x["subject"] == price["id"])
    assert d["action"] == "accept" and f"stated by {ROLE} in the Workbench" in d["reason"]


def test_planted_brief_fact_with_a_number_not_in_its_text_is_rejected(tmp_path):
    """The brief path still runs the gates: a value the sentence doesn't state is never live."""
    from pipeline.brief_source import brief_raws as real
    doc, _ = _decided(tmp_path)
    raw = {**real("neu", tmp_path / "data" / "briefs", "src_brief-neu")[0], "value": "299 €"}
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    doc = build_fact_file("neu", [raw], load_fields(), tmp_path / "data" / "sources", cfg)
    assert doc["facts"] == []


def test_brief_fact_for_a_top_field_satisfies_the_facts_gate(tmp_path):
    from pipeline.step_gates import facts_gate
    doc, _ = _decided(tmp_path)
    (tmp_path / "config").mkdir()
    for name in ("settings.yaml", "build.yaml"):
        shutil.copy(ROOT / "config" / name, tmp_path / "config" / name)
    (tmp_path / "config" / "programmes.yaml").write_text(yaml.safe_dump(
        {"programmes": [{"slug": "neu", "name": "Neu", "degree": "B.Sc.", "hub_url": ""}]}),
        encoding="utf-8")
    facts = tmp_path / "data" / "facts"
    facts.mkdir(parents=True)
    (facts / "neu.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    res = facts_gate("neu", tmp_path)
    assert "price" not in (res.get("missing") or [])
    # switch-off proof: without the brief fact, price is a missing top fact
    (facts / "neu.json").write_text(json.dumps({**doc, "facts": []}), encoding="utf-8")
    assert "price" in (facts_gate("neu", tmp_path).get("missing") or [])

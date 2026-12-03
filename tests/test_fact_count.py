"""Phase B part 4 (docs/fact_model.md §4; target "Lower target to ~24-28", the user 2026-12-03).

A "fact" on the overview is one statement: one field with at least one live fact (a list field's
values form one statement, a model field one statement across its models). fact_count reports
statements, live values, possible slots (statements + gaps) and the target from
config/fact_fields.yaml rules.overview_budget; the fact report shows it. It never blocks a page:
it tells the user how far a programme is from the target. Fixtures only.
"""
from pathlib import Path

import yaml

from pipeline.facts import fact_count, render_report

ROOT = Path(__file__).resolve().parent.parent


def _doc(fields_live, values_per_field=1, gaps=(), dead=()):
    facts = [{"id": f"{k}-{i}", "field": k, "value": f"v{i}", "quote": "q q",
              "source_id": "s", "status": "auto_accepted"}
             for k in fields_live for i in range(values_per_field)]
    facts += [{"id": f"{k}-x", "field": k, "value": "x", "quote": "q", "source_id": "s",
               "status": "rejected"} for k in dead]
    return {"programme": "x", "facts": facts, "gaps": [{"field": g, "reason": "r"} for g in gaps]}


def test_budget_is_in_config():
    cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    assert cfg["rules"]["overview_budget"] == {"min": 24, "max": 28}


def test_one_statement_per_field_however_many_values():
    c = fact_count(_doc(["contents", "price"], values_per_field=3, gaps=["nc"]))
    assert c["statements"] == 2 and c["values"] == 6 and c["slots"] == 3
    assert c["status"] == "below" and (c["min"], c["max"]) == (24, 28)


def test_rejected_and_conflict_facts_do_not_count():
    doc = _doc(["price"], dead=["nc"])
    doc["facts"].append({"id": "c", "field": "duration", "value": "1", "status": "conflict"})
    assert fact_count(doc)["statements"] == 1


def test_in_range_and_above():
    assert fact_count(_doc([f"f{i}" for i in range(26)]))["status"] == "in range"
    assert fact_count(_doc([f"f{i}" for i in range(29)]))["status"] == "above"


def test_user_approved_fact_counts():
    doc = _doc(["price"])
    doc["facts"][0]["status"] = "approved"
    assert fact_count(doc)["statements"] == 1


def test_report_shows_the_count_and_the_statement():
    doc = _doc(["price"], gaps=["nc"])
    doc["facts"][0].update(statement="359 € im Monat",
                           source={"publisher": "IU Internationale Hochschule"})
    text = render_report(doc)
    assert "1 of 2 possible statements" in text and "target 24–28" in text
    assert "359 € im Monat" in text and "IU Internationale Hochschule" in text


def test_planted_count_switched_off_is_caught():
    """If the report stopped showing the count, this check fails (the line is the proof)."""
    text = render_report(_doc(["price"]))
    assert "Overview facts:" in text


def test_a_full_programme_can_reach_the_target():
    """Planted-error guard: if fields shrink below the target, a full programme could never
    be 'in range' (the reason the target was lowered on 2026-12-03)."""
    from pipeline.facts import fields_for_degree, load_fields
    cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    lo = cfg["rules"]["overview_budget"]["min"]
    for degree in ("B.A.", "M.A."):
        assert len(fields_for_degree(load_fields(), degree)) >= lo, degree

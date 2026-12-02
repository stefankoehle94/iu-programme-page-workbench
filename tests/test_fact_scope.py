"""Facts carry layer + scope (Fact checking, 2026-12-02). Wherever a value is listed, the user
sees which study model or variant it belongs to (text only)."""
import pytest

from app.review import review_queue, scope_label, value_with_scope

SEG = {"fernstudium": "Fernstudium", "duales-studium": "Duales Studium"}


@pytest.mark.parametrize("fact,shown", [
    ({"layer": "programme", "scope": ""}, ""),
    ({"layer": "study_model", "scope": "duales-studium"}, "Duales Studium"),
    ({"layer": "variant", "scope": "duales-studium/dms"}, "Duales Studium / dms"),
    ({"layer": "variant", "scope": "fernstudium/180-ects"}, "Fernstudium / 180 ECTS"),
    ({"layer": "study_model", "scope": "neues-modell"}, "neues-modell"),   # unknown: as is
    ({}, ""), ({"scope": None}, "")])
def test_scope_label(fact, shown):
    assert scope_label(fact, SEG) == shown


def test_plant_two_values_of_one_field_show_their_variant():
    """PLANT: 7 vs 6 Semester looked like a conflict; they belong to different variants."""
    a = {"value": "7 Semester", "layer": "study_model", "scope": "duales-studium"}
    b = {"value": "6 Semester", "layer": "study_model", "scope": "fernstudium"}
    assert value_with_scope(a, SEG) == "7 Semester (Duales Studium)"
    assert value_with_scope(b, SEG) == "6 Semester (Fernstudium)"


def test_programme_wide_value_has_no_suffix():
    assert value_with_scope({"value": "kein NC", "scope": ""}, SEG) == "kein NC"


def test_review_cards_carry_the_scope_label():
    doc = {"facts": [{"id": "f1", "field": "duration", "value": "7 Semester",
                      "status": "needs_review", "layer": "study_model",
                      "scope": "duales-studium"}]}
    items = review_queue(doc, SEG)
    assert items[0]["facts"][0]["scope_label"] == "Duales Studium"


def test_main_lists_values_with_scope():
    """Conflict card and rejected list show 'value (scope)'; the decision table and its overrule
    picker show the scope once, in the fact column."""
    from pathlib import Path
    src = (Path(__file__).parent.parent / "app" / "main.py").read_text(encoding="utf-8")
    assert src.count("value_with_scope(") >= 2
    assert "review.scope_label(f, _segments())" in src

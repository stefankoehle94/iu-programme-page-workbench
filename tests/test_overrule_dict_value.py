"""The facts overrule form with a structured (dict) value: it crashed the page workspace with
KeyError slice(None, 60, None) (the user, 2026-12-06). The value shows as plain text, cut."""
import json

from app.review import value_with_scope
from pipeline.decisions import append_decision
from tests.test_sixth_programme import SLUG, _run, root  # noqa: F401

DICT = {"role": "Jugendamt", "description": "Beratung von Familien " * 6}


def test_a_dict_value_reads_as_plain_text():
    assert value_with_scope({"value": {"role": "Jugendamt", "description": "Beratung"}}) \
        == "Jugendamt: Beratung"
    assert value_with_scope({"value": "7 Semester"}) == "7 Semester"


def test_plant_a_dict_value_renders_in_the_overrule_form(root):  # noqa: F811
    (root / "data/facts" / f"{SLUG}.json").write_text(json.dumps(
        {"facts": [{"id": "f1", "field": "career_fields", "value": DICT, "scope": "",
                    "status": "auto_accepted", "quote": "x", "source_id": "s"}],
         "gaps": [], "rejected": []}), encoding="utf-8")
    append_decision(root / "data/decisions", SLUG, step="facts", subject="f1", action="accept",
                    reason="r", evidence={}, who="pipeline")
    at = _run(screen="workspace", page=SLUG)
    box = next(s for s in at.selectbox if s.label == "Fact")
    shown = box.options[0]
    assert "Jugendamt: Beratung von Familien" in shown and "{" not in shown
    assert len(shown.split(": ", 1)[1]) <= 60 + len(" (accept)")


def test_plant_a_malformed_structured_value_never_crashes():
    """Rejected facts keep the raw proposed value, often rejected for its shape (review)."""
    for broken in ({"role": "x"}, {"kind": "x"}, {"score": 4}, [{"role": "x"}], {}):
        assert value_with_scope({"value": broken}) == str(broken[0] if isinstance(broken, list) else broken)

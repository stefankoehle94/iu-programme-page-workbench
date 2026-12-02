"""Shared top-fact list (config/settings.yaml: top_facts). Read by the exception inbox and the
page builder. Every entry must be a real field key."""
from pathlib import Path

import pytest
import yaml

from pipeline.facts import load_fields

ROOT = Path(__file__).parent.parent


def check_top_facts(top: list, field_keys: set) -> list[str]:
    """Problems with a top_facts list; empty = ok."""
    if not isinstance(top, list) or not top:
        return ["top_facts must be a non-empty list of field keys"]
    return [f"unknown field key in top_facts: {k!r}" for k in top if k not in field_keys]


def test_settings_top_facts_are_real_fields():
    top = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))["top_facts"]
    assert check_top_facts(top, {f["key"] for f in load_fields()}) == []
    assert top == ["admission_abitur", "price", "duration", "state_recognition", "degree"]


@pytest.mark.parametrize("bad", [["price", "preis"], [], "price"])
def test_planted_bad_top_facts_fail(bad):
    """PLANT: an unknown key, an empty list, a string instead of a list."""
    assert check_top_facts(bad, {f["key"] for f in load_fields()})

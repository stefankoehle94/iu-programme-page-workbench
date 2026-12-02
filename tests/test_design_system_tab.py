"""The design system note is a rule file: listed as editable and shown in Rules & knowledge."""
from pathlib import Path

from app.rules import EDITABLE

REPO = Path(__file__).resolve().parents[1]


def test_design_system_is_editable():
    assert EDITABLE["design_system"] == "docs/design_system.md"
    assert (REPO / EDITABLE["design_system"]).is_file()


def test_design_system_tab_in_rules_screen():
    src = (REPO / "app" / "main.py").read_text(encoding="utf-8")
    assert '"Design system"' in src
    assert 'text_editor("design_system", markdown=True)' in src

"""Smoke test: every Streamlit workbench screen renders without raising."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

MAIN = str(Path(__file__).resolve().parents[1] / "app" / "main.py")
SCREENS = ["Overview", "Sources & preview", "Checks", "Review decisions", "Gaps", "Docs"]


@pytest.mark.parametrize("screen", SCREENS)
def test_screen_runs_without_exception(screen):
    """Known-good: each screen renders with no exception."""
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value(screen).run()
    assert not at.exception, at.exception

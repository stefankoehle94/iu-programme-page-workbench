"""Smoke test: every Streamlit workbench screen renders without raising."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tests.test_sixth_programme import root  # noqa: F401

MAIN = str(Path(__file__).resolve().parents[1] / "app" / "main.py")
# screen keys of the sidebar links (?screen=…), Workbench v3: links, not a radio
SCREENS = ["pages", "workspace", "how", "rules", "system"]


@pytest.mark.parametrize("screen", SCREENS)
def test_screen_runs_without_exception(screen, root):  # noqa: F811 - a tmp root, never live data
    """Known-good: each screen renders with no exception, opened the way its link opens it."""
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = screen
    at.run()
    assert not at.exception, at.exception
    assert not at.sidebar.radio                   # navigation is links, never radios

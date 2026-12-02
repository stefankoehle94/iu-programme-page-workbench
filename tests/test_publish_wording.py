"""Publish is local only (the user, 2026-12-02: "we are not connected to a CMS so we actually
cannot publish, we can leave the button in there but be clear that this is not actually
publishing anything anywhere"). A/B winners: auto-promote is decided, not built yet."""
from pathlib import Path

import yaml

from app.refresh_view import LOCAL_PUBLISH
from app.workflow import how_it_works_html

ROOT = Path(__file__).parent.parent


def test_local_publish_note_says_what_happens_and_what_does_not():
    assert "live" in LOCAL_PUBLISH and "Workbench" in LOCAL_PUBLISH
    assert "archived" in LOCAL_PUBLISH and "logged" in LOCAL_PUBLISH
    assert "iu.de" in LOCAL_PUBLISH and "CMS" in LOCAL_PUBLISH and "Nothing" in LOCAL_PUBLISH


def test_how_it_works_publish_box_says_local_only():
    box = how_it_works_html({}).split("wb-box")[-1]
    assert "Publish" in box and "iu.de" in box and "CMS" in box


def test_plant_no_screen_text_promises_real_publishing():
    """PLANT: 'publishes it' / 'The user publishes.' read as going live on iu.de."""
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    flow = (ROOT / "config" / "workflow.yaml").read_text(encoding="utf-8")
    for bad in ("and publishes it.", "waits for you to publish", "until you publish."):
        assert bad not in main, bad
    assert "The user publishes." not in flow


def test_main_shows_the_local_note_next_to_the_button():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    after = main.split('"Publish this version"', 1)[1][:600]
    assert "LOCAL_PUBLISH" in after


def test_ready_status_label_says_local():
    from app.pages_index import STATUS          # the status words the overview shows now
    assert "local" in STATUS["published"]


def test_the_learning_loop_is_not_claimed_as_built():
    """Variants, personalisation and tracking (incl. A/B promotion) were removed 2026-12-02."""
    lane = how_it_works_html({}).split("wb-loop")[1]
    assert "8 Track (not built yet)" in lane
    assert "promote" not in lane or "not built yet" in lane.split("promote", 1)[1][:80]


def test_write_step_hint_mentions_local_publish():
    steps = yaml.safe_load((ROOT / "config" / "workflow.yaml").read_text(encoding="utf-8"))
    write = next(s for s in steps["steps"] if s["key"] == "write")
    assert "local" in write["hint"].lower()

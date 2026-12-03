"""Phase B part 1 (docs/workbench_design_system.md R5, R7; the user's decisions 4 and 6):
status as a word tag in 4 kinds, never an icon alone; IU-style 30 px uppercase title."""
import re

import pytest

from app import page_checks, ui
from app.theme import RULES, FALLBACK, workbench_css


@pytest.mark.parametrize("status,kind,word", [
    ("fail", "needs", "Failed"), ("not_run", "neutral", "Not run"),
    ("pass", "done", "Passed"), ("note", "neutral", "Score note")])
def test_check_status_maps_to_one_of_four_tags(status, kind, word):
    assert ui.check_tag(status) == (kind, word)


def test_tag_html_is_a_word_with_its_kind_class():
    h = ui.tag_html("needs", "Needs you")
    assert "wb-tag wb-tag-needs" in h and ">Needs you<" in h


def test_plant_not_run_is_never_green():
    """PLANT: a missing input is never a pass (R5)."""
    assert ui.check_tag("not_run")[0] != "done"


def test_plant_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        ui.tag_html("warning", "Careful")          # no fifth colour (R5)


def test_tag_text_is_escaped():
    assert "<script>" not in ui.tag_html("neutral", "<script>")


def test_only_four_tag_kinds_with_css_on_iu_tokens():
    assert set(ui.KINDS) == {"needs", "done", "progress", "neutral"}
    for k in ui.KINDS:
        rule = re.search(rf"\.wb-tag-{k}\{{([^}}]*)\}}", RULES)
        assert rule, k
        assert "#" not in rule.group(1)           # colours only via tokens


def test_check_views_use_words_not_icons():
    rows = [{"name": "a", "label": "A", "status": "fail", "why": "x", "checked": "", "history": []},
            {"name": "b", "label": "B", "status": "pass", "why": "y", "checked": "", "history": []},
            {"name": "c", "label": "C", "status": "not_run", "why": "z", "checked": "", "history": []}]
    html = page_checks.summary_html(rows) + page_checks.rows_html(rows)
    for icon in ("✕", "○", "✓"):
        assert icon not in html
    assert "Failed" in html and "Passed" in html and "Not run" in html


def test_title_is_iu_style_30px_uppercase():
    css = workbench_css(FALLBACK)
    h1 = " ".join(re.findall(r"\.stApp h1\{([^}]*)\}", css))
    last_size = re.findall(r"font-size:(\d+)px", h1)[-1]
    assert last_size == "30" and "uppercase" in h1 and "-0.6px" in h1


@pytest.mark.parametrize("status,open_items,kind,word", [
    ("no page yet", 0, "neutral", "No page yet"), ("released", 0, "done", "Released"),
    ("published (local)", 0, "done", "Published (local)"), ("held back", 0, "needs", "Held back"),
    ("released", 2, "needs", "Needs you"), ("status unknown", 0, "needs", "Status unknown")])
def test_page_status_tag(status, open_items, kind, word):
    assert ui.page_tag(status, open_items) == (kind, word)


def test_plant_open_items_beat_released():
    """PLANT: a released page with open items still needs the user (never shown green)."""
    assert ui.page_tag("released", 1)[0] == "needs"


def test_programme_table_shows_word_tags():
    from app.overview import programme_table_html
    rows = [{"programme": "p1", "name": "Musterfach", "status": "released", "score": 82.0,
             "open_items": [], "log_broken": False, "built_at": None},
            {"programme": "p2", "name": "Testfach", "status": "no page yet",
             "open_items": [], "log_broken": False, "built_at": None}]
    h = programme_table_html(rows)
    assert "wb-tag-done'>Released<" in h and "wb-tag-neutral'>No page yet<" in h
    assert "Create page" in h


def test_plant_released_with_open_items_is_not_green_in_the_table():
    """PLANT (review): the table must pass the open-item count, like the nav does."""
    from app.overview import programme_table_html
    h = programme_table_html([{"programme": "p", "name": "X", "status": "released", "score": 82.0,
                               "open_items": [{"reason": "r"}], "log_broken": False, "built_at": None}], target=80)
    assert "wb-tag-done" not in h and "Needs you<" in h


def test_plant_broken_log_is_never_released():
    """PLANT (review): a log we can't read is a missing input, never a pass."""
    assert ui.page_tag("released", 0, log_broken=True) == ("needs", "Log can't be read")


def test_held_back_keeps_its_word_with_open_items():
    assert ui.page_tag("held back", 2) == ("needs", "Held back")


def test_score_without_target_says_so_and_is_not_rounded_up():
    from app.overview import programme_table_html, score_text
    assert score_text(79.6, 80) == "score 79.6 (target 80)"
    assert score_text(72.0, None) == "score 72 (target unknown)"
    h = programme_table_html([{"programme": "p", "name": "X", "status": "held back", "score": 72.0,
                               "open_items": [], "log_broken": False, "built_at": None}])
    assert "target unknown" in h


def test_score_note_is_neutral_with_its_own_word():
    assert ui.check_tag("note") == ("neutral", "Score note")

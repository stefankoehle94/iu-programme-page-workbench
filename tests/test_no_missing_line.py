"""The user 2026-12-04 ("Yes, add both"): a card never says "What's missing: not recorded".
When nothing is missing the line is left out, on every card."""
from app import advice, exception_view

NOTHING = {"name": "readability", "status": "fail", "issues": [],
           "open": {"user_action": {"button": "rebuild"}}}
SOMETHING = {"name": "top_facts", "status": "fail", "issues": ["top fact is a gap: price"],
             "open": {"user_action": {"button": "upload_source"}}}


def test_plant_no_missing_item_gives_no_missing_text():
    assert advice.for_check(NOTHING, [], {}, None)["missing"] == ""
    assert advice.for_check(SOMETHING, [{"key": "price", "label": "Price"}], {}, None)["missing"]


def test_plant_stop_card_without_missing_has_no_line():
    out = exception_view.card_html({"recommendation": "Rebuild.", "missing": "", "about": "x"})
    assert "What's missing" not in out and "not recorded</dd>" not in out.split("<dt>About")[0]
    out = exception_view.card_html({"recommendation": "Rebuild.", "missing": "Price has no source."})
    assert "<dt>What's missing</dt><dd>Price has no source.</dd>" in out


def test_plant_needs_you_card_without_missing_has_no_line():
    out = advice.lines_html({"recommendation": "Rebuild.", "missing": ""})
    assert "What's missing" not in out and "Rebuild." in out
    out = advice.lines_html({"recommendation": "Rebuild.", "missing": "Price has no source."})
    assert "<b>What's missing:</b> Price has no source." in out


def test_plant_exception_cards_without_a_reason_have_no_missing():
    adv = exception_view._advice
    assert adv({"exception_kind": "x", "evidence": {}}, [], {}, {})["missing"] == ""
    assert adv({"exception_kind": "spend_approval", "evidence": {}}, [], {}, {})["missing"] == ""
    assert adv({"exception_kind": "x", "reason": "No sources", "evidence": {}}, [], {}, {})["missing"]

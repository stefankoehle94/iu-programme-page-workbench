"""Phase B part 3 (docs/workbench_design_system.md R2, R3; the user's decisions 2 and 3): the
overview has ONE header sentence instead of KPI tiles; patterns (with their proof), budget and
activity are collapsed to one line each under the table; at most 3 action cards are visible."""
from app import overview


def test_header_sentence_counts_programmes_pages_and_waits():
    t = {"programmes": 5, "built": 2}
    assert overview.header_sentence(t, 1) == "5 programmes · 2 pages built · 1 waits for you"
    assert overview.header_sentence(t, 3).endswith("3 wait for you")
    assert overview.header_sentence({"programmes": 1, "built": 0}, 0) == \
        "1 programme · 0 pages built · nothing waits for you"


def test_extras_lines_are_one_line_each():
    assert overview.patterns_line([]) == "Patterns across pages · none yet"
    assert overview.patterns_line([{"pages": 2}, {"pages": 1}]) == "Patterns across pages · 2 found"
    assert overview.budget_line({"spent_usd": 0.01, "cap_usd": 0.5}) == \
        "Budget · keyword volumes $0.0100 of $0.50"
    assert overview.activity_line(None) == "Agent activity · none yet"


def test_plant_missing_budget_ledger_is_unknown_never_zero():
    """PLANT: a missing ledger is 'unknown', never $0."""
    assert overview.budget_line({"spent_usd": None}) == "Budget · keyword volumes unknown"


from tests.test_sixth_programme import _run, _text, root  # noqa: E402,F401  (AppTest fixture)


def test_overview_screen_has_header_sentence_no_tiles_and_collapsed_extras(root):  # noqa: F811
    at = _run(screen="pages")
    t = _text(at)
    assert "wb-kpis" not in t                                           # decision 3
    assert any(c.proto.body.startswith("1 programme · 1 page built · ") for c in at.caption)
    labels = {e.proto.label.split(" · ")[0]: e for e in at.expander}
    for name in ("Patterns across pages", "Budget", "Agent activity"):   # decision 2
        assert name in labels and not labels[name].proto.expanded, name
    subs = [h.proto.body for h in at.subheader]
    assert "Budget" not in subs and "Recent agent activity" not in subs


def test_at_most_three_action_cards_visible():
    assert overview.CARDS_SHOWN == 3


def test_plant_unreadable_programmes_are_said_and_never_nothing_waits():
    """PLANT (review): a programme we can't read must not vanish into 'nothing waits'."""
    s = overview.header_sentence({"programmes": 0, "built": 0}, 0, unreadable=2)
    assert "2 can't be read" in s and "nothing waits" not in s


def test_plant_broken_log_is_not_none_yet():
    assert overview.activity_line(None, broken=True) == "Agent activity · unknown (a log can't be read)"


def test_five_waits_show_three_cards_and_show_more(root):  # noqa: F811
    from pipeline.decisions import append_decision
    from tests.test_sixth_programme import SLUG
    for i in range(4):
        append_decision(root / "data/decisions", SLUG, step="write", subject=f"page:{SLUG}__overview",
                        action="exception", exception_kind="step_failed", reason=f"Open item {i}",
                        evidence={"request_id": f"{SLUG}__overview"})
    at = _run(screen="pages")
    t = _text(at)
    sentence = next(c.proto.body for c in at.caption if c.proto.body.startswith("1 programme"))
    assert "5 wait for you" in sentence
    more = [e for e in at.expander if e.proto.label.startswith("Show ")]
    assert more and more[0].proto.label == "Show 2 more"
    visible = sum(f"Open item {i}" in t for i in range(4)) + ("Keyword minimum still failing" in t)
    assert visible == 5                       # all reachable: 3 cards + 2 under "Show 2 more"

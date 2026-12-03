"""The user on the Soziale Arbeit page view (2026-12-03, via Control):
1. "i dont see an overview of checks ran on the page and their state": every check that ran,
   grouped, with its state, failed first, visible below the stop card (not under Read more).
2. A create run that stopped before Write: "This page is from <time>. The last rebuild stopped
   at <step>", never the old stop card shown as current.
3. "find it out online the agent should be able to find anything around it": no "accept as
   gap" recommendation for a fact research hasn't tried yet."""
import json

from app import advice, loop_view, page_checks
from tests.test_one_card_per_gap import PID, _gap_and_stop
from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: F401

FIELDS = [{"key": "state_recognition", "label": "Staatliche Anerkennung", "authority": "external"}]
HOSTS = {"state_recognition": ["www.hochschulkompass.de"]}


def _gap_row():
    return {"name": "top_facts", "status": "fail", "issues": ["top fact is a gap: state_recognition"],
            "open": {"user_action": {"button": "upload_source"}}}


# 1 ----------------------------------------------------------------------------------------
def test_overview_lists_every_check_grouped_failed_first():
    groups = [{"group": "Facts & trust", "rows": [
        {"name": "a", "label": "Top facts on the page", "status": "fail"},
        {"name": "b", "label": "Claims cited", "status": "pass"}]},
        {"group": "Performance", "rows": [{"name": "c", "label": "Lighthouse", "status": "not_run"}]}]
    h = page_checks.overview_html(groups)
    for word in ("Facts &amp; trust", "Performance", "Top facts on the page", "Claims cited",
                 "Lighthouse", "Failed", "Passed", "Not run"):
        assert word in h, word
    assert h.index("Top facts on the page") < h.index("Claims cited")


def test_plant_overview_visible_with_a_stop_card(root):  # noqa: F811
    _gap_and_stop(root)
    at = _run(screen="workspace", page=SLUG, pid=PID)
    box = [h.proto.body for h in at.html if "wb-checks-all" in h.proto.body]
    assert box, "no check overview on the page view"
    hidden = [h.proto.body for ex in at.expander for h in ex.get("html") if "wb-checks-all" in h.proto.body]
    assert not hidden, "the overview sits inside an expander"
    assert "Top facts on the page" in box[0] and "Keyword" in box[0]


# 2 ----------------------------------------------------------------------------------------
REP = {"built_at": "2026-12-03T10:00:00+00:00", "stop_card": {"action": {"button": "rebuild"}}}


def test_stale_line_when_the_last_run_stopped_before_write():
    p = {"done": True, "status": "exception", "stopped_at": "facts", "at": "2026-12-03T12:00:00+00:00"}
    assert loop_view.stale_run(REP, p) == "facts"
    assert loop_view.stale_line(REP, p, lambda t: "3 Dec, 11:00") == \
        "This page is from 3 Dec, 11:00. The last rebuild stopped at Facts."


def test_plant_no_stale_line_for_write_an_older_run_or_a_live_run():
    assert loop_view.stale_run(REP, {"done": True, "stopped_at": "write", "at": "2026-12-03T12:00:00+00:00"}) is None
    assert loop_view.stale_run(REP, {"done": True, "stopped_at": "facts", "at": "2026-12-03T09:00:00+00:00"}) is None
    assert loop_view.stale_run(REP, {"round": 1, "stopped_at": "facts", "at": "2026-12-03T12:00:00+00:00"}) is None
    assert loop_view.stale_run(REP, None) is None


def test_plant_page_view_says_stale_instead_of_the_old_stop_card(root):  # noqa: F811
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep.update(stopped="rounds ran out (6)",
               stop_card={"title": "Not released", "action": {"label": "Rebuild the page", "button": "rebuild"}})
    (page / "report.json").write_text(json.dumps(rep))
    (page / "progress.json").write_text(json.dumps(
        {"done": True, "status": "exception", "stopped_at": "seo", "at": "2099-01-01T00:00:00+00:00"}))
    at = _run(screen="workspace", page=SLUG, pid=PID)
    t = _text(at)
    assert "The last rebuild stopped at Keywords." in t and "This page is from" in t
    assert not [h for h in at.html if "Not released<" in h.proto.body]


# 3 ----------------------------------------------------------------------------------------
def test_plant_untried_research_never_recommends_a_gap():
    for research in (None, {"results": {}}, {"results": {"price": {"status": "found"}}}):
        a = advice.for_check(_gap_row(), FIELDS, HOSTS, research)
        assert "gap" not in a["recommendation"].lower() and a["button"] == "rebuild", research
        assert "research" in a["recommendation"].lower() and "Staatliche Anerkennung" in a["recommendation"]


def test_research_tried_and_not_found_offers_upload_or_gap():
    a = advice.for_check(_gap_row(), FIELDS, HOSTS, {"results": {"state_recognition": {"status": "not_found"}}})
    assert a["button"] == "upload_source" and "known gap" in a["recommendation"]


def test_plant_gap_card_leads_with_research_when_untried(root):  # noqa: F811
    _gap_and_stop(root, tried=False)
    at = _run(screen="workspace", page=SLUG, pid=PID)
    prim = [b.proto.label for b in at.button if b.proto.type == "primary"]
    assert prim == ["Let the agents research it"], prim
    card = next(h.proto.body for h in at.html if "wb-card-ctx" in h.proto.body)
    rec = card.split("Recommendation")[1][:300]
    assert "gap" not in rec.lower()


def test_stale_line_uses_build_pages_page_from():
    """Build pages' shape (2026-12-03): page_from = when the page on screen was made."""
    p = {"done": True, "status": "exception", "stopped_at": "images", "at": "2026-12-03T12:00:00+00:00",
         "page_from": "2026-12-03T09:30:00+00:00",
         "message": "Stopped at Images; the page shown is from 2026-12-03T09:30:00+00:00."}
    assert loop_view.stale_line(REP, p, lambda t: t) == \
        "This page is from 2026-12-03T09:30:00+00:00. The last rebuild stopped at Images."


def test_plant_mixed_timezones_never_crash():
    """Review: 'Z' vs a naive time must compare, not raise."""
    rep = {"built_at": "2026-12-03T14:00:00"}
    assert loop_view.stale_run(rep, {"done": True, "stopped_at": "facts", "at": "2026-12-03T15:00:00Z"}) == "facts"


def test_plant_failed_check_button_matches_the_research_recommendation(root):  # noqa: F811
    """Review: an untried gap's check row says research, so its button researches (no accept)."""
    _gap_and_stop(root, tried=False)
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["open_checks"] = [{"name": "top_facts", "status": "fail", "owner": "facts",
                           "user_action": {"label": "Upload the IU page that shows the state_recognition",
                                           "button": "upload_source"},
                           "also": [{"label": "Accept as gap", "button": "accept_gap"}]}]
    (page / "report.json").write_text(json.dumps(rep))
    at = _run(screen="workspace", page=SLUG, pid=PID)
    row = [b for b in at.button if b.key and b.key.startswith("fc-top_facts")]
    assert row and row[0].proto.label == "Let the agents research it", [b.proto.label for b in row]
    assert not [b for b in row if "gap" in b.proto.label.lower()]


def test_plant_overview_gap_card_leads_with_research(root):  # noqa: F811
    _gap_and_stop(root, tried=False)
    at = _run(screen="pages")
    prim = [b.proto.label for b in at.button if b.key and b.key.startswith("ov-") and b.proto.type == "primary"]
    assert "Close as known gap" not in prim
    assert any(b.proto.label == "Let the agents research it" for b in at.button if b.key and b.key.startswith("ov-"))


def test_plant_create_exit_1_is_a_stop_not_a_failure():
    """Build pages 81909cd: create exits 1 when the page isn't released or stopped before Write;
    that is a stop with reasons on the page, not a crash."""
    from app.run_text import run_line
    assert run_line("rebuild-x__overview", False, 1) == "Stopped: Rebuild this page (not released; the page view says why)"
    assert run_line("create-x", False, 1) == "Stopped: Create page (not released; the page view says why)"
    assert run_line("recheck-x__overview", False, 1) == "Failed: Re-run checks on this page (exit 1)"
    assert run_line("rebuild-x__overview", False, 2) == "Failed: Rebuild this page (exit 2)"

"""Stop card after term research (Control 2026-12-04, the user: "Yes"): hosts only the user can
approve are listed (no button until the user says which flow), and terms no approved host
defines are listed plainly; the reviser used a plainer word meanwhile."""
from app import exception_view, loop_view

CFG = {"checks": {}}


def _rep(**card):
    return {"status": "exception", "stop_card": {"title": "Not released", "action": {}, **card}}


def test_new_sources_are_listed_without_asking_the_user():
    ctx = loop_view.stop_card_context(_rep(approvals=[
        {"host": "example.org", "term": "Median", "question": "Approve example.org as a source?"}]),
        "Fach X", CFG)
    h = exception_view.card_html(ctx)
    assert "example.org: not used yet, waiting for the source checks" in h and "Median" in h
    assert "<button" not in h and "Approve" not in h        # the user doesn't approve hosts


def test_plant_an_approval_without_a_host_is_skipped():
    ctx = loop_view.stop_card_context(_rep(approvals=[{"term": "Median"}]), "Fach X", CFG)
    assert "None" not in exception_view.card_html(ctx)


def test_term_gaps_are_one_plain_line():
    ctx = loop_view.stop_card_context(_rep(term_gaps=[
        {"term": "ECTS", "why": "no approved host defines it"}, {"term": "Median", "why": None}]),
        "Fach X", CFG)
    h = exception_view.card_html(ctx)
    assert "No definition found for: ECTS, Median" in h
    assert "plainer word" in h


def test_plant_no_term_research_no_extra_lines():
    h = exception_view.card_html(loop_view.stop_card_context(_rep(), "Fach X", CFG))
    assert "No definition found" not in h and "New sources" not in h


def test_plant_markup_in_a_host_or_term_is_escaped():
    ctx = loop_view.stop_card_context(_rep(
        approvals=[{"host": "<b>x</b>", "term": "<i>t</i>", "question": "Approve <b>x</b> as a source?"}],
        term_gaps=[{"term": "<script>", "why": None}]), "Fach X", CFG)
    h = exception_view.card_html(ctx)
    assert "<b>x</b>" not in h and "<script>" not in h

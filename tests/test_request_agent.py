"""Request chat (Part 1 step 6, approved by the user via Control 2026-12-02; Sonnet): asks new or
improve, finds the page by URL or search (no pre-listed pages), page type, parent or new
programme, goal, audience, market and the other request inputs; infers what it can, proposes
defaults, and confirms a summary before anything is saved. Planted errors first."""
import pytest

from app.request_agent import (Chat, missing, apply_updates, summary, search_pages,
                               ready_to_save)

PT = {"inputs": {"page_type": ["overview", "study_model", "variant"],
                 "goal": ["help_decide", "start_application"], "market": ["DE", "AT"],
                 "language": ["de", "en"], "audience_intent": ["default", "no_abitur"]},
      "request_defaults": {"market": "DE", "language": "de", "audience_intent": "default"}}
ROWS = [{"page_id": "p__overview", "programme": "p", "programme_name": "Psych", "label": "Overview",
         "page_type": "overview", "scope": "", "url": "https://www.iu.de/bachelor/p/"},
        {"page_id": "p__sm__fs", "programme": "p", "programme_name": "Psych", "label": "Fernstudium",
         "page_type": "study_model", "scope": "fs", "url": "https://www.iu.de/bachelor/p/fernstudium/"}]


def test_new_page_needs_type_parent_goal_audience_market():
    assert missing({"mode": "new"}, PT) == ["page_type", "label", "parent", "goal", "audience_intent", "market"]


def test_improve_needs_the_page_and_the_goal_only():
    assert missing({"mode": "improve"}, PT) == ["page", "goal"]
    assert missing({"mode": "improve", "page": "p__sm__fs", "goal": "more on berufsbegleitend"}, PT) == []


def test_first_question_is_new_or_improve():
    assert missing({}, PT) == ["mode"]


def test_plant_unknown_field_from_the_model_is_dropped():
    """PLANT: the model returned a 'facts' field; facts never come from the chat."""
    st, notes = apply_updates({"mode": "new"}, {"facts": {"price": "199"}, "market": "DE"}, PT, ROWS)
    assert "facts" not in st and st["market"] == "DE"


def test_plant_value_outside_the_allowed_list_is_refused_with_a_question():
    st, notes = apply_updates({"mode": "new"}, {"page_type": "landing_xyz"}, PT, ROWS)
    assert "page_type" not in st and "landing_xyz" in notes[0] and "overview" in notes[0]


def test_plant_unknown_parent_is_refused():
    st, notes = apply_updates({"mode": "new"}, {"parent": "nope"}, PT, ROWS)
    assert "parent" not in st and notes


def test_parent_can_be_a_new_programme_with_name_and_degree():
    st, _ = apply_updates({"mode": "new"}, {"new_programme": {"name": "Pflege", "degree": "B.Sc."}}, PT, ROWS)
    assert st["parent"] == {"new_programme": {"name": "Pflege", "degree": "B.Sc."}}
    st, notes = apply_updates({"mode": "new"}, {"new_programme": {"name": "Pflege"}}, PT, ROWS)
    assert "parent" not in st and "degree" in notes[0]


def test_improve_finds_the_page_by_url_or_search_never_a_list():
    assert [r["page_id"] for r in search_pages(ROWS, "https://www.iu.de/bachelor/p/fernstudium/")] == ["p__sm__fs"]
    assert [r["page_id"] for r in search_pages(ROWS, "fernstud")] == ["p__sm__fs"]
    assert search_pages(ROWS, "") == []                     # no pre-listed pages


def test_defaults_are_proposed_and_marked_in_the_summary():
    st = {"mode": "new", "page_type": "study_model", "label": "Teilzeit", "parent": "p__overview",
          "goal": "start_application", "audience_intent": "no_abitur"}
    text = summary(st, PT, ROWS)
    assert "Market: DE (proposed default)" in text and "Audience: no_abitur" in text
    assert "under Psych · Overview" in text


def test_plant_save_needs_everything_and_an_explicit_yes():
    """PLANT: the chat saved a request before the user confirmed the summary."""
    st = {"mode": "improve", "page": "p__sm__fs", "goal": "x"}
    assert not ready_to_save(st, PT, confirmed=False)
    assert ready_to_save(st, PT, confirmed=True)
    assert not ready_to_save({"mode": "improve", "page": "p__sm__fs"}, PT, confirmed=True)


def test_chat_turn_uses_the_model_and_asks_what_is_missing():
    calls = []

    def runner(*, system, user, schema, model):
        calls.append((model, user))
        return {"updates": {"mode": "improve", "page_query": "fernstud"}, "question": "What should change?"}

    chat = Chat(PT, ROWS, runner=runner, model="claude-sonnet-5-5")
    reply = chat.say("Die Fernstudium-Seite soll mehr auf berufsbegleitend eingehen")
    assert chat.state["page"] == "p__sm__fs" and calls[0][0] == "claude-sonnet-5-5"
    assert "goal" in missing(chat.state, PT) and reply == "What should change?"


def test_plant_ambiguous_search_asks_back_instead_of_guessing():
    rows = ROWS + [{**ROWS[1], "page_id": "q__sm__fs", "programme_name": "Other"}]

    def runner(**kw):
        return {"updates": {"mode": "improve", "page_query": "fernstudium"}, "question": ""}

    chat = Chat(PT, rows, runner=runner, model="m")
    reply = chat.say("Fernstudium verbessern")
    assert "page" not in chat.state and "Psych" in reply and "Other" in reply


def test_plant_model_failure_never_saves_and_says_so():
    def runner(**kw):
        raise RuntimeError("down")

    chat = Chat(PT, ROWS, runner=runner, model="m")
    reply = chat.say("neue Seite")
    assert chat.state == {} and "couldn't" in reply


def test_preset_from_the_tree_and_the_page_button():
    from app.request_agent import preset
    assert preset("improve", pid="p__sm__fs", programme=None, parent=None, rows=ROWS) == \
        {"mode": "improve", "page": "p__sm__fs"}
    assert preset("new", pid=None, programme="p", parent="p__sm__fs", rows=ROWS) == \
        {"mode": "new", "parent": "p__sm__fs"}
    assert preset("new", pid=None, programme="p", parent=None, rows=ROWS) == \
        {"mode": "new", "parent": "p__overview"}
    assert preset("new", pid=None, programme=None, parent=None, rows=ROWS) == {"mode": "new"}


def test_plant_preset_ignores_unknown_ids():
    """PLANT: a hand-edited link with an unknown page must not preselect anything."""
    from app.request_agent import preset
    assert preset("improve", pid="nope", programme=None, parent=None, rows=ROWS) == {"mode": "improve"}
    assert preset("new", pid=None, programme="zz", parent="nope", rows=ROWS) == {"mode": "new"}
    assert preset("hack", pid=None, programme=None, parent=None, rows=ROWS) == {}


def test_theme_nav_carries_the_chat_context():
    from app.theme import resolve_nav
    n = resolve_nav({"screen": "pages", "ask": "new", "programme": "p", "parent": "p__sm__fs"},
                    {"pages": 1, "workspace": 1}, set())
    assert (n["ask"], n["programme"], n["parent"]) == ("new", "p", "p__sm__fs")


def test_plant_improve_takes_the_users_sentence_as_the_change():
    """PLANT (browser 2026-12-02): opened from 'Improve' on a page, the user wrote the change and
    the agent asked for a goal from the new-page list instead."""
    def runner(**kw):
        return {"updates": {}, "question": "Was soll die Seite erreichen?"}

    chat = Chat(PT, ROWS, runner=runner, model="m")
    chat.state = {"mode": "improve", "page": "p__sm__fs"}
    reply = chat.say("Die Seite soll stärker auf berufsbegleitend eingehen")
    assert chat.state["goal"] == "Die Seite soll stärker auf berufsbegleitend eingehen"
    assert reply.startswith("Here is what I understood")


def test_improve_prompt_says_goal_is_the_change_in_own_words():
    from app.request_agent import SYSTEM
    assert "improve" in SYSTEM and "own words" in SYSTEM



NEW = {"mode": "new", "page_type": "study_model", "label": "Teilzeit Plus", "parent": "p__overview",
       "goal": "start_application", "audience_intent": "no_abitur", "market": "DE"}


def test_save_new_page_goes_through_the_registry_with_the_request():
    from app.request_agent import save_new
    calls = []

    def add_page(parent_id, page_type, segment, **kw):
        calls.append((parent_id, page_type, segment, kw))
        return {"id": f"{parent_id}__x"}

    entry = save_new(NEW, PT, add_page, root="R")
    parent, ptype, seg, kw = calls[0]
    assert (parent, ptype, seg) == ("p__overview", "study_model", "teilzeit-plus")
    assert kw["label"] == "Teilzeit Plus" and kw["model"] == "Teilzeit Plus" and kw["who"] == "user"
    assert kw["goal"] == "start_application" and kw["audience_intent"] == "no_abitur" and kw["root"] == "R"
    assert entry["id"] == "p__overview__x"


def test_plant_save_new_refuses_incomplete_or_new_programme():
    from app.request_agent import save_new
    with pytest.raises(ValueError):
        save_new({**NEW, "label": ""}, PT, lambda *a, **k: None, root="R")
    with pytest.raises(ValueError, match="New programme"):
        save_new({**NEW, "parent": {"new_programme": {"name": "X", "degree": "B.A."}}}, PT,
                 lambda *a, **k: None, root="R")


def test_segment_is_a_clean_url_slug():
    from app.request_agent import segment
    assert segment("Duales Studium – Plus (B.A.)") == "duales-studium-plus-b-a"
    assert segment("Übergänge & Größe") == "uebergaenge-groesse"

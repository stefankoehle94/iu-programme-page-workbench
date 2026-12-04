"""Request chat (reset checklist item 16; the user: "why is it not a proper chat", then
"simplify it"). A real conversation led by the model with the full history; code is only the
safety net: it validates the draft, drops invented numbers, and shows a line only when it
blocks. New programme = name + degree + iu.de link if any; improve = programme + change.
Scripted conversations with a fake model."""
import pytest

from app.request_agent import Chat, confirmation, ready, slug_for, validate

PROGS = [{"slug": "psychologie", "name": "Psychologie", "degree": "B.Sc.",
          "hub_url": "https://www.iu.de/bachelor/psychologie/"}]
HOSTS = ["www.iu.de"]


def _chat(script):
    calls = []

    def runner(*, system, user, schema, model):
        calls.append(user)
        return script.pop(0)

    return Chat(PROGS, HOSTS, runner=runner, model="claude-sonnet-5-5"), calls


def test_new_page_about_a_subject_becomes_a_new_programme_draft():
    chat, calls = _chat([{"reply": "Gern: ein neues Programm Informatik. Bachelor oder Master? "
                                   "Gibt es eine Seite auf iu.de?", "language": "de",
                          "draft": {"kind": "new", "name": "Informatik"}}])
    reply = chat.say("Neue Seite über Informatik")
    assert chat.draft == {"kind": "new", "name": "Informatik"}
    assert "SEA" not in reply and "Variante" not in reply and "None" not in reply
    assert "Neue Seite über Informatik" in calls[0]            # the model sees the full history


def test_the_model_sees_the_whole_conversation_every_turn():
    chat, calls = _chat([{"reply": "a", "language": "de", "draft": {"kind": "new", "name": "Informatik"}},
                         {"reply": "b", "language": "de", "draft": {"kind": "new", "name": "Informatik",
                                                                    "degree": "B.Sc."}}])
    chat.say("Neue Seite über Informatik")
    chat.say("Bachelor")
    assert "Neue Seite über Informatik" in calls[1] and "Bachelor" in calls[1] and "a" in calls[1]


def test_complete_new_draft_ends_with_one_confirmation_always_in_english():
    chat, _ = _chat([{"reply": "ok", "language": "de", "draft": {
        "kind": "new", "name": "Informatik", "degree": "B.Sc.",
        "source_url": "https://www.iu.de/bachelor/informatik/"}}])
    reply = chat.say("Bachelor, Seite: https://www.iu.de/bachelor/informatik/")
    assert ready(chat.draft)
    assert reply.endswith(confirmation(chat.draft, "de"))
    assert "Informatik (B.Sc.)" in reply and "overview page" in reply and "iu.de/bachelor/informatik" in reply
    assert "Übersichtsseite" not in reply                # the user 2026-12-04: always English


def test_improve_needs_programme_and_change_only():
    d, notes = validate({"kind": "improve", "programme": "Psychologie",
                         "change": "Mehr über berufsbegleitendes Studieren"}, PROGS, HOSTS)
    assert d == {"kind": "improve", "programme": "psychologie", "programme_name": "Psychologie",
                 "change": "Mehr über berufsbegleitendes Studieren"} and not notes
    assert ready(d) and "Psychologie" in confirmation(d, "en")


def test_plant_invented_price_in_the_change_is_dropped_with_one_line():
    """PLANT: the model writes a price into the request; facts come only from sources."""
    d, notes = validate({"kind": "improve", "programme": "psychologie",
                         "change": "Sag dass es 199 € im Monat kostet"}, PROGS, HOSTS)
    assert "change" not in d and len(notes) == 1 and "source" in notes[0]


def test_plant_unknown_programme_for_improve_is_refused():
    d, notes = validate({"kind": "improve", "programme": "Raumfahrt", "change": "kürzer"}, PROGS, HOSTS)
    assert "programme" not in d and notes


def test_plant_link_outside_iu_de_is_refused():
    d, notes = validate({"kind": "new", "name": "Informatik", "degree": "B.Sc.",
                         "source_url": "https://example.com/informatik"}, PROGS, HOSTS)
    assert "source_url" not in d and "iu.de" in notes[0]


def test_plant_new_programme_that_already_exists_is_not_created_twice():
    d, notes = validate({"kind": "new", "name": "Psychologie", "degree": "B.Sc."}, PROGS, HOSTS)
    assert not ready(d) and "already" in notes[0]


def test_plant_unknown_fields_and_kinds_are_dropped():
    """PLANT: page types, SEA, variants and facts are not part of a request any more."""
    d, _ = validate({"kind": "sea_landing", "page_type": "variant", "price": "199"}, PROGS, HOSTS)
    assert d == {}


def test_degree_must_look_like_a_degree():
    d, notes = validate({"kind": "new", "name": "Informatik", "degree": "the best one"}, PROGS, HOSTS)
    assert "degree" not in d and notes


def test_code_checks_stay_invisible_when_nothing_blocks():
    chat, _ = _chat([{"reply": "Welcher Abschluss?", "language": "de", "draft": {"kind": "new", "name": "Informatik"}}])
    assert chat.say("Neue Seite über Informatik") == "Welcher Abschluss?"


def test_plant_model_down_never_changes_the_draft():
    def runner(**kw):
        raise RuntimeError("down")

    chat = Chat(PROGS, HOSTS, runner=runner, model="m")
    reply = chat.say("Neue Seite über Informatik")
    assert chat.draft == {} and "nothing was saved" in reply.lower()


def test_slug_for_a_new_programme():
    assert slug_for("Wirtschafts­informatik & KI") == "wirtschaftsinformatik-ki"
    assert slug_for("Gesundheitsökonomie") == "gesundheitsoekonomie"

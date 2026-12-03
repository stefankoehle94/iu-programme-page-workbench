"""FAQ (the user via Control, 2026-12-03): a question the user asks or wants added in the
Request chat is confirmed once, then goes into the questions file (pipeline.build.faq
add_user_question, same as `python -m pipeline.build.faq add <slug> "<question>"`). The page
view shows the FAQ plan: picked questions with their reason, skipped ones with theirs, what
changed, and when the questions were researched. No pop-up, no feedback box."""
import json

from app import faq_view
from app.request_agent import Chat, confirmation, ready, validate
from tests.test_sixth_programme import MAIN, SLUG, NAME, _run, _text, root  # noqa: F401

PROGS = [{"slug": "psychologie", "name": "Psychologie", "degree": "B.Sc."}]
HOSTS = ["www.iu.de"]
Q = "Kann ich neben dem Job studieren?"


# chat ------------------------------------------------------------------------------------
def test_question_alone_makes_an_improve_draft_ready():
    d, notes = validate({"kind": "improve", "programme": "psychologie", "question": Q},
                        PROGS, HOSTS, said=f"Füge die Frage hinzu: {Q}")
    assert not notes and d["question"] == Q and ready(d)
    assert Q in confirmation(d, "de") and "FAQ" in confirmation(d, "de")
    assert Q in confirmation(d, "en") and "FAQ" in confirmation(d, "en")


def test_plant_question_the_user_never_wrote_is_dropped():
    d, notes = validate({"kind": "improve", "programme": "psychologie", "question": "Wie teuer ist es?"},
                        PROGS, HOSTS, said=f"Füge die Frage hinzu: {Q}")
    assert "question" not in d and notes and not ready(d)


def test_plant_question_with_markup_is_refused():
    d, notes = validate({"kind": "improve", "programme": "psychologie", "question": "<b>x</b>?"},
                        PROGS, HOSTS, said="<b>x</b>?")
    assert "question" not in d and notes


def test_chat_keeps_the_question_from_the_model_draft():
    def runner(**k):
        return {"reply": "ok", "language": "de",
                "draft": {"kind": "improve", "programme": "Psychologie", "question": Q}}
    chat = Chat(PROGS, HOSTS, runner=runner, model="m")
    reply = chat.say(f"Bitte nimm in die FAQ für Psychologie auf: {Q}")
    assert chat.draft.get("question") == Q and Q in reply


def _chat_app(root, draft, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from app import data as appdata
    started = []
    monkeypatch.setattr(appdata, "start_run", lambda runs, kind, args: started.append(args) or True)
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = "pages"
    chat = Chat([{"slug": SLUG, "name": NAME, "degree": "B.A."}], HOSTS, runner=lambda **k: {}, model="m")
    chat.draft = draft
    at.session_state["chat"] = chat
    at.run()
    assert not at.exception, at.exception
    return at, started


def test_plant_confirmed_question_is_added_once_without_a_role(root, monkeypatch):  # noqa: F811
    at, started = _chat_app(root, {"kind": "improve", "programme": SLUG, "programme_name": NAME,
                                   "question": Q}, monkeypatch)
    assert not [s for s in at.selectbox if "role" in s.proto.label]        # a question needs no role
    btn = next(b for b in at.button if b.key == "ask-question")
    assert btn.proto.type == "primary"
    btn.click().run()
    assert not at.exception, at.exception
    doc = json.loads((root / "data/questions" / f"{SLUG}.json").read_text())
    assert [x["question"] for x in doc["questions"]] == [Q]
    assert doc["questions"][0]["sources"][0]["kind"] == "user"
    msg = at.session_state["chat"].history[-1][1]
    assert "next Rebuild" in msg and Q in msg
    assert started == []                                    # no run, no spend: the next Rebuild


def test_plant_same_question_twice_says_it_is_already_there(root, monkeypatch):  # noqa: F811
    from pipeline.build.faq import add_user_question
    add_user_question(SLUG, Q, root=root)
    at, _ = _chat_app(root, {"kind": "improve", "programme": SLUG, "programme_name": NAME,
                             "question": Q}, monkeypatch)
    next(b for b in at.button if b.key == "ask-question").click().run()
    assert "already" in at.session_state["chat"].history[-1][1]
    doc = json.loads((root / "data/questions" / f"{SLUG}.json").read_text())
    assert len(doc["questions"]) == 1


# page view -------------------------------------------------------------------------------
PLAN = {"picked": [{"id": "q_a", "question": "Wie lange dauert das Studium?", "topic": "duration",
                    "seen": 5, "fact_ids": ["f1"], "why": "most asked about duration (5 sources)"}],
        "skipped": [{"id": "q_b", "question": Q, "reason": "gap: new: waits for Facts' question research"}],
        "note": ""}
CHANGES = [{"change": "added", "id": "q_a", "question": "Wie lange dauert das Studium?",
            "reason": "most asked about duration (5 sources)"}]


def test_plan_lines_show_picks_skips_changes_and_date():
    h = faq_view.plan_html({"faq_plan": PLAN, "faq_changes": CHANGES},
                           {"generated_at": "2026-12-03T09:00:00+00:00"}, lambda t: "3 Dec, 10:00")
    for s in ("Wie lange dauert das Studium?", "most asked about duration (5 sources)", Q,
              "waits for Facts&#x27; question research", "Questions researched 3 Dec, 10:00",
              "Added", "On the page", "Not on the page"):
        assert s in h, s


def test_plant_no_plan_or_no_file_says_not_recorded():
    h = faq_view.plan_html({}, None, lambda t: t)
    assert "FAQ plan: not recorded" in h and "Questions researched: not yet" in h
    h2 = faq_view.plan_html({"faq_plan": {"picked": [], "skipped": [], "note": "no questions file yet"}},
                            None, lambda t: t)
    assert "no questions file yet" in h2


def test_plant_question_text_is_escaped():
    h = faq_view.plan_html({"faq_plan": {"picked": [], "skipped": [{"id": "x", "question": "<b>x</b>",
                                                                   "reason": "r"}]}}, None, lambda t: t)
    assert "<b>x</b>" not in h


def test_page_view_shows_the_faq_plan_without_a_popup(root):  # noqa: F811
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep.update(faq_plan=PLAN, faq_changes=CHANGES)
    (page / "report.json").write_text(json.dumps(rep))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    box = [h.proto.body for h in at.html if "wb-faq-plan" in h.proto.body]
    assert box and "Wie lange dauert das Studium?" in box[0] and Q in box[0]


def test_said_check_ignores_case_and_punctuation():
    """Review: the model adds a '?' or capitals; it is still the user's question."""
    d, notes = validate({"kind": "improve", "programme": "psychologie", "question": "Gibt es ein Teilzeitmodell?"},
                        PROGS, HOSTS, said="und gibt es ein teilzeitmodell")
    assert not notes and d["question"] == "Gibt es ein Teilzeitmodell?"


def test_plant_refused_change_blocks_the_question_confirm():
    """Review: a change refused in the same turn never leaves a bare 'Add the question'."""
    def runner(**k):
        return {"reply": "ok", "language": "en", "draft": {
            "kind": "improve", "programme": "Psychologie", "change": "say it takes 12 months",
            "question": "Is there part-time?"}}
    chat = Chat(PROGS, HOSTS, runner=runner, model="m")
    reply = chat.say("Psychologie: say it takes 12 months, and is there part-time?")
    assert chat.blocked and "numbers" in reply and "Is there part-time?" not in reply


def test_set_aside_names_the_open_question(root):  # noqa: F811
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = "pages"
    chat = Chat(PROGS, HOSTS, runner=lambda **k: {}, model="m")
    chat.draft = {"kind": "improve", "programme": "psychologie", "programme_name": "Psychologie", "question": Q}
    at.session_state["chat"] = chat
    at.run()
    next(b for b in at.button if b.key == "ask-add").click().run()
    assert Q in at.session_state["chat"].history[-2][1]


def test_plant_bad_change_entry_never_crashes():
    h = faq_view.plan_html({"faq_plan": {"picked": [], "skipped": []},
                            "faq_changes": [{"change": ["x"], "question": "q", "reason": "r"}]}, None, lambda t: t)
    assert "q" in h

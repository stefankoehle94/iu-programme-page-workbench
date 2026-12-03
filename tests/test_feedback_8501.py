"""The user's feedback on 8501 (2026-12-03, relayed by Control). Rule: "There should be
generally nothing on those pages that are there and not really working or not really leading
to anything for the customer."
1. No "Check sources daily" menu: nothing schedules it.
2. "Add a programme" is obvious on the overview and goes through the chat.
3. No long brief form: the agent asks in the chat, only for what is missing (the top facts).
4. Keyword budget: the last collapsed line on the overview."""
from app.request_agent import Chat, brief_from_draft, confirmation, ready, validate
from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: F401

PROGS = [{"slug": "psychologie", "name": "Psychologie", "degree": "B.Sc."}]
HOSTS = ["www.iu.de"]
FIELDS = ["admission_abitur", "price", "duration", "state_recognition", "degree", "contents"]


def test_new_programme_without_iu_page_collects_a_brief_in_the_chat():
    d, notes = validate({"kind": "new", "name": "Neufach", "degree": "B.A.",
                         "brief": {"price": "329 € im Monat", "duration": "36 Monate"}},
                        PROGS, HOSTS, brief_fields=FIELDS,
                        said="329 € im Monat, 36 Monate")
    assert not notes and d["brief"] == {"price": "329 € im Monat", "duration": "36 Monate"}
    assert ready(d)
    c = confirmation(d, "en")
    assert "brief" in c and "price" in c and "admission_abitur" in c     # says what stays a gap


def test_plant_brief_field_outside_iu_fields_is_dropped():
    """PLANT: outside-world claims need an official source, not a brief."""
    d, notes = validate({"kind": "new", "name": "Neufach", "degree": "B.A.",
                         "brief": {"career_fields": "Psychotherapeut"}}, PROGS, HOSTS,
                        brief_fields=FIELDS, said="Psychotherapeut")
    assert "brief" not in d and notes


def test_plant_new_programme_without_page_or_brief_is_not_ready():
    d, _ = validate({"kind": "new", "name": "Neufach", "degree": "B.A."}, PROGS, HOSTS,
                    brief_fields=FIELDS)
    assert not ready(d)


def test_brief_from_draft_has_the_saved_shape():
    b = brief_from_draft({"kind": "new", "name": "Neufach", "degree": "B.A.",
                          "brief": {"price": "329 € im Monat"}}, "neufach", "Studienberatung",
                         "2026-12-03")
    assert b == {"programme": "neufach", "name": "Neufach", "degree": "B.A.",
                 "provided_by": "Studienberatung", "provided_at": "2026-12-03",
                 "fields": {"price": [{"model": None, "text": "329 € im Monat"}]},
                 "images": {"mode": "none"}}


def test_the_model_is_told_to_ask_only_for_missing_top_facts():
    seen = {}

    def runner(*, system, user, schema, model):
        seen["system"], seen["schema"] = system, schema
        return {"reply": "ok", "language": "en", "draft": {}}

    Chat(PROGS, HOSTS, runner=runner, model="m", brief_fields=FIELDS, top_facts=FIELDS[:5]).say("hi")
    assert "brief" in seen["schema"]["properties"]["draft"]["properties"]
    assert "only" in seen["system"] and "missing" in seen["system"]


def test_page_view_has_no_check_sources_daily_menu(root):  # noqa: F811
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    t = _text(at)
    assert "Check sources daily" not in t
    assert not any("Check sources daily" in (s.proto.label or "") for s in at.selectbox)
    assert not any("Check sources daily" in (s.proto.label or "") for s in at.toggle)


def test_overview_has_add_a_programme_that_opens_the_chat(root):  # noqa: F811
    at = _run(screen="pages")
    btn = next(b for b in at.button if b.proto.label == "Add a programme")
    btn.click().run()
    chat = at.session_state["chat"]
    assert chat.draft == {"kind": "new"}
    assert "name" in chat.history[-1][1].lower() and "degree" in chat.history[-1][1].lower()


def test_overview_has_no_brief_form(root):  # noqa: F811
    at = _run(screen="pages")
    assert not any("brief" in e.proto.label.lower() for e in at.expander)


def test_budget_is_the_last_collapsed_line(root):  # noqa: F811
    at = _run(screen="pages")
    labels = [e.proto.label for e in at.expander]
    assert labels[-1].startswith("Budget") and not at.expander[-1].proto.expanded


def test_create_page_from_a_chat_brief_saves_programme_and_brief(root, monkeypatch):  # noqa: F811
    import yaml
    from streamlit.testing.v1 import AppTest
    from app import data as appdata
    from tests.test_sixth_programme import MAIN
    cfgp = root / "config/programmes.yaml"                 # the real file's indent style
    cur = yaml.safe_load(cfgp.read_text())["programmes"]
    cfgp.write_text("programmes:\n" + "".join(
        f"  - slug: {p['slug']}\n    name: {p['name']}\n    degree: {p['degree']}\n" for p in cur))
    started = []
    monkeypatch.setattr(appdata, "start_run", lambda runs, kind, args: started.append(kind) or True)
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = "pages"
    chat = Chat([], HOSTS, runner=lambda **k: {}, model="m")
    chat.draft = {"kind": "new", "name": "Neufach", "degree": "B.A.",
                  "brief": {"price": "329 € im Monat"}}
    at.session_state["chat"] = chat
    at.run()
    roles = [s for s in at.selectbox if "role" in s.proto.label]
    assert roles, "a brief needs the giver's role"
    role = roles[0].value
    next(b for b in at.button if b.key == "ask-create").click().run()
    assert not at.exception, at.exception
    progs = yaml.safe_load((root / "config/programmes.yaml").read_text())["programmes"]
    assert any(p["slug"] == "neufach" for p in progs)
    brief = yaml.safe_load((root / "data/briefs/neufach.yaml").read_text())
    assert brief["fields"]["price"][0]["text"] == "329 € im Monat"
    assert brief["provided_by"] == role
    assert started == ["create-neufach"]


def test_plant_brief_value_the_user_never_said_is_dropped():
    """PLANT (review): the model writes a price no user message contains; it must not be saved."""
    def runner(**k):
        return {"reply": "ok", "language": "de", "draft": {
            "kind": "new", "name": "Neufach", "degree": "B.A.",
            "brief": {"price": "299 € im Monat", "duration": "36 Monate"}}}
    chat = Chat(PROGS, HOSTS, runner=runner, model="m", brief_fields=FIELDS, top_facts=FIELDS[:5])
    chat.say("Neufach, B.A., keine iu.de-Seite. Es dauert 36 Monate.")
    assert chat.draft.get("brief") == {"duration": "36 Monate"}


def test_confirmation_shows_every_brief_value():
    d = {"kind": "new", "name": "Neufach", "degree": "B.A.", "brief": {"duration": "36 Monate"}}
    assert "duration: 36 Monate" in confirmation(d, "en", top_facts=["duration"])


def test_plant_brief_value_with_markup_is_refused():
    said = "price: <b>329</b> and [x](http://e.x)"
    d, notes = validate({"kind": "new", "name": "N", "degree": "B.A.",
                         "brief": {"price": "<b>329</b>", "duration": "[x](http://e.x)"}},
                        PROGS, HOSTS, brief_fields=FIELDS, said=said)
    assert "brief" not in d and notes


def test_brief_is_dropped_on_an_improve_draft():
    d, _ = validate({"kind": "improve", "programme": "psychologie", "change": "kürzer",
                     "brief": {"price": "x"}}, PROGS, HOSTS, brief_fields=FIELDS, said="x")
    assert "brief" not in d


def test_add_a_programme_says_it_set_aside_an_open_draft(root):  # noqa: F811
    from streamlit.testing.v1 import AppTest
    from tests.test_sixth_programme import MAIN
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = "pages"
    chat = Chat(PROGS, HOSTS, runner=lambda **k: {}, model="m")
    chat.draft = {"kind": "improve", "programme": "psychologie", "programme_name": "Psychologie",
                  "change": "kürzer"}
    at.session_state["chat"] = chat
    at.run()
    next(b for b in at.button if b.key == "ask-add").click().run()
    msg = at.session_state["chat"].history[-2][1]
    assert "set aside" in msg and "kürzer" in msg

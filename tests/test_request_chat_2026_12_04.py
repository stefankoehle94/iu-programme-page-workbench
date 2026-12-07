"""Request chat fixes (the user 2026-12-04, relayed by Control): always English; one line per
fact the user gives (saved, or not saved and why); the role is set once under System and filled
in automatically; no repeated opening question and no "set aside" line; never ask for a link or
facts upfront: the agents look first."""
from app import briefs
from app.request_agent import SYSTEM, Chat, fact_lines, brief_status
from tests.test_sixth_programme import MAIN, SLUG, _run, _text, root  # noqa: F401

PROGS = [{"slug": "psychologie", "name": "Psychologie", "degree": "B.Sc."}]
HOSTS = ["www.iu.de"]
FIELDS = ["admission_abitur", "price", "duration", "degree"]


def test_the_model_is_told_english_and_never_to_ask_for_links_or_facts():
    assert "Always reply in English" in SYSTEM
    assert "Never ask for a link or for facts" in SYSTEM
    assert "Never repeat a question" in SYSTEM
    seen = {}

    def runner(*, system, user, schema, model):
        seen["user"] = user
        return {"reply": "ok", "language": "de", "draft": {}}
    chat = Chat(PROGS, HOSTS, runner=runner, model="m", brief_fields=FIELDS)
    chat.say("hallo")
    assert "Top facts still missing" not in seen["user"] and chat.language == "en"


def test_plant_one_line_per_fact_saved_or_why_not():
    def runner(**k):
        return {"reply": "Thanks.", "language": "de", "draft": {
            "kind": "new", "name": "Neufach", "degree": "B.A.",
            "brief": {"price": "299/m", "state_recognition": "ja", "duration": "12 Semester"}}}
    chat = Chat(PROGS, HOSTS, runner=runner, model="m", brief_fields=FIELDS)
    chat.labels = {"price": "Price", "state_recognition": "State recognition", "duration": "Duration"}
    reply = chat.say("Neufach B.A., 299/m, staatlich anerkannt ja")
    lines = reply.splitlines()
    assert "✓ Price: “299/m” (saved with the brief)" in lines
    assert any(x.startswith("✗ State recognition: not saved") and "the agents research it" in x
               for x in lines)
    assert any(x.startswith("✗ Duration: not saved") and "own words" in x for x in lines)
    assert chat.draft["brief"] == {"price": "299/m"} and not chat.blocked


def test_fact_lines_are_not_repeated_next_turn():
    def runner(**k):
        return {"reply": "ok", "language": "en", "draft": {
            "kind": "new", "name": "Neufach", "degree": "B.A.", "brief": {"price": "299/m"}}}
    chat = Chat(PROGS, HOSTS, runner=runner, model="m", brief_fields=FIELDS)
    assert "299/m" in chat.say("Neufach B.A. 299/m")
    assert "✓" not in chat.say("that's all")


def _app(root, chat):  # noqa: F811
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = "pages"
    at.session_state["chat"] = chat
    at.run()
    assert not at.exception, at.exception
    return at


def test_plant_add_a_programme_has_no_set_aside_line_and_no_repeated_opening(root):  # noqa: F811
    chat = Chat(PROGS, HOSTS, runner=lambda **k: {}, model="m")
    chat.draft = {"kind": "improve", "programme": "psychologie", "programme_name": "Psychologie",
                  "change": "kürzer"}
    at = _app(root, chat)
    next(b for b in at.button if b.key == "ask-add").click().run()
    next(b for b in at.button if b.key == "ask-add").click().run()
    said = [t for w, t in at.session_state["chat"].history if w == "agent"]
    assert not [t for t in said if "set aside" in t]
    assert len(said) == 1 and "name and degree" in said[0] and "link" not in said[0].lower()


def test_no_role_question_the_default_role_is_used(root, monkeypatch):  # noqa: F811
    import yaml
    from app import data as appdata
    monkeypatch.setattr(appdata, "start_run", lambda runs, kind, args: True)
    cfgp = root / "config/programmes.yaml"                 # the real file's indent style
    cur = yaml.safe_load(cfgp.read_text())["programmes"]
    cfgp.write_text("programmes:\n" + "".join(
        f"  - slug: {p['slug']}\n    name: {p['name']}\n    degree: {p['degree']}\n" for p in cur))
    cfg = root / "config/briefs.yaml"
    cfg.write_text(cfg.read_text().replace("default_provided_by: IU Produktmanagement",
                                           "default_provided_by: IU Marketing"))
    chat = Chat([], HOSTS, runner=lambda **k: {}, model="m")
    chat.draft = {"kind": "new", "name": "Neufach", "degree": "B.A.",
                  "brief": {"price": "329 € im Monat"}}
    at = _app(root, chat)
    assert not [s for s in at.selectbox if "role" in s.proto.label.lower()]
    next(b for b in at.button if b.key == "ask-create").click().run()
    brief = yaml.safe_load((root / "data/briefs/neufach.yaml").read_text())
    assert brief["provided_by"] == "IU Marketing"


def test_system_has_no_role_picker(root):  # noqa: F811
    at = _run(screen="system")
    assert not [s for s in at.selectbox if s.key == "sys-role"]
    assert not [b for b in at.button if b.key == "sys-role-save"]

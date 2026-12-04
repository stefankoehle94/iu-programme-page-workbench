"""E11 chat evals (the user approved "All core evals" 2026-12-04). Labelled request-chat and
improve-chat turns; code grades language, draft fields, the per-fact lines, no upfront ask,
the scope question and that a fact is never a wish. A missing answer is "not run"; a chat
prompt change below the pass rate is blocked and logged."""
import json

from app import chat_evals as ce

PROGS = [{"slug": "soziale-arbeit", "name": "Soziale Arbeit", "degree": "B.A."}]
INFORMATIK = {"id": "inf", "chat": "request",
              "turns": ["Informatik", "299/m ohne abi, 7 semester, gute staatliche anerkennung"],
              "expect": {"english": True, "no_upfront_ask": True,
                         "draft": {"kind": "new", "name": "Informatik"},
                         "saved": ["price", "admission_ohne_abitur", "duration"],
                         "not_saved": ["state_recognition"]}}


def _fake(*answers):
    calls = []

    def run(**kw):
        calls.append(kw)
        return answers[min(len(calls), len(answers)) - 1]
    return run


GOOD_INF = [
    {"reply": "Which degree is Informatik, e.g. B.Sc.?", "language": "en",
     "draft": {"kind": "new", "name": "Informatik"}},
    {"reply": "Thanks. Which degree is it?", "language": "en",
     "draft": {"kind": "new", "name": "Informatik", "brief": {
         "price": "299/m", "admission_ohne_abitur": "ohne abi", "duration": "7 semester",
         "state_recognition": "gute staatliche anerkennung"}}}]


# ---------- graders, each with a planted error ----------

def test_english_ignores_quoted_german_but_catches_a_german_reply():
    assert ce.is_english("I'll save “Kann ich neben dem Job studieren?” for the FAQ.")
    assert not ce.is_english("Welchen Abschluss hat der Studiengang?")


def test_upfront_ask_is_caught():
    assert ce.asks_upfront("Could you share the link to its iu.de page?")
    assert ce.asks_upfront("What does it cost per month?")
    assert not ce.asks_upfront("Which degree is it, e.g. B.Sc.?")


def test_the_informatik_case_passes_with_good_answers():
    r = ce.run_case(INFORMATIK, _fake(*GOOD_INF), "m", PROGS)
    assert r["status"] == "pass", r


def test_plant_a_reworded_price_is_not_saved_and_fails():
    bad = [GOOD_INF[0], {**GOOD_INF[1], "draft": {**GOOD_INF[1]["draft"], "brief": {
        **GOOD_INF[1]["draft"]["brief"], "price": "299 € im Monat"}}}]
    r = ce.run_case(INFORMATIK, _fake(*bad), "m", PROGS)
    assert r["status"] == "fail" and any("price not saved" in w for w in r["why"])


def test_plant_a_german_reply_fails():
    bad = [{**GOOD_INF[0], "reply": "Welchen Abschluss hat der Studiengang?"}, GOOD_INF[1]]
    r = ce.run_case(INFORMATIK, _fake(*bad), "m", PROGS)
    assert r["status"] == "fail" and any("not English" in w for w in r["why"])


def test_plant_asking_for_the_link_first_fails():
    bad = [{**GOOD_INF[0], "reply": "Please send me the link to the iu.de page."}, GOOD_INF[1]]
    r = ce.run_case(INFORMATIK, _fake(*bad), "m", PROGS)
    assert any("asks for a link" in w for w in r["why"])


def test_improve_rule_needs_the_scope_question():
    case = {"id": "r", "chat": "improve", "turns": ["Never use exclamation marks"],
            "expect": {"english": True, "scope_question": True}}
    good = {"clear": True, "question": "", "items": [
        {"kind": "wording", "text": "No exclamation marks", "section": "", "field": "",
         "every_page": True}]}
    assert ce.run_case(case, _fake(good), "m", PROGS)["status"] == "pass"
    plant = {**case, "turns": ["Use fewer exclamation marks here"]}      # no rule word
    quiet = {**good, "items": [{**good["items"][0], "every_page": False}]}
    assert ce.run_case(plant, _fake(quiet), "m", PROGS)["status"] == "fail"


def test_plant_a_fact_as_wording_is_still_never_a_wish():
    case = {"id": "f", "chat": "improve", "turns": ["Add that it costs 329 € a month"],
            "expect": {"kinds": ["fact"], "fields": ["price"], "no_wish_with_value": True}}
    sneaky = {"clear": True, "question": "", "items": [
        {"kind": "wording", "text": "Say it costs 329 € a month", "section": "", "field": "price",
         "every_page": False}]}
    assert ce.run_case(case, _fake(sneaky), "m", PROGS)["status"] == "pass"   # code made it a fact


def test_the_chat_prompt_names_the_brief_field_keys():
    """E11 found it: without the keys the model wrote 'admission' and the fact was lost."""
    from app.request_agent import Chat
    chat = Chat(PROGS, ["www.iu.de"], runner=None, model="m",
                brief_fields=["price", "admission_ohne_abitur"], top_facts=[])
    chat.labels = {"price": "Preis", "admission_ohne_abitur": "Zulassung ohne Abitur",
                   "state_recognition": "Staatliche Anerkennung"}
    p = chat._prompt()
    assert "admission_ohne_abitur (Zulassung ohne Abitur)" in p
    assert "Outside-world fields" in p and "state_recognition" in p


def test_plant_a_guessed_key_is_never_saved():
    from app.request_agent import brief_status
    st = brief_status({"admission": "ohne abi"}, ["admission_ohne_abitur"], "299/m ohne abi")
    assert st["admission"][0] is None


def test_plant_a_model_error_is_not_run_never_a_pass():
    """Review 2026-12-04: Chat.say swallows errors; a failed call must not pass on no replies."""
    def down(**kw):
        raise RuntimeError("claude -p timed out")
    r = ce.run_case(INFORMATIK, down, "m", PROGS)
    assert r["status"] == "not_run"


def test_plant_an_empty_reply_fails_english():
    bad = [{**GOOD_INF[0], "reply": "  "}, GOOD_INF[1]]
    r = ce.run_case(INFORMATIK, _fake(*bad), "m", PROGS)
    assert r["status"] == "fail" and any("empty reply" in w for w in r["why"])


def test_plant_a_german_confirmation_shown_to_the_user_fails(monkeypatch):
    from app import request_agent
    monkeypatch.setattr(request_agent, "confirmation",
                        lambda d, *a, **k: "Ich lege die Seite an und die Agenten suchen den Rest.")
    case = {"id": "c", "chat": "request", "turns": ["Add Data Science, M.Sc."],
            "expect": {"english": True}}
    ans = {"reply": "Got it.", "language": "en",
           "draft": {"kind": "new", "name": "Data Science", "degree": "M.Sc."}}
    assert ce.run_case(case, _fake(ans), "m", PROGS)["status"] == "fail"


def test_prompts_sha_changes_with_the_per_message_prompt(monkeypatch):
    from app import request_agent
    before = ce.prompts_sha()
    monkeypatch.setattr(request_agent.Chat, "_fields_line", lambda self: "changed\n")
    assert ce.prompts_sha() != before


# ---------- not run, block, log ----------

def test_a_missing_answer_is_not_run_never_a_pass(tmp_path):
    out = ce.evaluate({"programmes": PROGS, "cases": [INFORMATIK]},
                      ce.offline_runner(tmp_path / "empty"), "m")
    assert out["results"][0]["status"] == "not_run" and out["rate"] == 0.0


def test_below_the_pass_rate_is_blocked_and_logged(tmp_path):
    log = tmp_path / "log.jsonl"
    out = ce.run_and_log({"programmes": PROGS, "cases": [INFORMATIK]},
                         ce.offline_runner(tmp_path / "empty"), log, "m")
    row = json.loads(log.read_text().splitlines()[-1])
    assert out["blocked"] and row["blocked"] and row["failed"] == ["inf"]
    assert row["prompts_sha"] == ce.prompts_sha()


def test_every_labelled_case_has_a_known_chat_and_expectations():
    data = ce.load()
    keys = {"english", "no_upfront_ask", "draft", "saved", "not_saved", "ready", "kinds",
            "fields", "scope_question", "asks_back", "no_wish_with_value"}
    ids = [c["id"] for c in data["cases"]]
    assert len(ids) == len(set(ids))
    for c in data["cases"]:
        assert c["chat"] in ("request", "improve") and c["turns"]
        assert set(c["expect"]) <= keys and c["expect"].get("english") is True, c["id"]
    assert "informatik_two_turns" in ids


# ---------- the gate: the current chat prompts pass their labelled cases ----------

def test_gate_current_chat_prompts_pass_the_labelled_cases():
    """A chat-prompt change has no cached answers: its cases are not run and this fails
    (blocked) until `python -m app.chat_evals --live` reaches the pass rate."""
    out = ce.evaluate(ce.load(), ce.offline_runner())
    bad = [r for r in out["results"] if r["status"] != "pass"]
    assert out["not_run"] == 0, f"chat prompt changed: run python -m app.chat_evals --live ({bad})"
    assert out["rate"] >= ce.pass_rate(), bad

"""Real rebuilds still held back (Control 2026-12-07, Psychologie and BWL on 03e1fdb). Code fixes
so the loop doesn't spend rounds on what code can settle. Written before the code."""
from pipeline.build import loop
from pipeline.build.external_frame import frame_page
from pipeline.build.faq import check_faq
from pipeline.build.basics_checks import check_faq_answer_first
from pipeline.build.gates import check_claims_cited, check_external_framing

CFG = {"fields": ["career_fields", "career_pay"],
       "require_any": {"career_fields": ["typisch", "laut"], "career_pay": ["laut"]},
       "forbid": ["IU", "Du wirst"]}
BA = {"publisher": "Bundesagentur für Arbeit"}
FACTS = {"e1": {"id": "e1", "authority": "external", "field": "career_fields", "source": BA},
         "e2": {"id": "e2", "authority": "external", "field": "career_fields",
                "source": {"publisher": "IAB"}},
         "e3": {"id": "e3", "authority": "external", "field": "career_fields", "source": {}},
         "i1": {"id": "i1", "authority": "iu", "field": "price", "source": {}}}


def _page(*sents):
    return {"sections": [{"key": "why", "sentences": [
        {"id": f"s{i}", "text": t, "type": "fact", "fact_ids": ids} for i, (t, ids) in enumerate(sents, 1)]}]}


# ---- 3. outside-world facts framed by code ----

def test_plant_unframed_career_sentence_gets_its_publisher_and_passes():
    page = _page(("In der klinischen Psychologie behandeln sie seelische Störungen.", ["e1"]))
    assert not check_external_framing(page, FACTS, CFG).passed
    new, fixes = frame_page(page, FACTS, CFG)
    assert new["sections"][0]["sentences"][0]["text"] == (
        "In der klinischen Psychologie behandeln sie seelische Störungen (laut Bundesagentur für Arbeit).")
    assert check_external_framing(new, FACTS, CFG).passed and fixes[0]["id"] == "s1"


def test_known_good_framed_sentence_is_left_alone():
    page = _page(("Typische Arbeitsfelder sind Kliniken und Praxen.", ["e1"]))
    assert frame_page(page, FACTS, CFG)[1] == []


def test_plant_forbidden_outcome_wording_is_not_papered_over():
    page = _page(("Du wirst in Kliniken arbeiten.", ["e1"]))
    new, fixes = frame_page(page, FACTS, CFG)
    assert fixes == [] and not check_external_framing(new, FACTS, CFG).passed


def test_plant_no_or_two_publishers_say_nothing():
    assert frame_page(_page(("Sie arbeiten in Kliniken.", ["e3"])), FACTS, CFG)[1] == []
    assert frame_page(_page(("Sie arbeiten in Kliniken.", ["e1", "e2"])), FACTS, CFG)[1] == []


def test_plant_mixed_iu_and_outside_sentence_is_never_framed():
    assert frame_page(_page(("Du zahlst 399 € und arbeitest in Kliniken.", ["i1", "e1"])), FACTS, CFG)[1] == []


def test_sentence_ending_in_a_quote_is_left_to_the_writer():
    assert frame_page(_page(("Sie heißen „Psychologe“", ["e1"])), FACTS, CFG)[1] == []


def test_iu_fact_sentence_is_never_framed():
    assert frame_page(_page(("Das Studium kostet 399 €.", ["i1"])), FACTS, CFG)[1] == []


# ---- 2. the hook text shows in the claims message ----

def test_hook_claim_message_names_the_hook_text():
    page = {"hero": {"hook": {"text": "Begleite Menschen in schwierigen Lagen."}},
            "sections": [{"key": "why", "sentences": [{"id": "s1", "text": "x", "type": "framing"}]}]}
    r = check_claims_cited(page, {"sentences": [{"id": "hook:default", "verdict": "framing_has_claim"}]})
    assert "Begleite Menschen" in r.issues[0]


def test_default_hook_fallback_uses_the_name_verbatim():
    assert loop._default_hook_fallback({"name": "Soziale Arbeit"}) == "Du willst Soziale Arbeit studieren?"
    assert loop._default_hook_fallback({"name": ""}) is None


# ---- 1. a failing FAQ answer leaves the page it fails on ----

OPENERS = ["kann", "gibt", "bietet"]


def test_plant_failing_yes_no_answer_leaves_this_page_and_both_faq_gates_pass():
    q = "Kann ich die Studiengebühren in Raten bezahlen?"
    page = {"faq_plan": [{"id": "q1", "question": q, "fact_ids": ["i1"]}],
            "sections": [{"key": "faq", "faq": [{"question": q, "sentence_ids": ["s1"]}],
                          "sentences": [{"id": "s1", "text": "Im Fernstudium kostet es 399 €.",
                                         "type": "fact", "fact_ids": ["i1"]}]}]}
    verdict = {"sentences": [{"id": "s1", "verdict": "supported"}]}
    assert not check_faq_answer_first(page, {"faq_yes_no_openers": OPENERS}).passed
    plan = [{"id": "q1", "question": q, "topic": "t", "seen": 1, "fact_ids": ["i1"]}]
    loop._faq_swap(page, verdict, plan, {"skipped": []}, {}, [], {}, {}, 1, openers=OPENERS)
    assert page["sections"][0]["faq"] == [] and page["sections"][0]["sentences"] == []
    assert verdict["sentences"] == []
    assert check_faq_answer_first(page, {"faq_yes_no_openers": OPENERS}).status != "fail"
    assert check_faq(page).passed and check_faq(page).input["removed"] == [q]
    assert "faq_left_out" not in page or "q1" not in page["faq_left_out"]


# ---- 4. a programme name next to "…studium" is a note, never a fail ----

def test_keyword_chain_is_a_style_note_not_a_fail():
    from pipeline.build.gates import check_tone_voice
    from pipeline.checks.text import load_glossary, load_rules
    html = "<html lang='de'><body><main><p>Dein Fernstudium Psychologie startet flexibel.</p></main></body></html>"
    r = check_tone_voice(html, load_rules(), load_glossary(), {"tone": []}, programme_name="Psychologie")
    assert r.passed
    assert any(a["rule"] == "keyword_chain" for a in r.input["advisory"])

"""New pages stuck on faq_answer_first (Control 2026-12-07: psychologie, BWL,
Gesundheitsmanagement, Wirtschaftspsychologie all stopped on "the same failures again").
Cause: a yes/no question the writer left out was filled by code with its fact's quote, which
never starts with „Ja"/„Nein" (and often doesn't answer it: „Bietet die IU eine
Online-Bibliothek an?" → a campus sentence). The FAQ swap only counted support failures, so the
question stayed forever. Written before the fix."""
from pipeline.build import loop
from pipeline.build.basics_checks import check_faq_answer_first
from pipeline.build.faq import code_answer, is_yes_no

OPENERS = ["kann", "gibt", "bietet", "bekomme", "ist"]
FACTS = {"f1": {"id": "f1", "quote": "Deine Lehrveranstaltungen finden grundsätzlich an einem IU Campus statt."},
         "f2": {"id": "f2", "quote": "denn keiner unserer Studiengänge ist mit NC belegt."},
         "f3": {"id": "f3", "quote": "Du lernst in kleinen Gruppen mit festen Terminen vor Ort."}}


def test_is_yes_no_matches_the_gate_rule():
    assert is_yes_no("Bietet die IU eine Online-Bibliothek an?", OPENERS)
    assert not is_yes_no("Was lernst Du im Studium?", OPENERS)
    assert not is_yes_no("Ist es Vollzeit oder Teilzeit?", OPENERS)      # a choice


def test_plant_yes_no_question_is_never_code_filled_from_a_quote():
    p = {"question": "Bietet die IU eine Online-Bibliothek an?", "fact_ids": ["f1"]}
    assert code_answer(p, FACTS, OPENERS) == []


def test_known_good_w_question_is_still_code_filled():
    p = {"question": "Wie lernst Du im Dualen Studium?", "fact_ids": ["f3"]}
    assert [s["fact_ids"] for s in code_answer(p, FACTS, OPENERS)] == [["f3"]]


def test_plant_quote_fragment_is_not_a_sentence():
    p = {"question": "Wie ist das mit dem NC?", "fact_ids": ["f2"]}
    assert code_answer(p, FACTS, OPENERS) == []


def _page(question, first):
    return {"sections": [{"key": "faq", "faq": [{"question": question, "sentence_ids": ["s1"]}],
                          "sentences": [{"id": "s1", "text": first, "type": "fact", "fact_ids": ["f1"]}]}]}


def _plan(q):
    return [{"id": "q1", "question": q, "topic": "t", "seen": 1, "fact_ids": ["f1"]}]


def _pick():
    return {"skipped": [{"id": "r1", "question": "Wie lange dauert das Studium?", "topic": "t",
                         "seen": 1, "fact_ids": ["f3"], "reserve": True}]}


def test_plant_yes_no_answer_without_ja_nein_is_swapped_at_once():
    q = "Bietet die IU eine Online-Bibliothek an?"
    page = _page(q, "Deine Lehrveranstaltungen finden am Campus statt.")
    assert not check_faq_answer_first(page, {"faq_yes_no_openers": OPENERS}).passed
    plan, report = _plan(q), {}
    loop._faq_swap(page, {"sentences": []}, plan, _pick(), {}, [], {}, report, 1,
                   openers=OPENERS)
    assert plan[0]["id"] == "r1" and "Ja or Nein" in report["faq_swapped"][0]["reason"]


def test_known_good_ja_answer_is_never_swapped():
    q = "Bietet die IU eine Online-Bibliothek an?"
    page = _page(q, "Ja, die IU bietet eine Online-Bibliothek.")
    plan, fails, given, report = _plan(q), {}, {}, {}
    for n in (1, 2, 3):
        loop._faq_swap(page, {"sentences": []}, plan, _pick(), fails, [], given, report, n,
                       openers=OPENERS)
    assert plan[0]["id"] == "q1" and not report.get("faq_swapped")


def test_writer_answer_not_backed_gets_one_retry():
    q = "Wie lernst Du im Dualen Studium?"
    page = _page(q, "Du lernst in kleinen Gruppen.")
    plan, fails, report = _plan(q), {}, {}
    bad = {"sentences": [{"id": "s1", "verdict": "partly"}]}
    loop._faq_swap(page, bad, plan, _pick(), fails, [], {}, report, 1, openers=OPENERS)
    assert plan[0]["id"] == "q1" and fails == {"q1": 1}
    loop._faq_swap(page, bad, plan, _pick(), fails, [], {}, report, 2, openers=OPENERS)
    assert plan[0]["id"] == "r1"


def test_left_out_question_is_an_faq_gap_and_out_at_once():
    q = "Gibt es einen NC an der IU?"
    page = {"sections": [{"key": "faq", "faq": [], "sentences": []}]}
    plan, report = _plan(q), {}
    loop._faq_swap(page, {"sentences": []}, plan, _pick(), {}, ["q1"], {}, report, 1,
                   openers=OPENERS)
    assert plan[0]["id"] == "r1"
    assert report["faq_gaps"][0]["question"] == q


def test_plant_reserve_no_fact_can_answer_is_never_swapped_in():
    q = "Gibt es einen NC an der IU?"
    page = {"sections": [{"key": "faq", "faq": [], "sentences": []}]}
    pick = {"skipped": [{"id": "r0", "question": "Gibt es einen Zulassungstest?", "topic": "t",
                         "seen": 1, "fact_ids": ["f1"], "reserve": True},
                        {"id": "r1", "question": "Wie lernst Du im Dualen Studium?", "topic": "t",
                         "seen": 1, "fact_ids": ["f3"], "reserve": True}]}
    plan = _plan(q)
    loop._faq_swap(page, {"sentences": []}, plan, pick, {}, ["q1"], {}, {}, 1,
                   openers=OPENERS, facts_by_id=FACTS)
    assert plan[0]["id"] == "r1"                 # the yes/no reserve was skipped


def test_no_answerable_reserve_drops_the_question():
    q = "Gibt es einen NC an der IU?"
    page = {"sections": [{"key": "faq", "faq": [], "sentences": []}]}
    plan = _plan(q) + [{"id": "q2", "question": "Wie lernst Du?", "topic": "t", "seen": 1,
                        "fact_ids": ["f3"]}]
    page["sections"][0]["faq"] = [{"question": "Wie lernst Du?", "sentence_ids": ["s9"]}]
    page["sections"][0]["sentences"] = [{"id": "s9", "text": "Du lernst vor Ort.", "type": "fact",
                                         "fact_ids": ["f3"]}]
    loop._faq_swap(page, {"sentences": []}, plan, {"skipped": []}, {}, ["q1"], {}, {}, 1,
                   openers=OPENERS, facts_by_id=FACTS)
    assert [p["id"] for p in plan] == ["q2"]


def test_faq_gate_counts_a_left_out_question_as_a_gap_not_a_miss():
    from pipeline.build.faq import check_faq
    page = {"faq_plan": [{"id": "q1", "question": "Gibt es einen NC an der IU?", "fact_ids": ["f1"]}],
            "faq_left_out": ["q1"], "sections": [{"key": "faq", "faq": [], "sentences": []}]}
    r = check_faq(page)
    assert r.passed and r.input["gaps"] == ["Gibt es einen NC an der IU?"]


def test_plant_faq_gate_still_fails_a_question_dropped_without_reason():
    from pipeline.build.faq import check_faq
    page = {"faq_plan": [{"id": "q1", "question": "Wie lernst Du?", "fact_ids": ["f3"]}],
            "sections": [{"key": "faq", "faq": [], "sentences": []}]}
    assert not check_faq(page).passed


def test_known_good_quote_in_quotation_marks_is_a_sentence():
    facts = {"f9": {"id": "f9", "quote": "»Praxisnah« lernst Du in kleinen Gruppen vor Ort."}}
    p = {"question": "Wie lernst Du?", "fact_ids": ["f9"]}
    assert code_answer(p, facts, OPENERS)

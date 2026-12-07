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


def test_plant_yes_no_answer_without_ja_nein_twice_is_swapped():
    q = "Bietet die IU eine Online-Bibliothek an?"
    page = _page(q, "Deine Lehrveranstaltungen finden am Campus statt.")
    assert not check_faq_answer_first(page, {"faq_yes_no_openers": OPENERS}).passed
    plan, fails, given, report = _plan(q), {}, {}, {}
    for n in (1, 2):
        loop._faq_swap(page, {"sentences": []}, plan, _pick(), fails, [], given, report, n,
                       openers=OPENERS)
    assert plan[0]["id"] == "r1"
    assert report["faq_swapped"][0]["reason"].startswith("its answer")


def test_known_good_ja_answer_is_never_swapped():
    q = "Bietet die IU eine Online-Bibliothek an?"
    page = _page(q, "Ja, die IU bietet eine Online-Bibliothek.")
    plan, fails, given, report = _plan(q), {}, {}, {}
    for n in (1, 2, 3):
        loop._faq_swap(page, {"sentences": []}, plan, _pick(), fails, [], given, report, n,
                       openers=OPENERS)
    assert plan[0]["id"] == "q1" and not report.get("faq_swapped")


def test_one_round_with_both_failures_counts_once():
    q = "Bietet die IU eine Online-Bibliothek an?"
    page = _page(q, "Deine Lehrveranstaltungen finden am Campus statt.")
    plan, fails = _plan(q), {}
    loop._faq_swap(page, {"sentences": [{"id": "s1", "verdict": "partly"}]}, plan, _pick(), fails,
                   [], {}, {}, 1, openers=OPENERS)
    assert fails == {"q1": 1}


def test_left_out_yes_no_question_gets_one_more_try_then_swapped():
    q = "Gibt es einen NC an der IU?"
    page = {"sections": [{"key": "faq", "faq": [], "sentences": []}]}
    plan, fails, given, report = _plan(q), {}, {}, {}
    loop._faq_swap(page, {"sentences": []}, plan, _pick(), fails, ["q1"], given, report, 1,
                   openers=OPENERS)
    assert plan[0]["id"] == "q1" and not report.get("faq_swapped")       # one more try
    loop._faq_swap(page, {"sentences": []}, plan, _pick(), fails, ["q1"], given, report, 2,
                   openers=OPENERS)
    assert plan[0]["id"] == "r1"


def test_known_good_quote_in_quotation_marks_is_a_sentence():
    facts = {"f9": {"id": "f9", "quote": "»Praxisnah« lernst Du in kleinen Gruppen vor Ort."}}
    p = {"question": "Wie lernst Du?", "fact_ids": ["f9"]}
    assert code_answer(p, facts, OPENERS)

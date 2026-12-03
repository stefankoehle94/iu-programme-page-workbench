"""FAQ on this page, the user's fixes after a screenshot of the Soziale Arbeit page view
(2026-12-03, "Yes, send them"): long lines wrap; "Not on the page · 29" folds (5 rows, then
"Show all"); plain reasons, never raw topic keys like time_per_week or other. The reason texts
below are the real ones from pipeline.build.faq.pick / pipeline.questions."""
from app import faq_view

TOPICS = {"lifestyle": "Passt das Studium in mein Leben?", "money": "Kosten",
          "time_per_week": "Zeitaufwand", "admission": "Zulassung und Start"}
P = lambda t: faq_view.plain_reason(t, TOPICS)  # noqa: E731


def test_real_reasons_in_plain_words():
    assert P("gap: no fact field answers this question") == "No checked fact answers this yet"
    assert P("over the limit of 8 questions (asked 1×)") == "Left off: the FAQ shows 8 questions"
    assert P("asked 1×; the most asked question on topic money") == "Most asked about Kosten"
    assert P("asked 4×; the most asked question on topic admission") == "Most asked about Zulassung und Start"
    assert P("lifestyle fit (topic lifestyle): always picked when a fact answers it; asked 2×") == \
        "Fits study into life: always shown when a fact answers it"
    assert P("asked 1×; fills the FAQ once every topic is covered") == "Fills the FAQ once every topic has a question"
    assert P("gap: new: waits for Facts' question research") == "New: the next Rebuild researches it"
    assert P("no matched fact is usable on the page (a gap, rejected or outdated fact)") == \
        "Its fact can't be used on the page (missing, rejected or outdated)"


def test_plant_raw_topic_keys_never_show():
    assert P("asked 1×; the most asked question on topic other") == "Most asked of the other questions"
    for raw in ("asked 1×; the most asked question on topic time_per_week",
                "gap: price not_found: no page states it; duration not researched",
                "something new about topic time_per_week"):
        out = P(raw)
        assert "time_per_week" not in out and "_" not in out and "×" not in out, out


def _plan(n_skipped):
    return {"faq_plan": {"picked": [{"id": "a", "question": "Q?", "why": "asked 1×; the most asked question on topic money"}],
                         "skipped": [{"id": f"s{i}", "question": f"Frage {i}?",
                                      "reason": "over the limit of 8 questions (asked 1×)"} for i in range(n_skipped)]},
            "faq_changes": [{"change": "added", "id": "a", "question": "Q?",
                             "reason": "asked 1×; the most asked question on topic time_per_week"}]}


def test_plant_not_on_the_page_folds_five_then_show_all():
    h = faq_view.plan_html(_plan(29), None, lambda t: t, TOPICS)
    head, _, rest = h.partition("Not on the page · 29")
    assert "<details" in head[-200:], "Not on the page is not folded"
    shown, _, more = rest.partition("Show all 29")
    assert shown.count("<li>") == 5 and more.split("</details>")[0].count("<li>") == 24
    assert "Most asked about Kosten" in h and "Zeitaufwand" in h and "time_per_week" not in h


def test_few_skipped_have_no_show_all():
    h = faq_view.plan_html(_plan(3), None, lambda t: t, TOPICS)
    assert "Show all" not in h and h.count("Frage") == 3


def test_plant_long_lines_wrap():
    from app.theme import RULES as CSS
    rule = next(r for r in CSS.split("}") if ".wb-faq-plan" in r and "wrap" in r)
    assert "overflow-wrap:anywhere" in rule.replace(" ", "")


def test_plant_note_in_plain_words():
    h = faq_view.plan_html({"faq_plan": {"picked": [], "skipped": [], "note":
                            "only 4 answerable question(s), fewer than 6: said here, never padded with unanswered ones"}},
                           None, lambda t: t, TOPICS)
    assert "Only 4 questions have a checked answer (the FAQ aims for at least 6); unanswered ones are never added." in h


FIELDS = {"price": "Preis", "duration": "Dauer", "state_recognition": "Staatliche Anerkennung"}


def test_plant_research_failure_is_not_a_plain_gap():
    """Review: a crash must not read like 'no fact answers it'."""
    for raw in ("gap: research failed: Timeout", "gap: price error: research failed: boom"):
        assert faq_view.plain_reason(raw, TOPICS, FIELDS) == "Research failed; the next Rebuild tries again"


def test_per_field_gap_names_the_fields():
    raw = "gap: price not_found: no page states it; state_recognition not researched"
    assert faq_view.plain_reason(raw, TOPICS, FIELDS) == \
        "No checked answer yet for: Preis, Staatliche Anerkennung"


def test_plant_fallback_keeps_ordinary_words_and_odd_labels():
    t = {"job": "Arbeitgeber und Job", "time_per_week": r"Zeit\1aufwand"}
    out = faq_view.plain_reason("no job found for time_per_week", t)
    assert out == r"no job found for Zeit\1aufwand"

"""The user (2026-12-03, via Control): "lets have FAQs under rules and knowldege". A tab "FAQ"
after "Keywords" in Rules & knowledge: a programme picker (programmes with a questions file),
when the questions were researched, the sources used, the questions on the page with their
reason, the ones not on it folded at 5, the changes since the last build, and the rules (topic
order in plain labels, max questions, lifestyle always, forums question-only). Nothing new to
edit; adding a question stays in the chat."""
import json

from app import faq_view
from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: F401

TOPICS = {"admission": "Zulassung und Start", "money": "Kosten", "lifestyle": "Passt das Studium in mein Leben?",
          "job": "Arbeitgeber und Job", "time_per_week": "Zeitaufwand"}
CFG = {"min": 6, "max": 8, "lifestyle_topics": ["lifestyle", "job", "time_per_week"],
       "topic_order": ["admission", "money", "lifestyle", "study_model", "other"]}
QDOC = {"generated_at": "2026-12-03T09:00:00+00:00", "questions": [
    {"id": "q1", "question": "Wer kann studieren?", "sources": [
        {"kind": "iu_faq", "url": "https://www.iu.de/bachelor/x/"},
        {"kind": "forum", "url": "https://www.fernstudi.net/forum/1"}]},
    {"id": "q2", "question": "Neben dem Job?", "sources": [{"kind": "forum", "url": "https://www.fernstudi.net/t/2"},
                                                           {"kind": "user", "url": None}]}]}


def test_sources_name_each_kind_and_site_with_counts():
    h = faq_view.sources_html(QDOC)
    assert "Where the researched questions come from" in h
    assert "IU FAQ pages (www.iu.de): 1 question" in h
    assert "Forums, question text only (www.fernstudi.net): 2 questions" in h
    assert "Added in the chat: 1 question" in h


def test_plant_rules_in_plain_labels_never_raw_keys():
    h = faq_view.rules_html(CFG, TOPICS)
    assert "Zulassung und Start, Kosten, Passt das Studium in mein Leben?, Study model, Other" in h
    assert "At most 8 questions" in h and "forum" in h.lower() and "never their answers" in h
    assert "One question about fitting study into life" in h
    assert "A question about this programme comes before a general one" in h
    assert "rebuilt on every Rebuild" in h and "researched again after" not in h
    assert "Arbeitgeber und Job" in h                    # the lifestyle topics, as labels
    for raw in ("study_model", "time_per_week", "lifestyle_topics", "topic_order"):
        assert raw not in h, raw


def test_no_questions_file_says_so():
    assert "not researched yet" in faq_view.sources_html(None)


def _seed(root):
    q = root / "data/questions"
    q.mkdir(parents=True, exist_ok=True)
    (q / f"{SLUG}.json").write_text(json.dumps(QDOC))
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep.update(faq_plan={"picked": [{"id": "q1", "question": "Wer kann studieren?",
                                     "why": "asked 4×; the most asked question on topic admission"}],
                         "skipped": [{"id": f"s{i}", "question": f"Frage {i}?",
                                      "reason": "over the limit of 8 questions (asked 1×)"} for i in range(7)],
                         "note": None},
               faq_changes=[{"change": "added", "id": "q1", "question": "Wer kann studieren?",
                             "reason": "asked 4×; the most asked question on topic admission"}])
    (page / "report.json").write_text(json.dumps(rep))


def test_plant_faq_tab_after_keywords_shows_the_plan(root):  # noqa: F811
    _seed(root)
    at = _run(screen="rules")
    labels = [t.label for t in at.tabs]
    assert "FAQ" in labels and labels.index("FAQ") == labels.index("Keywords") + 1, labels
    tab = at.tabs[labels.index("FAQ")]
    body = " ".join(h.proto.body for h in tab.get("html"))
    for s in ("Wer kann studieren?", "Most asked about Zulassung und Start", "Show all 7",
              "Not on the page · 7", "Changed since the last build", "Questions researched",
              "www.fernstudi.net", "At most 8 questions"):
        assert s in body, s
    assert [s for s in tab.get("selectbox") if "programme" in s.proto.label.lower()]
    assert not tab.get("button") and not tab.get("text_input")      # nothing new to edit


def test_faq_tab_without_any_questions_file(root):  # noqa: F811
    at = _run(screen="rules")
    labels = [t.label for t in at.tabs]
    tab = at.tabs[labels.index("FAQ")]
    assert "No programme has researched FAQ questions yet" in " ".join(
        x.proto.body for x in tab.get("html")) + " ".join(x.value for x in tab.get("caption"))


def test_plant_html_in_questions_labels_and_urls_is_escaped():
    doc = {"questions": [{"id": "x", "question": "<script>q</script>",
                          "sources": [{"kind": "<b>k</b>", "url": "https://user@ev<il>.de:8080/x"}]}]}
    h = faq_view.sources_html(doc) + faq_view.rules_html({"topic_order": ["a"]}, {"a": "<i>t</i>"})
    assert "<script>" not in h and "<b>k</b>" not in h and "<i>t</i>" not in h and "user@" not in h


def test_later_tabs_still_render_after_the_shift(root):  # noqa: F811
    at = _run(screen="rules")
    labels = [t.label for t in at.tabs]
    assert labels[-1] == "Change log" and labels[labels.index("FAQ") + 1] == "Page blueprint"
    log = at.tabs[labels.index("Change log")]
    assert log.get("info") or log.get("dataframe")

"""FAQ question research (the user, via Control 2026-12-03: "Yes, start it"). Written BEFORE the code.

Questions come from IU's own FAQ (JSON-LD FAQPage and visible question lines on IU pages) and,
once the user approves a host, from robots-allowed forums. A forum is question-only: only the
question, topic, URL and date are kept, and nothing from a forum host may ever become a fact.
Each question gets a topic (config/question_topics.yaml) and the fact fields that answer it;
the live facts of those fields are listed. Unanswered fields go once through research(); still
missing = a gap with the reason. Questions that name another university are dropped.
Fixtures only.
"""
import json
from pathlib import Path

import pytest
import yaml

from pipeline.facts import validate_fact, load_fields
from pipeline.fetch import write_snapshot
from pipeline.questions import (build_questions, fields_for, iu_questions, load_topics,
                                relevant, topic_for)

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-03T10:00:00Z"
HUB = "https://www.iu.de/bachelor/soziale-arbeit/"
FAQ = "https://www.iu.de/fernstudium/faq/"
LD = """<script type="application/ld+json">{"@type": "FAQPage", "mainEntity": [
 {"@type": "Question", "name": "Kann ich das Fernstudium neben einem Vollzeitjob schaffen?",
  "acceptedAnswer": {"@type": "Answer", "text": "Ja, flexibel."}},
 {"@type": "Question", "name": "Was kostet das Studium?",
  "acceptedAnswer": {"@type": "Answer", "text": "Ab 249 Euro."}}]}</script>"""


def _page(body, head=""):
    return f"<html><head>{head}</head><body>{body}</body></html>"


def _sources(tmp_path):
    write_snapshot(tmp_path, HUB, _page("<h2>Wie lange dauert das Studium?</h2>"
                                        "<p>Das Studium ist toll.</p>", LD), NOW, 1,
                   {"programme": "soziale-arbeit", "role": "hub"})
    write_snapshot(tmp_path, FAQ, _page("<h3>Wie laufen die Prüfungen ab?</h3>"
                                        "<h3>Wann kann ich mit Kind studieren?</h3>"), NOW, 1,
                   {"role": "iu_wide", "question": "general"})
    write_snapshot(tmp_path, "https://www.iu.de/bachelor/psychologie/",
                   _page("<h2>Was lerne ich in Psychologie?</h2>"), NOW, 1,
                   {"programme": "psychologie", "role": "hub"})
    return tmp_path


# ---------------- topics and fields ----------------

@pytest.mark.parametrize("q,topic", [
    ("Kann ich das Fernstudium neben einem Vollzeitjob schaffen?", "lifestyle"),
    ("Wann kann ich mit Kind studieren?", "family"),
    ("Wie viele Stunden pro Woche muss ich lernen?", "time_per_week"),
    ("Was kostet das Studium?", "money"),
    ("Wie laufen die Prüfungen ab?", "exams"),
    ("Kann ich ohne Abitur studieren?", "admission"),
    ("Welche Jobs kann ich nach dem Studium machen?", "career"),
    ("Was lerne ich im Studium?", "content"),
    ("Zahlt mein Arbeitgeber das Studium?", "job"),
    ("Wie ist das Wetter in Erfurt?", "other"),
])
def test_topic_by_rule(q, topic):
    assert topic_for(q, load_topics()) == topic


@pytest.mark.parametrize("q,topic,field", [            # real questions from iu.de, 2026-12-03
    ("Gibt es Studiengebühren? Wer zahlt diese?", "money", "price"),
    ("Gibt es eine Anwesenheitspflicht?", "lifestyle", "learning_method"),
    ("Wer kann an der IU studieren?", "admission", "admission_abitur"),
    ('Gilt die Urkunde "staatl. Anerkannte:r Sozialarbeiter:in und Sozialpädagog:in" bundesweit?',
     "career", "professional_recognition"),
    ("In welcher Stadt kann ich Soziale Arbeit studieren?", "lifestyle", "study_models"),
])
def test_real_questions_get_topic_and_field(q, topic, field):
    cfg = load_topics()
    t = topic_for(q, cfg)
    assert t == topic and field in fields_for(q, t, cfg)


def test_page_prompts_are_not_questions(tmp_path):
    s = _sources(tmp_path)
    write_snapshot(s, "https://www.iu.de/bachelor/soziale-arbeit/fernstudium/",
                   _page("<h2>Du hast noch offene Fragen?</h2><h2>Wie möchtest Du studieren?</h2>"),
                   NOW, 1, {"programme": "soziale-arbeit", "role": "model", "model": "fernstudium"})
    doc = build_questions("soziale-arbeit", s, {"facts": []}, research=None,
                          programme_name="Soziale Arbeit", now=NOW)
    texts = {q["question"] for q in doc["questions"]}
    assert "Du hast noch offene Fragen?" not in texts and "Wie möchtest Du studieren?" not in texts


def test_fields_from_words_then_topic_default():
    cfg = load_topics()
    assert "price" in fields_for("Was kostet das Studium?", "money", cfg)
    assert "exam_format" in fields_for("Wie laufen die Prüfungen ab?", "exams", cfg)
    assert fields_for("Wie ist das Wetter in Erfurt?", "other", cfg) == []


def test_topics_config_uses_only_known_fields():
    keys = {f["key"] for f in load_fields()}
    cfg = load_topics()
    used = {f for t in cfg["topics"] for f in t.get("fields", [])} | set(cfg["field_words"])
    assert used and used <= keys


# ---------------- collecting IU's own questions ----------------

def test_iu_questions_from_json_ld_and_question_lines(tmp_path):
    qs = iu_questions("soziale-arbeit", _sources(tmp_path))
    texts = {q["question"] for q in qs}
    assert "Kann ich das Fernstudium neben einem Vollzeitjob schaffen?" in texts   # JSON-LD
    assert "Wie lange dauert das Studium?" in texts                               # own hub
    assert "Wie laufen die Prüfungen ab?" in texts                                # IU-wide FAQ
    assert "Was lerne ich in Psychologie?" not in texts                           # other programme
    assert all(set(q) == {"question", "kind", "url", "retrieved_at"} for q in qs)
    assert not any("249" in json.dumps(q) for q in qs)                            # no answers kept


def test_other_university_questions_are_dropped():
    assert relevant("Lohnt sich ein Fernstudium Soziale Arbeit mit 47?", "Soziale Arbeit")
    assert not relevant("AKAD oder Apollon Hochschule – welche ist besser?", "Soziale Arbeit")
    assert relevant("Wie ist das Fernstudium an der IU Internationale Hochschule?", "Soziale Arbeit")


# ---------------- matching to facts, research, gaps ----------------

def _facts(*fields):
    return {"facts": [{"id": f"f_{k}", "field": k, "status": "auto_accepted"} for k in fields]}


def test_build_marks_answerable_and_gaps_after_research(tmp_path):
    calls = []

    def research(slug, fields):
        calls.append(sorted(fields))
        return {k: ({"status": "found", "fact_ids": ["f_new"]} if k == "exam_format" else
                    {"status": "not_found", "reason": "allowed sources checked"}) for k in fields}

    doc = build_questions("soziale-arbeit", _sources(tmp_path), _facts("price"),
                          research=research, programme_name="Soziale Arbeit", now=NOW)
    by_q = {q["question"]: q for q in doc["questions"]}
    money = by_q["Was kostet das Studium?"]
    assert money["status"] == "answerable" and money["fact_ids"] == ["f_price"]
    exams = by_q["Wie laufen die Prüfungen ab?"]
    assert exams["status"] == "answerable" and exams["fact_ids"] == ["f_new"]   # after research
    other = [q for q in doc["questions"] if q["status"] == "gap"]
    assert other and all(q["gap_reason"] for q in other)
    assert len(calls) == 1                                       # one research call per run
    assert doc["topics"]["money"] >= 1 and doc["slug"] == "soziale-arbeit"
    for q in doc["questions"]:
        assert q["id"].startswith("q_") and q["seen"] == len(q["sources"]) >= 1


def test_same_question_from_two_pages_is_one_entry(tmp_path):
    s = _sources(tmp_path)
    write_snapshot(s, "https://www.iu.de/bachelor/soziale-arbeit/fernstudium/",
                   _page("<h2>Was kostet das Studium?</h2>"), NOW, 1,
                   {"programme": "soziale-arbeit", "role": "model", "model": "fernstudium"})
    doc = build_questions("soziale-arbeit", s, _facts("price"),
                          research=lambda slug, f: {k: {"status": "not_found", "reason": "x"}
                                                    for k in f},
                          programme_name="Soziale Arbeit", now=NOW)
    money = [q for q in doc["questions"] if q["question"] == "Was kostet das Studium?"]
    assert len(money) == 1 and money[0]["seen"] == 2


# ---------------- planted: a forum is never a fact source ----------------

def test_planted_forum_statement_as_fact_is_rejected(tmp_path):
    cfg = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["forum.example"]}},
           "independent_fields": {"forum.example": ["career_fields"]},
           "question_only_hosts": ["forum.example"],
           "publishers": {"forum.example": {"publisher": "Forum", "licence": "x"}}}
    sid = write_snapshot(tmp_path, "https://forum.example/frage/1",
                         _page("<p>Mit Soziale Arbeit wirst du Sozialarbeiter im Jugendamt.</p>"),
                         NOW, 2, {"role": "independent"}).name
    raw = {"field": "career_fields", "value": "Sozialarbeiter im Jugendamt",
           "quote": "Mit Soziale Arbeit wirst du Sozialarbeiter im Jugendamt.", "source_id": sid}
    fact, problems = validate_fact(raw, load_fields(), tmp_path, cfg, programme="x")
    assert fact is None and any("question-only" in p for p in problems)
    # switch-off proof: without the question-only entry the same statement would pass
    off = {k: v for k, v in cfg.items() if k != "question_only_hosts"}
    fact, problems = validate_fact(raw, load_fields(), tmp_path, off, programme="x")
    assert fact is not None, problems


def test_repo_question_only_hosts_prove_nothing():
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    for host in cfg.get("question_only_hosts") or []:
        assert not (cfg.get("independent_fields") or {}).get(host), host
        assert host not in (cfg["tiers"][1].get("domains") or [])

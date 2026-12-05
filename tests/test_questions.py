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
        assert q["scope"] == "programme"                     # IU's own questions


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


# ---------------- forum host (the user approved www.fernstudi.net, question-only, 2026-12-03) ----
# ---------------- and Build pages' hooks (agreed 2026-12-03) ----------------
import hashlib  # noqa: E402

import httpx  # noqa: E402

from pipeline.facts import fields_for_source  # noqa: E402
from pipeline.questions import forum_questions, question_id, research_questions  # noqa: E402

FORUM = "https://www.fernstudi.net/hilfe"
FORUM_HTML = _page("".join(f'<a href="https://www.fernstudi.net/hilfe/{i}">{t}</a>' for i, t in enumerate([
    "Soziale Arbeit im Fernstudium mit 47: Lohnt sich das und was kann angerechnet werden?",
    "Kann ich ein Fernstudium pausieren (Urlaubssemester/Beurlaubung)?",
    "AKAD oder Apollon Hochschule – welche Fernhochschule ist besser für Psychologie?",
    "Wie bereitet man sich am besten auf die Heilpraktikerprüfung vor?",
])) + "<p>Antwort: Ja, das geht immer.</p>")


def test_real_sources_config_lists_the_approved_forum_only():
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    assert cfg["question_only_hosts"] == ["www.fernstudi.net"]
    assert "www.fernstudi.net" not in (cfg.get("independent_fields") or {})
    src = load_topics()["question_sources"]
    assert all(u.startswith("https://www.fernstudi.net/hilfe") for s in src for u in s["urls"])


def test_forum_questions_keep_programme_and_general_study_questions(tmp_path):
    write_snapshot(tmp_path, FORUM, FORUM_HTML, NOW, "questions",
                   {"role": "questions", "for_programme": None})
    qs = {q["question"] for q in forum_questions("soziale-arbeit", tmp_path, "Soziale Arbeit")}
    assert "Soziale Arbeit im Fernstudium mit 47: Lohnt sich das und was kann angerechnet werden?" in qs
    assert "Kann ich ein Fernstudium pausieren (Urlaubssemester/Beurlaubung)?" in qs
    assert not any("Apollon" in q for q in qs)                    # another provider
    assert not any("Heilpraktiker" in q for q in qs)              # not about studying


def test_forum_page_is_never_given_to_an_extractor():
    meta = {"role": "questions", "url": FORUM}
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    assert fields_for_source(meta, load_fields(), cfg) == []


def test_question_id_matches_build_pages_formula():
    t = "  Was kostet   das Studium? "
    assert question_id(t) == "q_" + hashlib.sha256(" ".join(t.split()).lower().encode()
                                                   ).hexdigest()[:12]


def _fake_fetch(pages):
    def handler(req):
        url = str(req.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text=pages.get(url.split("?")[0], "<html></html>"))
    return httpx.MockTransport(handler)


# the writer model's recorded answers for this test's forum questions (copied from a real
# run; audit 2026-12-05: tests never read the live data/cache/llm). A question without a
# recorded answer fails loudly instead of calling the model.
FIXTURE_LLM_CACHE = Path(__file__).parent / "fixtures" / "questions_llm_cache"


def _no_model(**kw):
    raise AssertionError("no recorded answer in tests/fixtures/questions_llm_cache for this call")


def _rq(root, transport, now, research=None):
    from pipeline.llm import cached_runner
    return research_questions("soziale-arbeit", root=root, transport=transport, now=now,
                              research=research or (lambda s, f: {k: {"status": "not_found",
                                                                       "reason": "x"} for k in f}),
                              programme_name="Soziale Arbeit",
                              generalise_runner=cached_runner(_no_model, FIXTURE_LLM_CACHE))


def test_research_questions_fetches_forum_keeps_user_questions_and_logs_changes(tmp_path):
    root = tmp_path
    _sources(root / "data" / "sources")
    (root / "data" / "facts").mkdir(parents=True)
    (root / "data" / "facts" / "soziale-arbeit.json").write_text(json.dumps(_facts("price")))
    qdir = root / "data" / "questions"
    qdir.mkdir(parents=True)
    user_q = "Kann ich im Fernstudium Soziale Arbeit Prüfungen online schreiben?"
    (qdir / "soziale-arbeit.json").write_text(json.dumps({"slug": "soziale-arbeit",
        "generated_at": "2026-11-01T00:00:00Z", "topics": {}, "questions": [
            {"id": question_id(user_q), "question": user_q, "topic": "other",
             "sources": [{"kind": "user", "url": None, "retrieved_at": "2026-11-02T00:00:00Z"}],
             "seen": 1, "first_seen": "2026-11-02T00:00:00Z", "fields": [], "fact_ids": [],
             "status": "gap", "gap_reason": "new: waits for Facts' question research"},
            {"id": "q_old", "question": "Eine alte Frage?", "topic": "other",
             "sources": [{"kind": "iu_faq", "url": "https://www.iu.de/x", "retrieved_at": "x"}],
             "seen": 1, "first_seen": "2026-10-01T00:00:00Z", "fields": [], "fact_ids": [],
             "status": "gap", "gap_reason": "x"}]}))
    doc = _rq(root, _fake_fetch({FORUM: FORUM_HTML}), "2026-12-03T10:00:00Z")
    by = {q["question"]: q for q in doc["questions"]}
    u = by[user_q]                                      # kept and now filled in
    assert u["sources"][0]["kind"] == "user" and u["topic"] == "exams"
    assert "exam_format" in u["fields"] and u["first_seen"] == "2026-11-02T00:00:00Z"
    assert "Kann ich ein Fernstudium pausieren (Urlaubssemester/Beurlaubung)?" in by
    assert by["Was kostet das Studium?"]["first_seen"] == "2026-12-03T10:00:00Z"
    assert all(q["id"] == question_id(q["question"]) for q in doc["questions"])
    assert "Eine alte Frage?" not in by
    log = [json.loads(ln) for ln in (qdir / "soziale-arbeit.changes.jsonl").read_text().splitlines()]
    assert {(c["change"], c["by"]) for c in log} == {("added", "research"), ("removed", "research")}
    assert any(c["question"] == "Eine alte Frage?" and c["change"] == "removed" for c in log)
    assert not any(c["id"] == question_id(user_q) for c in log)          # the user's stays
    saved = json.loads((qdir / "soziale-arbeit.json").read_text())
    assert saved["generated_at"] == "2026-12-03T10:00:00Z"
    assert "Antwort" not in json.dumps(saved)                             # no answer text kept


def test_planted_fact_from_the_forum_snapshot_is_rejected(tmp_path):
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    sid = write_snapshot(tmp_path, FORUM, FORUM_HTML, NOW, "questions",
                         {"role": "questions", "for_programme": None}).name
    raw = {"field": "trial_month", "value": "Ja, das geht immer",
           "quote": "Antwort: Ja, das geht immer.", "source_id": sid}
    fact, problems = validate_fact(raw, load_fields(), tmp_path, cfg, programme="soziale-arbeit")
    assert fact is None and any("question-only" in p for p in problems)


@pytest.mark.parametrize("q,not_topic", [("Wie werde ich Kindergärtner?", "family"),
                                         ("Was lerne ich in Betriebswirtschaftslehre?", "job"),
                                         ("Ist Kindheitspädagogik schwer?", "family")])
def test_planted_substring_traps(q, not_topic):
    assert topic_for(q, load_topics()) != not_topic


def test_naming_iu_does_not_excuse_another_provider():
    assert not relevant("IU oder Euro-FH Hochschule – welche ist besser?", "Soziale Arbeit")
    assert relevant("Wie gut ist die IU Internationale Hochschule für Soziale Arbeit?", "Soziale Arbeit")


@pytest.mark.parametrize("q,keep", [                      # real fernstudi.net titles, 2026-12-03
    ("Was bedeutet berufsbegleitendes Studium?", True),
    ("Wie sind die Erfahrungen mit Online-Prüfungen im Fernstudium?", True),
    ("Kann ich ein Fernstudium pausieren (Urlaubssemester/Beurlaubung)?", True),
    ("Welche Berufsperspektiven habe ich mit einem Bachelor in Sozialwissenschaften in Österreich?", False),
    ("Wie hoch ist der Anteil wirtschaftlicher und juristischer Fächer im Sozialmanagement-Studium?", False),
    ("Bietet die HFH wirklich einen Master in Berufspädagogik an?", False),
    ("MBA-Fernstudium mit 90 ECTS: Kann ich mir bis zu 30 ECTS aus Berufserfahrung anrechnen lassen?", False),
    ("Fernstudium Psychologie: Gibt es Anbieter mit echten Vorlesungen?", False),
    ("Soziale Arbeit im Fernstudium mit 47: Lohnt sich das und was kann angerechnet werden?", True),
    ("Mit 47: Macht ein Fernstudium in Sozialmanagement an der IU noch Sinn?", False),
    ("Wie kann ich Bauingenieurwesen berufsbegleitend ohne Matura/Abitur studieren?", False),
    ("Präsenzpflicht im Master an der FernUni Hagen – was ist verpflichtend?", False),
    ("Welche Fernhochschule ist für den Bachelor Soziale Arbeit am flexibelsten?", False),
    ("Wie hoch ist der Zeitaufwand im Fernstudium Soziale Arbeit (an der SRH)?", False),
    ("IU-Fernstudium: Welche Webcam empfiehlt sich für die Online-Prüfung?", True),
    ("Warum kann ich den Bachelor Kulturwissenschaften im Bewerbungsportal nicht auswählen?", False),
    ("Onlinestudium Technik aus dem Ausland: Welche Studiengänge gibt es?", False),
    ("Kann ich als Luxemburgerin das Abitur online per Fernstudium nachholen?", False),
    ("Studium ohne Abitur: Muss meine Berufsausbildung zum Studiengang passen?", True),
    ("Mediengestaltung Fernstudium oder Weiterbildung – was passt besser zu mir?", False),
    ("Was bedeutet berufsbegleitendes Studium?", True),
])
def test_forum_filter_on_real_titles(q, keep):
    from pipeline.questions import about_programme
    cfg = load_topics()
    assert (relevant(q, "Soziale Arbeit", cfg) and about_programme(q, "Soziale Arbeit", cfg)) is keep


def test_general_question_naming_another_programme_is_not_general():
    from pipeline.questions import about_programme
    q = "Psychologie im Fernstudium mit 47: Lohnt sich das?"
    assert not about_programme(q, "Soziale Arbeit", load_topics())


# ---------------- FAQ fixes (the user: "Yes, send them", 2026-12-03, via Control) ----------------
from pipeline.questions import check_general, generalise  # noqa: E402


@pytest.mark.parametrize("q", ["Wie lange dauert das Soziale Arbeit Studium?",
                               "Wie lange dauert das Psychologie Studium?",
                               "Kann ich Soziale Arbeit online studieren?",
                               "Kann ich Betriebswirtschaftslehre online studieren?",
                               "Wie lange studiert man Wirtschaftspsychologie?"])
def test_planted_duration_and_online_questions_are_study_model(q):
    cfg = load_topics()
    t = topic_for(q, cfg)
    assert t == "study_model"
    assert set(fields_for(q, t, cfg)) & {"duration", "study_models", "learning_method"}


def test_time_per_week_stays_hours_per_week():
    assert topic_for("Wie viele Stunden pro Woche muss ich lernen?", load_topics()) == "time_per_week"


ORIG = "Soziale Arbeit im Fernstudium mit 47: Lohnt sich das und was kann angerechnet werden?"


def test_check_general_keeps_plain_rewordings():
    ok, bad = check_general(ORIG, ["Lohnt sich ein Fernstudium Soziale Arbeit?",
                                   "Was kann angerechnet werden?"])
    assert ok == ["Lohnt sich ein Fernstudium Soziale Arbeit?", "Was kann angerechnet werden?"]
    assert bad == []


@pytest.mark.parametrize("general,why", [
    ("Kann ich Soziale Arbeit auch mit über 40 im Fernstudium studieren?", "number"),   # new number
    ("Ist Soziale Arbeit ein sicherer Job mit gutem Gehalt?", "word"),               # adds a claim
    ("Das Fernstudium Soziale Arbeit lohnt sich.", "question"),                      # a statement
    ("Lohnt sich das? Was kann angerechnet werden?", "one question"),                # not split
])
def test_planted_general_forms_that_add_or_assert_are_rejected(general, why):
    ok, bad = check_general(ORIG, [general])
    assert ok == [] and bad and why in bad[0]


def test_generalise_calls_the_writer_model_once_and_checks_it():
    calls = []

    def runner(*, system, user, schema, model):
        calls.append(model)
        return {"general": ["Lohnt sich ein Fernstudium Soziale Arbeit?",
                            "Was kann angerechnet werden?",
                            "Ist ein Fernstudium mit 47 sinnvoll?"]}       # last one fails
    forms, problems = generalise(ORIG, runner, model="m")
    assert calls == ["m"]
    assert forms == ["Lohnt sich ein Fernstudium Soziale Arbeit?", "Was kann angerechnet werden?"]
    assert problems and "sinnvoll" in problems[0]


def test_forum_questions_get_general_forms_and_keep_the_original(tmp_path):
    write_snapshot(tmp_path, FORUM, FORUM_HTML, NOW, "questions",
                   {"role": "questions", "for_programme": None})
    seen = []

    def runner(*, system, user, schema, model):
        seen.append(user)
        if "mit 47" in user:
            return {"general": ["Lohnt sich ein Fernstudium Soziale Arbeit?",
                                "Was kann angerechnet werden?"]}
        return {"general": [user.strip().splitlines()[-1]]}

    doc = build_questions("soziale-arbeit", tmp_path, _facts("duration"), research=None,
                          programme_name="Soziale Arbeit", now=NOW, generalise_runner=runner,
                          model="m")
    q = next(q for q in doc["questions"] if q["question"] == ORIG)
    assert q["sources"][0]["url"] == FORUM and q["question"] == ORIG       # the record stays
    assert [g["question"] for g in q["general"]] == ["Lohnt sich ein Fernstudium Soziale Arbeit?",
                                                     "Was kann angerechnet werden?"]
    assert all({"question", "topic", "fields", "fact_ids", "status"} <= set(g) for g in q["general"])
    assert len(seen) == len([x for x in doc["questions"] if x["sources"][0]["kind"] == "forum"])


def test_iu_questions_need_no_model_and_are_their_own_general_form(tmp_path):
    def runner(**kw):
        raise AssertionError("no model call for IU's own questions")
    doc = build_questions("soziale-arbeit", _sources(tmp_path), _facts("price"), research=None,
                          programme_name="Soziale Arbeit", now=NOW, generalise_runner=runner,
                          model="m")
    q = next(q for q in doc["questions"] if q["question"] == "Was kostet das Studium?")
    assert [g["question"] for g in q["general"]] == ["Was kostet das Studium?"]
    assert q["general"][0]["fact_ids"] == ["f_price"]



def test_planted_short_word_inside_a_new_word_is_rejected():
    ok, bad = check_general(ORIG, ["Ist Soziale Arbeit im Fernstudium simpel?"])   # "im" in "simpel"
    assert ok == [] and "simpel" in bad[0]


def test_same_word_start_still_counts():
    ok, _ = check_general(ORIG, ["Was kann bei Sozialer Arbeit im Fernstudium angerechnet werden?"])
    assert ok


@pytest.mark.parametrize("answer", [None, {}, {"general": []}])
def test_planted_empty_model_answer_is_visible(answer):
    forms, problems = generalise(ORIG, lambda **kw: answer, model="m")
    assert forms == [] and problems == ["writer model returned no question"]


def test_planted_model_error_and_missing_model_are_visible(tmp_path):
    write_snapshot(tmp_path, FORUM, FORUM_HTML, NOW, "questions",
                   {"role": "questions", "for_programme": None})

    def boom(**kw):
        raise RuntimeError("Claude Code: overloaded")
    for runner, model, why in ((boom, "m", "writer model failed"),
                               (lambda **kw: {"general": ["x?"]}, None, "no writer model")):
        doc = build_questions("soziale-arbeit", tmp_path, {"facts": []}, research=None,
                              programme_name="Soziale Arbeit", now=NOW,
                              generalise_runner=runner, model=model)
        forum = [q for q in doc["questions"] if q["sources"][0]["kind"] == "forum"]
        assert forum and all(q["general"] == [] and why in q["general_problems"][0] for q in forum)

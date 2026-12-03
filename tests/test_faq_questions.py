"""Better FAQ (the user via Control, 2026-12-03: "research the existing ones and scrape forums
to understand what are questions ppl have also about lifestyle … continuously updating based
on users feedback").
Facts writes data/questions/<slug>.json (shape agreed 2026-12-03). The build:
1. picks 6–8 questions: answerable only, a lifestyle-fit question always when one is answerable,
   then by how often they were asked, spread over topics; every pick and skip has a reason;
2. answers only from the question's matched facts (a question without a fact never shows);
3. check faq_questions (row "faq", group Structure & next step): a picked question missing
   or an answer without its matched fact fails; no questions file = not run, never a pass;
4. keeps updating: a question the user adds in the chat goes into the file, the file is
   researched again after 30 days, every FAQ change is logged with its reason."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from pipeline.build import faq

CFG = {"min": 6, "max": 8, "lifestyle_topics": ["lifestyle", "job", "family", "time_per_week"],
       "refresh_days": 30}


def q(n, topic, seen=1, facts=("f_1",), status="answerable", gap=None):
    return {"id": f"q_{n}", "question": f"Frage {n}?", "topic": topic,
            "sources": [{"kind": "iu_faq", "url": f"https://www.iu.de/faq#{n}",
                         "retrieved_at": "2026-12-03T00:00:00Z"}],
            "seen": seen, "fields": ["duration"], "fact_ids": list(facts),
            "status": status, "gap_reason": gap}


def doc(*questions):
    return {"slug": "p", "generated_at": "2026-12-03T00:00:00Z", "questions": list(questions)}


USABLE = {"f_1", "f_2"}


# ---------- 1. pick ----------

def test_lifestyle_fit_is_always_picked_even_when_asked_least():
    d = doc(*[q(i, "money", seen=9) for i in range(10)], q(99, "job", seen=1))
    out = faq.pick(d, USABLE, CFG)
    ids = [p["id"] for p in out["picked"]]
    assert "q_99" in ids and len(ids) == 8
    assert "lifestyle" in next(p for p in out["picked"] if p["id"] == "q_99")["why"]


def test_only_answerable_questions_with_a_usable_fact_are_picked():
    d = doc(q(1, "money", seen=5), q(2, "exams", seen=9, status="gap", gap="not_found: no source"),
            q(3, "career", seen=8, facts=("f_stale",)), q(4, "admission", seen=1, facts=()))
    out = faq.pick(d, USABLE, CFG)
    assert [p["id"] for p in out["picked"]] == ["q_1"]
    why = {s["id"]: s["reason"] for s in out["skipped"]}
    assert "not_found" in why["q_2"] and "no matched fact" in why["q_3"] and "no matched fact" in why["q_4"]
    assert "only 1" in out["note"]                         # fewer than min is said, never padded


def test_picked_facts_are_only_the_usable_matched_ones():
    out = faq.pick(doc(q(1, "money", facts=("f_1", "f_stale"))), USABLE, CFG)
    assert out["picked"][0]["fact_ids"] == ["f_1"]


def test_topics_are_spread_before_a_topic_gets_its_second_question():
    d = doc(q(1, "money", 9), q(2, "money", 8), q(3, "money", 7), q(4, "exams", 2), q(5, "career", 1))
    ids = [p["id"] for p in faq.pick(d, USABLE, {**CFG, "max": 3})["picked"]]
    assert ids == ["q_1", "q_4", "q_5"]
    skipped = faq.pick(d, USABLE, {**CFG, "max": 3})["skipped"]
    assert all("limit of 3" in s["reason"] for s in skipped)


def test_no_questions_file_picks_nothing():
    assert faq.pick(None, USABLE, CFG) == {"picked": [], "skipped": [],
                                           "note": "no questions file yet (Facts' question research)"}


# ---------- 2. answers only from the matched facts ----------

def _page(items, plan):
    sents, faq_items, n = [], [], 0
    for question, fact_ids in items:
        n += 1
        sents.append({"id": f"s{n}", "text": "Ja.", "type": "fact", "fact_ids": list(fact_ids)})
        faq_items.append({"question": question, "sentence_ids": [f"s{n}"]})
    return {"sections": [{"key": "faq", "sentences": sents, "faq": faq_items}], "faq_plan": plan}


PLAN = [{"id": "q_1", "question": "Frage 1?", "fact_ids": ["f_1"]},
        {"id": "q_2", "question": "Frage 2?", "fact_ids": ["f_2"]}]


def test_faq_items_drop_an_answer_citing_an_unmatched_fact():
    from pipeline.build.loop import _faq_items
    out = {"faq": [{"question": "Frage 1?", "sentences": [{"text": "Ja.", "type": "fact", "fact_ids": ["f_2"]}]},
                   {"question": "Frage 2?", "sentences": [{"text": "Ja.", "type": "fact", "fact_ids": ["f_2"]}]}]}
    kept, dropped = _faq_items(out, None, PLAN)
    assert [k["question"] for k in kept] == ["Frage 2?"]
    assert "matched to this question" in dropped[0]["reason"]


# ---------- 3. the check ----------

def test_check_passes_when_every_picked_question_is_answered_from_its_facts():
    r = faq.check_faq(_page([("Frage 1?", ["f_1"]), ("Frage 2?", ["f_2"])], PLAN))
    assert r.status == "pass" and r.name == "faq_questions"


def test_plant_missing_frequent_question_fails():
    r = faq.check_faq(_page([("Frage 1?", ["f_1"])], PLAN))
    assert r.status == "fail" and any("Frage 2?" in i for i in r.issues)


def test_plant_answer_without_its_fact_fails():
    r = faq.check_faq(_page([("Frage 1?", ["f_1"]), ("Frage 2?", [])], PLAN))
    assert r.status == "fail" and any("Frage 2?" in i for i in r.issues)


def test_no_questions_file_is_not_run_never_pass():
    page = _page([], None)
    page.pop("faq_plan")
    assert faq.check_faq(page).status == "not_run"
    assert faq.check_faq(_page([], [])).status == "not_run"     # nothing answerable: not a pass


def test_the_check_runs_in_the_gates_when_the_page_has_a_plan():
    from pipeline.build import gates
    names = [c.name for c in gates.run_gates(_page([("Frage 1?", ["f_1"])], PLAN), "<p>x</p>",
                                             {}, set(), {}, {})]
    assert "faq_questions" in names


def test_without_a_plan_the_faq_row_is_not_run_never_pass():
    from pipeline.build import evals
    from tests.evals.check_cases import good
    from tests.planted_errors.build import fixtures as fx
    inp = good()
    inp["page"] = {k: v for k, v in inp["page"].items() if k != "faq_plan"}
    assert evals.row_statuses(inp, fx.real_build_cfg())["faq"] == "not_run"


# ---------- 4. keeps updating ----------

def test_user_question_goes_into_the_file_once_and_is_logged(tmp_path):
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    e = faq.add_user_question("p", "  Geht das  neben dem Job? ", root=tmp_path, now=now)
    again = faq.add_user_question("p", "geht das neben dem job?", root=tmp_path, now=now)
    d = json.loads((tmp_path / "data/questions/p.json").read_text(encoding="utf-8"))
    assert e["added"] is True and again["added"] is False and len(d["questions"]) == 1
    item = d["questions"][0]
    assert item["question"] == "Geht das neben dem Job?" and item["status"] == "gap"
    assert item["sources"][0]["kind"] == "user" and item["fact_ids"] == []
    log = [json.loads(x) for x in (tmp_path / "data/questions/p.changes.jsonl").read_text().splitlines()]
    assert log[0]["change"] == "added" and log[0]["by"] == "user" and log[0]["reason"]


def test_plant_empty_user_question_is_refused(tmp_path):
    with pytest.raises(ValueError):
        faq.add_user_question("p", "   ", root=tmp_path)


def test_questions_are_stale_after_the_refresh_days():
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    fresh = {"generated_at": (now - timedelta(days=29)).isoformat()}
    old = {"generated_at": (now - timedelta(days=31)).isoformat()}
    assert not faq.is_stale(fresh, now, 30) and faq.is_stale(old, now, 30)
    assert faq.is_stale(None, now, 30) and faq.is_stale({}, now, 30)


def test_every_faq_change_has_a_reason():
    prev = [{"id": "q_1", "question": "Frage 1?"}, {"id": "q_2", "question": "Frage 2?"}]
    new = [{"id": "q_2", "question": "Frage 2?", "why": "asked 3×"},
           {"id": "q_3", "question": "Frage 3?", "why": "lifestyle fit"}]
    skipped = [{"id": "q_1", "question": "Frage 1?", "reason": "gap: not_found"}]
    ch = faq.changes(prev, new, skipped)
    assert {"change": "added", "id": "q_3", "question": "Frage 3?", "reason": "lifestyle fit"} in ch
    assert {"change": "removed", "id": "q_1", "question": "Frage 1?", "reason": "gap: not_found"} in ch
    assert len(ch) == 2
    assert faq.changes(None, new, [])[0]["reason"] == "asked 3×"     # first build: all added


def test_writer_gets_the_picked_questions_with_their_facts():
    from pipeline.build.inputs import writer_input
    given = writer_input({"name": "X"}, [], [], keyword_plan={"head": [], "sections": {}, "faq_questions": ["K?"], "skipped": []},
                         faq_plan=PLAN)
    assert given["faq_questions"] == ["K?", "Frage 1?", "Frage 2?"]
    assert given["faq_facts"] == {"Frage 1?": ["f_1"], "Frage 2?": ["f_2"]}


# ---------- the create path researches questions again when they are stale ----------

ALL_BUILT = {k: True for k in ("research", "facts", "seo", "write")}


def _create(tmp_path, questions_fn, doc_=None):
    from pipeline.create import create_page
    if doc_ is not None:
        p = tmp_path / "data/questions/x.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps(doc_), encoding="utf-8")
    return create_page("x", runner=lambda step, args: (0, "ok"), built=ALL_BUILT,
                       decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages",
                       questions_fn=questions_fn, questions_root=tmp_path)


def test_stale_or_missing_questions_are_researched_before_write(tmp_path):
    seen = []
    out = _create(tmp_path, lambda slug: seen.append(slug) or {"questions": 3})
    assert seen == ["x"] and out["questions"]["status"] == "researched"


def test_fresh_questions_are_not_researched_again(tmp_path):
    seen = []
    fresh = {"generated_at": datetime.now(timezone.utc).isoformat(), "questions": []}
    out = _create(tmp_path, lambda slug: seen.append(slug), fresh)
    assert seen == [] and out["questions"]["status"] == "fresh"


def test_plant_question_research_error_is_reported_never_a_stop(tmp_path):
    def boom(slug):
        raise RuntimeError("forum down")
    out = _create(tmp_path, boom)
    assert out["questions"]["status"] == "error" and "forum down" in out["questions"]["error"]
    assert out["stopped_at"] != "research"


def test_without_the_hook_it_says_not_run(tmp_path):
    assert _create(tmp_path, None)["questions"]["status"] == "not_run"


def test_programme_questions_are_preferred_over_general_ones():
    """Facts (2026-12-03): scope "programme" (IU FAQ, the user, a forum question naming the
    programme) before "general" (a study-life question from a forum)."""
    general = {**q(1, "money", seen=9), "scope": "general"}
    own = {**q(2, "exams", seen=2), "scope": "programme"}
    out = faq.pick(doc(general, own), USABLE, {**CFG, "max": 1})
    assert [p["id"] for p in out["picked"]] == ["q_2"]


# ---------- pick fixes (the user via Control, 2026-12-03: "Yes, send them") ----------

ORDERED = {**CFG, "topic_order": ["admission", "money", "lifestyle", "job", "family",
                                  "time_per_week", "duration", "study_model", "recognition",
                                  "career", "content"]}


def test_plant_tied_counts_pick_admission_before_content():
    d = doc({**q(1, "content", seen=1), "question": "Aaa welche Module gibt es?"},
            {**q(2, "admission", seen=1), "question": "Kann ich ohne Abitur X studieren?"})
    out = faq.pick(d, USABLE, {**ORDERED, "max": 1})
    assert [p["id"] for p in out["picked"]] == ["q_2"]
    assert "admission" in out["picked"][0]["why"]


def test_coverage_follows_the_topic_order():
    d = doc(q(1, "content", 1), q(2, "career", 1), q(3, "recognition", 1), q(4, "money", 1))
    ids = [p["id"] for p in faq.pick(d, USABLE, {**ORDERED, "max": 3})["picked"]]
    assert ids == ["q_4", "q_3", "q_2"]


def test_a_count_still_wins_over_the_topic_order():
    d = doc(q(1, "content", seen=5), q(2, "admission", seen=1))
    ids = [p["id"] for p in faq.pick(d, USABLE, {**ORDERED, "max": 2, "min": 1})["picked"]]
    assert set(ids) == {"q_1", "q_2"}
    rest = doc(q(1, "content", seen=5), q(3, "content", seen=1), q(2, "admission", seen=1))
    fill = faq.pick(rest, USABLE, {**ORDERED, "max": 3})["picked"]
    assert [p["id"] for p in fill][:2] == ["q_2", "q_1"] or [p["id"] for p in fill][:2] == ["q_1", "q_2"]


def forum(n, topic, **kw):
    item = q(n, topic, **kw)
    item["sources"] = [{"kind": "forum", "url": "https://www.fernstudi.net/x", "retrieved_at": "2026"}]
    return item


def gen(question, topic, facts=("f_1",), status="answerable"):
    return {"question": question, "topic": topic, "fields": [], "fact_ids": list(facts),
            "status": status}


def test_the_general_form_of_a_forum_question_is_shown():
    """Facts (bb0c074): general is a list; IU's own questions carry [the question itself]."""
    item = {**forum(1, "lifestyle"), "question": "Schaffe ich das mit 47 neben dem Job?",
            "general": [gen("Kann ich das Studium neben dem Job schaffen?", "job")]}
    p = faq.pick(doc(item), USABLE, ORDERED)["picked"][0]
    assert p["question"] == "Kann ich das Studium neben dem Job schaffen?" and p["id"] == "q_1"
    assert p["topic"] == "job"


def test_a_split_double_question_gives_one_pick_per_part_from_its_own_facts():
    item = {**forum(1, "money"), "question": "Mit 47: Lohnt sich das und was wird angerechnet?",
            "general": [gen("Lohnt sich das Studium?", "career", ("f_1",)),
                        gen("Was kann angerechnet werden?", "admission", ("f_2",))]}
    out = faq.pick(doc(item), USABLE, ORDERED)
    got = {p["question"]: p for p in out["picked"]}
    assert got["Was kann angerechnet werden?"]["fact_ids"] == ["f_2"]
    assert got["Lohnt sich das Studium?"]["fact_ids"] == ["f_1"]
    assert {p["id"] for p in out["picked"]} == {"q_1#1", "q_1#2"}


def test_plant_forum_question_without_a_passing_general_form_is_skipped():
    item = {**forum(1, "lifestyle"), "question": "Schaffe ich das mit 47?", "general": [],
            "general_problems": ["adds a number"]}
    out = faq.pick(doc(item), USABLE, ORDERED)
    assert out["picked"] == [] and "adds a number" in out["skipped"][0]["reason"]


def test_a_gap_part_is_skipped_while_its_answerable_part_is_picked():
    item = {**forum(1, "money"), "general": [gen("A?", "money"), gen("B?", "career", (), "gap")]}
    out = faq.pick(doc(item), USABLE, ORDERED)
    assert [p["question"] for p in out["picked"]] == ["A?"]
    assert any(s["question"] == "B?" for s in out["skipped"])

"""Control, TOP PRIORITY (the user after the 17:36 Rebuild, 2026-12-03: "when this fails why are
you not fixing it its simple"; tone is 100% agent-fixable):
1. Source jargon in cited sentences is paraphrased, never kept: the reviser is told to reword a
   cited sentence keeping the fact's value, and the support judge is the safety net. IU's old
   name from a source („IUBH Internationale Hochschule") is replaced by the config name in
   code. A tone finding on a table/box cell routes to a plain value (or drops the cell).
2. No thrashing: a round that breaks a check the round it revised had passed is rejected; the
   next round revises that base again, told what it broke.
3. faq_questions and keyword_fit sit in their catalogue rows' groups, never "Not in a group".
4. A planned keyword whose claim no usable fact says (akkreditiert) is skipped, not missing."""
import json
from pathlib import Path

from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence

REPO = Path(__file__).resolve().parent.parent

# the kept wordings from the 17:36 report, planted into cited sentences
OLD_NAME = "IUBH Internationale Hochschule"
JARGON = ["fachwissenschaftliche Grundlagen", "prüfst Fälle", "bestimmte Module",
          "mittlere Entgelt", "als möglich"]
ADMISSION = "Du kannst mit Abitur oder Fachabitur starten."
CAREER = "Du kannst in sozialen Einrichtungen beraten, betreuen und leiten."
RECOG = "Der Abschluss ist staatlich anerkannt."


def jargon_output():
    out = with_sentence(fx.good_writer_output(), ADMISSION,
                        text="Du kannst mit Abitur oder Fachabitur starten und lernst "
                             "fachwissenschaftliche Grundlagen, bestimmte Module gelten als möglich.")
    out = with_sentence(out, CAREER, text="Im Beruf prüfst Fälle und das mittlere Entgelt zeigt Dir, "
                                          "wo Du beraten, betreuen und leiten kannst.")
    return with_sentence(out, RECOG, text=f"Die {OLD_NAME} vergibt einen staatlich anerkannten Abschluss.")


class JargonJudge(FakeRunner):
    """Flags every planted jargon phrase (and the old name) still in the judged sentences."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.seen_old_name = False

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if "sentences" in out:
            items = json.loads(user).get("sentences", [])
            tone = []
            for it in items:
                text = it.get("text") or ""
                self.seen_old_name |= OLD_NAME in text
                for j in JARGON + [OLD_NAME]:
                    if j in text:
                        tone.append({"rule": "plain_words", "id": it["id"], "evidence": j,
                                     "fix": "Schreib es in einfachen Worten mit Du."})
            out["tone"] = tone
        return out


def test_eval_source_jargon_is_a_note_that_never_blocks_the_release(tmp_path):
    """The user 2026-12-07: word choice and jargon are style points: in the report, never a
    failure (the 4 Dec build failed tone in all 6 rounds on them)."""
    runner = JargonJudge(writer_outputs=[jargon_output()], reviser_outputs=[fx.good_writer_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=4)
    first = result["report"]["rounds"][0]
    tone = next(g for g in first["gates"] if g["name"] == "tone_voice")
    assert tone["status"] == "pass" and first["failed"] == []
    assert {a["evidence"] for a in tone["advisory"]} >= set(JARGON)
    assert result["status"] == "auto_released"
    assert all("tone_voice" not in r["failed"] for r in result["report"]["rounds"])


def test_eval_source_jargon_notes_reach_the_reviser_when_it_runs_anyway(tmp_path):
    runner = JargonJudge(writer_outputs=[jargon_output()], reviser_outputs=[fx.good_writer_output()],
                         verdicts=[{4: "partly"}, {}])
    result = run(runner, tmp_path=tmp_path, max_rounds=4)
    last = result["report"]["rounds"][-1]
    st = {g["name"]: g["status"] for g in last["gates"]}
    assert st["tone_voice"] == "pass" and st["claims_cited"] == "pass", st
    assert result["status"] == "auto_released"
    rw = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]["failures"]
    assert {r["evidence"] for r in rw["tone_notes"]} >= set(JARGON)
    assert "tone_rewrites" not in rw


def test_the_old_institution_name_is_replaced_by_code_before_the_judge(tmp_path):
    runner = JargonJudge(writer_outputs=[jargon_output()], reviser_outputs=[jargon_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=1)
    assert not runner.seen_old_name
    texts = " ".join(s["text"] for sec in result["page"]["sections"] for s in sec["sentences"])
    assert OLD_NAME not in texts and "IU Internationale Hochschule" in texts


def test_a_tone_finding_on_a_table_cell_routes_to_a_plain_value(tmp_path):
    class CellJudge(FakeRunner):
        def __call__(self, *, system, user, schema, model):
            out = super().__call__(system=system, user=user, schema=schema, model=model)
            if "sentences" in out:
                cells = [it for it in json.loads(user).get("sentences", [])
                         if it["id"].startswith("table:") and "Monate" in (it.get("text") or "")]
                out["tone"] = [{"rule": "plain_words", "id": c["id"], "evidence": c["text"],
                                "fix": "Einfacher sagen."} for c in cells[:1]]
            return out
    runner = CellJudge()
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    last = {g["name"]: g["status"] for g in result["report"]["rounds"][-1]["gates"]}
    assert last["tone_voice"] == "pass", result["report"]["rounds"][-1]
    assert result["report"].get("values_plain"), "the routed cell is logged"


# ---------- 2. no thrashing ----------

SIE = "Mit Abitur oder Fachabitur können Sie starten."
PRICE = "Regulär kostet das Fernstudium 359 € im Monat."
NO_LABEL = "Das Fernstudium kostet 359 € im Monat."


def test_plant_a_round_that_breaks_a_passed_check_is_rejected_and_the_base_revised(tmp_path):
    first = with_sentence(fx.good_writer_output(), ADMISSION, text=SIE)          # tone fails
    broke = with_sentence(fx.good_writer_output(), PRICE, text=NO_LABEL)         # price_label fails
    runner = FakeRunner(writer_outputs=[first], reviser_outputs=[broke, fx.good_writer_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=4)
    rounds = result["report"]["rounds"]
    assert "price_label" in str(rounds[1].get("rejected")), rounds[1]
    second = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][1]
    assert SIE in json.dumps(second["page"], ensure_ascii=False)          # revises the base again
    assert "price_label" in json.dumps(second["rejected_attempt"])
    assert result["status"] == "auto_released"


def test_every_reviser_call_names_the_checks_it_must_keep_passing(tmp_path):
    first = with_sentence(fx.good_writer_output(), ADMISSION, text=SIE)
    runner = FakeRunner(writer_outputs=[first])
    run(runner, tmp_path=tmp_path, max_rounds=2)
    f = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]["failures"]
    assert "price_label" in f["keep_passing"] and "tone_voice" not in f["keep_passing"]


# ---------- 3. groups ----------

def test_member_checks_get_their_rows_group():
    from pipeline.build.open_checks import _group_of
    cfg = fx.real_build_cfg()
    assert _group_of("faq_questions", cfg) == "Structure & next step"
    assert _group_of("keyword_fit", cfg) == "SEO & keywords"
    assert _group_of("claims_cited", cfg) == "Facts & trust"


# ---------- 4. a keyword whose claim no fact says ----------

def _acc(quote):
    return {"id": "f_acc", "field": "accreditation", "quote": quote, "value": quote, "model": None,
            "status": "auto_accepted"}


def _entry():
    return {"keyword": "x studium akkreditiert", "target": "section", "section": "recognition",
            "must_appear": True, "fact_ids": ["f_acc"]}


SECTIONS = [{"key": "recognition", "fields": ["accreditation"]}]


def test_plant_claim_word_no_fact_says_is_skipped_not_missing():
    from pipeline.build.inputs import keyword_plan
    fact = _acc("Die IUBH entspricht den Anforderungen des Wissenschaftsrats an eine Hochschule")
    plan = keyword_plan({"keywords": [_entry()]}, [fact], SECTIONS)
    assert plan["skipped"] and "akkredit" in plan["skipped"][0]["reason"]
    assert "x studium akkreditiert" not in plan["sections"].get("recognition", [])


def test_a_keyword_a_fact_does_say_stays_required():
    from pipeline.build.inputs import keyword_plan
    plan = keyword_plan({"keywords": [_entry()]}, [_acc("Der Studiengang ist akkreditiert.")], SECTIONS)
    assert not plan["skipped"] and plan["sections"]["recognition"] == ["x studium akkreditiert"]


def test_a_placeable_keyword_left_out_still_fails_the_check():
    from pipeline.build.gates import check_keyword_fit
    km = fx.keyword_map_primary(extra=[fx.keyword_entry("testprogramm fernstudium kosten",
                                                        "section", section="cost")])
    r = check_keyword_fit(fx.good_page(), fx.render_faq(fx.good_page()), km)
    assert r.status == "fail"


# ---------- 5. FAQ structure is code-owned (Control 2026-12-03) ----------

def _q(n, text, facts, topic="admission", seen=1):
    return {"id": f"q_{n}", "question": text, "topic": topic, "seen": seen, "fields": [],
            "fact_ids": facts, "status": "answerable", "gap_reason": None,
            "sources": [{"kind": "iu_faq", "url": "https://www.iu.de/faq", "retrieved_at": "2026"}]}


Q_ABI = "Welche Schulabschlüsse brauche ich?"
Q_DUR = "Wie lange dauert das Studium?"
Q_REC = "Ist der Abschluss anerkannt?"


def run_q(runner, tmp_path, questions, max_rounds=3, faq_max=8):
    from pipeline.build.loop import build_page
    from tests.test_build_loop import M
    cfg = fx.build_cfg()
    cfg["faq"] = {**(cfg.get("faq") or {}), "max": faq_max}
    return build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(max_rounds=max_rounds),
                      build_cfg=cfg, models=M, source_urls=fx.make_sources(tmp_path),
                      sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary(),
                      questions=questions)


def _faq(page):
    return next(s for s in page["sections"] if s["key"] == "faq")


def test_plant_reviser_dropping_a_picked_question_gets_it_back_not_a_fail(tmp_path):
    qs = {"generated_at": "2026-12-03T00:00:00Z",
          "questions": [_q(1, Q_ABI, ["f_abitur"]), _q(2, Q_DUR, ["f_dur"], topic="duration")]}
    out = fx.good_writer_output()
    out["faq"] = [{"question": Q_ABI, "sentences": [{"text": "Du kannst mit Abitur oder Fachabitur starten.",
                                                       "type": "fact", "fact_ids": ["f_abitur"]}]}]
    result = run_q(FakeRunner(writer_outputs=[out]), tmp_path, qs)
    faq = _faq(result["page"])
    assert [i["question"] for i in faq["faq"]] == [Q_ABI, Q_DUR]
    last = {g["name"]: g["status"] for g in result["report"]["rounds"][-1]["gates"]}
    assert last["faq_questions"] == "pass"
    filled = result["report"]["faq_filled"]
    assert filled and filled[0]["question"] == Q_DUR and "quote" in filled[0]["reason"]


def test_a_renamed_question_keeps_the_picked_heading(tmp_path):
    qs = {"generated_at": "2026", "questions": [_q(1, Q_ABI, ["f_abitur"])]}
    out = fx.good_writer_output()
    out["faq"] = [{"question": "Was brauche ich zum Start?", "sentences": [
        {"text": "Du kannst mit Abitur oder Fachabitur starten.", "type": "fact", "fact_ids": ["f_abitur"]}]}]
    result = run_q(FakeRunner(writer_outputs=[out]), tmp_path, qs)
    assert [i["question"] for i in _faq(result["page"])["faq"]] == [Q_ABI]


def test_an_answer_failing_support_twice_is_swapped_for_the_next_pick(tmp_path):
    # the reserve is a W-question: code may fill it from its quote (a yes/no one it may not,
    # 2026-12-07, tests/test_faq_yes_no_fill.py)
    q_rec = "Welche Anerkennung hat der Abschluss?"
    qs = {"generated_at": "2026", "questions": [
        _q(1, Q_ABI, ["f_abitur"], seen=3), _q(2, q_rec, ["f_recog"], topic="admission", seen=1)]}

    class FaqJudge(FakeRunner):
        def __call__(self, *, system, user, schema, model):
            out = super().__call__(system=system, user=user, schema=schema, model=model)
            if "sentences" in out:
                for it in json.loads(user).get("sentences", []):
                    if it.get("question") == Q_ABI:
                        for v in out["sentences"]:
                            if v["id"] == it["id"]:
                                v.update(verdict="unsupported", reason="says more")
            return out
    result = run_q(FaqJudge(), tmp_path, qs, max_rounds=4, faq_max=1)
    swapped = result["report"]["faq_swapped"]
    assert swapped[0]["id"] == "q_1" and swapped[0]["replaced_by"] == "q_2"
    assert "not backed" in swapped[0]["reason"]      # code-filled: out at once (2026-12-07)
    # the failing answer leaves THIS page at once (2026-12-07); the reserve follows from the
    # next round, if there is one
    assert Q_ABI not in [i["question"] for i in _faq(result["page"])["faq"]]
    last = {g["name"]: g["status"] for g in result["report"]["rounds"][-1]["gates"]}
    assert last["faq_questions"] == "pass"

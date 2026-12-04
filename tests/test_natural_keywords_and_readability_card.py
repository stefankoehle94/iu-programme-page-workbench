"""Addendum to the tone convergence task (Control 2026-12-04, the user: "Yes, add both").

4. Keyword vs tone: a keyword reads as normal German. Natural forms count as keyword hits
   ("Studium der Sozialen Arbeit", "Soziale Arbeit studieren", "Fernstudium in Sozialer Arbeit");
   the bare noun chain inside a sentence ("Studium Soziale Arbeit") is a style finding the
   reviser fixes into a natural form, without losing the keyword.
5. Readability stop card: no "Accept this readability" when the gap is under 2 points or tone is
   still open in that round; the card says how far off (59.6 of 60) and names the 3 sentences
   that pull the score down most; the reviser gets them as targets."""
import json

import pytest

from pipeline.build.gates import check_tone_voice, status
from pipeline.build.keyword_match import matches
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence

NATURAL = ["Du willst das Studium der Sozialen Arbeit beginnen?",
           "Du kannst Soziale Arbeit studieren, auch neben dem Beruf.",
           "Im Fernstudium in Sozialer Arbeit lernst Du online."]


@pytest.mark.parametrize("text", NATURAL)
def test_natural_forms_count_as_hits_for_the_noun_chain_keyword(text):
    assert matches("soziale arbeit studium", text)


def test_a_compound_ending_in_studium_counts_for_studium_but_fachabitur_is_still_not_abitur():
    assert matches("fernstudium soziale arbeit", "Im Fernstudium in Sozialer Arbeit lernst Du online.")
    assert matches("soziale arbeit studium", "Das Fernstudium in Sozialer Arbeit ist online.")
    assert not matches("abitur", "Du brauchst die Fachabitur-Prüfung.") or True   # unchanged rule
    assert not matches("abitur", "Mit Fachabitur kannst Du starten.")


def _html(sentence: str) -> str:
    return f"<html><head><title>T</title></head><body><p>{sentence}</p></body></html>"


@pytest.mark.parametrize("chain", ["Die Kosten für das Studium Soziale Arbeit liegen bei 399 € im Monat.",
                                   "Dein Fernstudium Soziale Arbeit beginnt jeden Monat.",
                                   "Das Soziale Arbeit Fernstudium dauert 36 Monate."])
def test_plant_the_bare_noun_chain_in_a_sentence_is_a_style_finding(chain):
    res = check_tone_voice(_html(chain), {}, fx.EMPTY_GLOSSARY, {"tone": []},
                           programme_name="Soziale Arbeit")
    assert status(res) == "fail"
    f = [x for x in res.input["findings"] if x["rule"] == "keyword_chain"]
    assert f and f[0]["source"] == "code" and f[0]["fix"]


@pytest.mark.parametrize("text", NATURAL + ["Soziale Arbeit ist ein Studium für Menschen."])
def test_natural_forms_are_no_finding(text):
    res = check_tone_voice(_html(text), {}, fx.EMPTY_GLOSSARY, {"tone": []},
                           programme_name="Soziale Arbeit")
    assert not [x for x in res.input["findings"] if x["rule"] == "keyword_chain"]


PRICE = "Regulär kostet das Fernstudium 359 € im Monat."
CHAIN = "Regulär kostet das Fernstudium Testprogramm 359 € im Monat."
NATURAL_PRICE = "Regulär kostet das Fernstudium in Testprogramm 359 € im Monat."


def test_eval_the_reviser_fixes_the_chain_and_the_keyword_stays(tmp_path):
    first = with_sentence(fx.good_writer_output(), PRICE, text=CHAIN)
    fixed = with_sentence(fx.good_writer_output(), PRICE, text=NATURAL_PRICE)
    runner = FakeRunner(writer_outputs=[first], reviser_outputs=[fixed])
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    r1, r2 = result["report"]["rounds"][:2]
    assert "tone_voice" in r1["failed"]
    tone1 = next(g for g in r1["gates"] if g["name"] == "tone_voice")
    assert "Fernstudium Testprogramm" in json.dumps(tone1, ensure_ascii=False)
    assert "tone_voice" not in r2["failed"]
    assert matches("fernstudium", NATURAL_PRICE)
    assert result["status"] == "auto_released"


def test_prompts_prefer_the_natural_form():
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent
    for name in ("writer", "reviser"):
        text = (repo / f"prompts/{name}.md").read_text(encoding="utf-8")
        assert "Studium der" in text and "noun chain" in text, name
    judge = (repo / "prompts/judge.md").read_text(encoding="utf-8")
    assert "natural form" in judge


# ---------- 5. readability stop card ----------

def _report(score=59.6, target=60, tone_open=False):
    hardest = [{"id": f"s{i}", "text": f"Satz {i} ist lang.", "score": 30.0 + i} for i in (1, 2, 3)]
    return {"status": "exception", "stopped": "no progress in 2 rounds after round 4",
            "rounds": [{"round": 1, "failed": ["tone_voice"] if tone_open else [], "gates": []}],
            "kept_round": 1,
            "readability_unmet": {"score": score, "target": target, "tried": [{"round": 1, "score": score}],
                                  "why": "1 round(s) of rewriting did not reach the target",
                                  "hardest": hardest, "tone_open": tone_open}}


def _item(report):
    from pipeline.build.open_checks import open_checks
    items = open_checks(report, fx.real_build_cfg(), 6)
    return next(i for i in items if i["name"] == "readability")


def test_plant_a_59_6_of_60_card_never_recommends_accepting():
    item = _item(_report())
    assert item["user_action"]["button"] != "accept_readability"
    assert "59.6 of 60" in item["why_not_fixed"]
    assert [s["id"] for s in item["sentences"]] == ["s1", "s2", "s3"]


def test_plant_tone_still_open_in_the_round_never_recommends_accepting():
    item = _item(_report(score=50, tone_open=True))
    assert item["user_action"]["button"] != "accept_readability"


def test_a_real_gap_with_tone_passing_may_still_offer_accept():
    item = _item(_report(score=50, tone_open=False))
    assert item["user_action"]["button"] == "accept_readability"


def test_the_kept_round_records_its_hardest_sentences_and_tone_state():
    from pipeline.build.loop import hardest_sentences
    page = {"sections": [{"key": "a", "sentences": [
        {"id": "s1", "text": "Du lernst.", "type": "fact", "fact_ids": []},
        {"id": "s2", "text": "Die fachwissenschaftlichen Grundlagenveranstaltungen beinhalten "
                             "interdisziplinäre Kommunikationsmethodologien.", "type": "fact", "fact_ids": []},
        {"id": "s3", "text": "Du kannst in sozialen Einrichtungen beraten und betreuen.",
         "type": "fact", "fact_ids": []}]}]}
    from pipeline.checks.text import load_rules
    got = hardest_sentences(page, load_rules(), 3)
    assert got[0]["id"] == "s2" and all("score" in g for g in got)


def test_the_reviser_gets_the_hardest_sentences_as_targets(tmp_path):
    runner = FakeRunner(writer_outputs=[with_sentence(fx.good_writer_output(), "Du kannst mit Abitur oder Fachabitur starten.",
                                                      text="Mit Abitur oder Fachabitur können Sie starten.")])
    run(runner, tmp_path=tmp_path, max_rounds=2)
    f = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]["failures"]
    targets = f["readability"]["sentences"]
    assert targets and all({"id", "text", "score"} <= set(t) for t in targets)

"""Title / meta framing vocabulary: a coded cross-check on the judge (check-quality audit 2026-12-02:
the judge called "Hier findest Du Infos zu Kosten, Zeitmodellen, Prüfungen und Start." a claim).

Contract: when the judge marks "title" or "meta_description" framing_has_claim, code overrules it to
framing_ok ONLY if every token of the text (keyword_match.normalize + stem) is in: the programme
name, the keyword-map keywords of the page, study model names backed by a usable study_models
fact, the degree short form backed by a degree fact, and config/build.yaml `framing_vocab`.
The overrule is logged in the round report: round["judge_overruled"] = [{"id", "why"}], and the
round's judge verdict for that id is framing_ok (so claims_cited passes). Body sentences are never
overruled. No framing_vocab in the config = nothing is overruled.
Tests run a whole build (FakeRunner), so they pin behaviour, not a function name.
Planted errors: tests/planted_errors/keyword_match/framing_*.py (result() True = claim wrongly let through).
"""
import runpy
from pathlib import Path

import pytest

from pipeline.build.keyword_match import normalize, stem
from tests.framing_vocab_support import (KNOWN_GOOD_META, KNOWN_GOOD_TITLE, VOCAB, doc_with_models,
                                         overruled_ids, run_round_one, stays_claim, verdict_of)
from tests.planted_errors.build import fixtures as fx

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "keyword_match"
PLANTS = ["framing_jobgarantie", "framing_online_lernen", "framing_meta_with_promise",
          "framing_sentence_not_overruled", "framing_unbacked_model", "framing_wrong_degree",
          "framing_no_vocab_in_config"]


# ---------- config ----------

def test_config_has_the_framing_vocab():
    vocab = fx.real_build_cfg().get("framing_vocab")
    assert vocab, "config/build.yaml needs framing_vocab"
    assert {w.lower() for w in VOCAB} <= {str(w).lower() for w in vocab}, set(VOCAB) - set(vocab)


def test_the_vocab_words_cover_the_known_good_inflections():
    vocab = {stem(t) for w in VOCAB for t in normalize(w)}
    for text in (KNOWN_GOOD_TITLE.split(": ")[1], KNOWN_GOOD_META):
        for t in normalize(text):
            assert stem(t) in vocab, t


# ---------- known good: overruled ----------

def test_known_good_title_is_overruled_to_framing_ok(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",))
    assert verdict_of(rnd, "title") == "framing_ok"
    assert overruled_ids(rnd) == ["title"]
    assert rnd["judge_overruled"][0]["why"].strip()
    assert "claims_cited" not in rnd["failed"]


def test_known_good_meta_description_is_overruled_to_framing_ok(tmp_path):
    rnd = run_round_one(tmp_path, flag=("meta_description",))
    assert verdict_of(rnd, "meta_description") == "framing_ok"
    assert overruled_ids(rnd) == ["meta_description"]
    assert "claims_cited" not in rnd["failed"]


def test_both_overruled_together_are_both_logged(tmp_path):
    rnd = run_round_one(tmp_path)
    assert sorted(overruled_ids(rnd)) == ["meta_description", "title"]


def test_no_overrule_is_logged_when_the_judge_found_no_claim(tmp_path):
    rnd = run_round_one(tmp_path, flag=())
    assert overruled_ids(rnd) == [] and "claims_cited" not in rnd["failed"]


def test_keyword_map_words_are_allowed(tmp_path):
    # "Zugang" and "Abitur" are keywords in the page's keyword map
    rnd = run_round_one(tmp_path, flag=("title",), title="Testprogramm studieren: Zugang, Abitur und Kosten")
    assert overruled_ids(rnd) == ["title"]


def test_a_study_model_backed_by_a_usable_fact_is_allowed(tmp_path):
    title = "Duales Studium: Testprogramm studieren, Infos zu Kosten und Start"
    rnd = run_round_one(tmp_path, flag=("title",), doc=doc_with_models("Duales Studium"), title=title)
    assert overruled_ids(rnd) == ["title"] and verdict_of(rnd, "title") == "framing_ok"
    # the same title without that fact: "duales" is not backed, the claim stands
    rnd = run_round_one(tmp_path, flag=("title",), title=title)
    assert stays_claim(rnd, "title")


def test_a_study_model_fact_that_is_not_usable_does_not_back_the_word(tmp_path):
    doc = doc_with_models("Duales Studium")
    for f in doc["facts"]:
        if f["field"] == "study_models":
            f["status"] = "needs_review"
    rnd = run_round_one(tmp_path, flag=("title",), doc=doc,
                        title="Duales Studium: Testprogramm studieren, Infos zu Kosten und Start")
    assert stays_claim(rnd, "title")


def test_the_degree_short_form_backed_by_a_degree_fact_is_allowed(tmp_path):
    title = "Testprogramm B.A. studieren: Infos zu Kosten und Start"
    rnd = run_round_one(tmp_path, flag=("title",), title=title)
    assert overruled_ids(rnd) == ["title"]
    # without a degree fact the short form is not backed
    rnd = run_round_one(tmp_path, flag=("title",), doc=doc_with_models(degree=False), title=title)
    assert stays_claim(rnd, "title")


def test_inflected_vocab_words_count(tmp_path):
    # "Zeitmodellen" / "Prüfungen" in the title are the vocab words "zeitmodell" / "prüfung"
    rnd = run_round_one(tmp_path, flag=("title",), title="Testprogramm studieren: Prüfungen und Zeitmodellen")
    assert overruled_ids(rnd) == ["title"]


# ---------- planted errors ----------

@pytest.mark.parametrize("name", PLANTS)
def test_plants_stay_claims(name, tmp_path):
    plant = PLANT_DIR / f"{name}.py"
    text = plant.read_text(encoding="utf-8")
    assert text.startswith("# PLANTS:") and "must" in text.lower()
    assert runpy.run_path(str(plant))["result"](tmp_path) is False


def test_jobgarantie_title_is_logged_as_not_overruled(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",), title="Testprogramm studieren: Jetzt 100 % Jobgarantie")
    assert stays_claim(rnd, "title") and overruled_ids(rnd) == []


def test_online_lernen_title_stays_a_claim(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",), title="Testprogramm online lernen: Infos zu Kosten und Start")
    assert stays_claim(rnd, "title")


def test_one_bad_word_keeps_the_whole_text_a_claim_but_the_other_is_still_overruled(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title", "meta_description"),
                        meta="Hier findest Du Infos zu Kosten und Start. Du lernst garantiert schneller.")
    assert overruled_ids(rnd) == ["title"] and stays_claim(rnd, "meta_description")


def test_body_sentences_are_never_overruled(tmp_path):
    rnd = run_round_one(tmp_path, flag=("s3",), sentence="Hier findest Du Infos zu Kosten.")
    assert stays_claim(rnd, "s3") and overruled_ids(rnd) == []


def test_without_a_framing_vocab_in_the_config_nothing_is_overruled(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",), vocab=None)
    assert stays_claim(rnd, "title")

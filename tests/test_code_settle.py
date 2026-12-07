"""Code settles what the reviser can't (2026-12-07, the last two held-back pages). Only takes
away: a citation a sentence doesn't need, or a flagged sentence of a code-built role card."""
from pipeline.build.basics_checks import check_fact_once
from pipeline.build.code_settle import dedupe_citations, trim_role_cards

BLOCKING = ("formal_address", "pressure", "unsupported_claim")


def _page():
    return {"sections": [
        {"key": "hero", "sentences": [{"id": "s2", "text": "Es gibt das Duale Studium und das Fernstudium.",
                                       "fact_ids": ["dual", "fern_all", "fern"]}]},
        {"key": "models", "sentences": [{"id": "s11", "text": "Im Fernstudium lernst Du online.",
                                         "fact_ids": ["fern", "method"]}]}]}


def test_plant_fact_in_two_sections_is_kept_once_and_fact_once_passes():
    page = _page()
    assert not check_fact_once(page).passed
    new, fixes = dedupe_citations(page)
    assert check_fact_once(new).passed
    assert len(fixes) == 1
    cited = [s["fact_ids"] for sec in new["sections"] for s in sec["sentences"]]
    assert all(c for c in cited)                    # no sentence loses its last fact


def test_plant_two_single_fact_sentences_are_left_for_the_writer():
    page = {"sections": [
        {"key": "hero", "sentences": [{"id": "s1", "text": "a", "fact_ids": ["x"]}]},
        {"key": "models", "sentences": [{"id": "s2", "text": "b", "fact_ids": ["x"]}]}]}
    new, fixes = dedupe_citations(page)
    assert fixes == [] and not check_fact_once(new).passed


def test_faq_repeats_are_never_touched():
    page = {"sections": [
        {"key": "hero", "sentences": [{"id": "s1", "text": "a", "fact_ids": ["x", "y"]}]},
        {"key": "faq", "sentences": [{"id": "s2", "text": "b", "fact_ids": ["x", "z"]}]}]}
    assert dedupe_citations(page)[1] == []


CARD = ("Du bist das strategische Mastermind im Gesundheitswesen. Du sammelst Kennzahlen und "
        "leitest daraus Empfehlungen ab. Setze Deinen Anspruch auf Exzellenz in die Praxis um.")


def _card_page():
    return {"sections": [{"key": "why", "sentences": [{"id": "s1", "text": "Du lernst viel."}]}],
            "role_cards": [{"role": "Controller:in", "text": CARD, "fact_ids": ["roles"]}]}


def test_plant_flagged_pressure_in_a_role_card_is_trimmed_not_rewritten():
    tone = [{"rule": "no_pressure", "kind": "pressure", "evidence": "Du bist das strategische Mastermind im Gesundheitswesen"},
            {"rule": "no_pressure", "kind": "pressure", "evidence": "Setze Deinen Anspruch auf Exzellenz in die Praxis um."}]
    new, left, trims = trim_role_cards(_card_page(), tone, BLOCKING)
    assert left == [] and len(trims) == 2
    assert new["role_cards"][0]["text"] == "Du sammelst Kennzahlen und leitest daraus Empfehlungen ab."
    assert new["role_cards"][0]["role"] == "Controller:in"


def test_plant_body_sentence_finding_is_never_trimmed_from_a_card():
    tone = [{"rule": "no_pressure", "kind": "pressure", "evidence": "Du lernst viel."}]
    new, left, trims = trim_role_cards(_card_page(), tone, BLOCKING)
    assert left == tone and trims == []


def test_style_note_in_a_card_is_left_alone():
    tone = [{"rule": "style", "kind": "style", "evidence": "strategische Mastermind"}]
    new, left, trims = trim_role_cards(_card_page(), tone, BLOCKING)
    assert left == tone and trims == [] and new["role_cards"][0]["text"] == CARD

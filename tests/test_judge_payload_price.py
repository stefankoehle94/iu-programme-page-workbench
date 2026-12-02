"""Judge payload: a SENTENCE that cites a price fact carries the evidence (price_kind) and the
regular label, like the fact-box and table items already do (check-quality audit 2026-12-02: the
judge rejected "regulär" because only box/table items had the evidence).

Contract: loop._judge_payload(page, facts_by_id, source_urls, question_sections) -> every sentence
item has "facts": [{"id", "quote", "price_kind", "label"}] (no "value": the judge never sees it) for the facts it cites. For a
price fact price_kind is evidence.price_kind (None without evidence) and label is config
price_label.regular. A non-price fact has no price_kind (None) and no label. "cited_facts" stays as is.
Planted errors: tests/planted_errors/keyword_match/judge_payload_*.py (result() True = wrongly regular).
"""
import runpy
from pathlib import Path

import pytest

from pipeline.build.loop import _judge_payload
from tests.planted_errors.build import fixtures as fx

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "keyword_match"
REGULAR_LABEL = "Regulärer Preis pro Monat"


def items(page=None, facts=None):
    return {i["id"]: i for i in _judge_payload(page or fx.good_page(), facts or fx.facts_by_id(), {}, None)["sentences"]}


def price_sentence_id(page):
    return next(s["id"] for sec in page["sections"] for s in sec["sentences"] if "f_price_fern" in s["fact_ids"])


def fact_of(item, fid):
    return next(f for f in item["facts"] if f["id"] == fid)


def test_the_config_label_is_the_label_the_payload_must_carry():
    assert fx.real_build_cfg()["price_label"]["regular"] == REGULAR_LABEL


def test_sentence_citing_a_regular_price_carries_price_kind_and_label():
    page = fx.good_page()
    f = fact_of(items(page)[price_sentence_id(page)], "f_price_fern")
    assert f["price_kind"] == "regular"
    assert f["label"] == REGULAR_LABEL
    assert "value" not in f        # the judge never sees the value (tests/test_build_loop.py)
    assert f["quote"] == "Regulär kostet das Fernstudium 359 € im Monat."


def test_faq_answer_citing_a_price_carries_it_too():
    page = fx.good_page_faq()
    f = fact_of(items(page)["s9"], "f_price_fern")
    assert f["price_kind"] == "regular" and f["label"] == REGULAR_LABEL


def test_promo_price_is_shown_as_promo():
    facts = fx.facts_by_id()
    facts["f_price_fern"]["evidence"] = {"price_kind": "promo", "markup": "<b>299 €</b>"}
    page = fx.good_page()
    assert fact_of(items(page, facts)[price_sentence_id(page)], "f_price_fern")["price_kind"] == "promo"


def test_price_without_evidence_has_no_price_kind():
    facts = fx.facts_by_id()
    facts["f_price_fern"].pop("evidence")
    page = fx.good_page()
    assert fact_of(items(page, facts)[price_sentence_id(page)], "f_price_fern").get("price_kind") is None


def test_non_price_fact_has_no_price_kind_or_label():
    page = fx.good_page()
    sid = next(s["id"] for sec in page["sections"] for s in sec["sentences"] if s["fact_ids"] == ["f_abitur"])
    f = fact_of(items(page)[sid], "f_abitur")
    assert f.get("price_kind") is None and not f.get("label")
    assert f["quote"] == "Zugang mit Abitur oder Fachabitur." and "value" not in f


def test_a_sentence_with_a_price_and_another_fact_marks_only_the_price():
    page = fx.page_citing("f_abitur", sid=price_sentence_id(fx.good_page()))
    item = items(page)[price_sentence_id(page)]
    assert fact_of(item, "f_price_fern")["price_kind"] == "regular"
    assert fact_of(item, "f_abitur").get("price_kind") is None


def test_framing_sentences_have_no_facts_and_unknown_ids_do_not_crash():
    page = fx.good_page()
    framing = next(s for sec in page["sections"] for s in sec["sentences"] if s["type"] == "framing")
    assert not items(page)[framing["id"]].get("facts")
    page = fx.page_citing("f_does_not_exist", sid=price_sentence_id(page))
    assert [f["id"] for f in items(page)[price_sentence_id(page)]["facts"]] == ["f_price_fern"]


def test_existing_payload_keys_are_unchanged():
    page = fx.good_page()
    item = items(page)[price_sentence_id(page)]
    assert item["cited_facts"][0]["id"] == "f_price_fern" and item["cited_facts"][0]["quote"]
    assert {"id", "section", "text", "type", "cited_facts"} <= set(item)


@pytest.mark.parametrize("name", ["judge_payload_promo_price", "judge_payload_price_without_evidence"])
def test_plants_must_not_be_shown_as_regular(name, tmp_path):
    plant = PLANT_DIR / f"{name}.py"
    text = plant.read_text(encoding="utf-8")
    assert text.startswith("# PLANTS:") and "must" in text.lower()
    assert runpy.run_path(str(plant))["result"](tmp_path) is False

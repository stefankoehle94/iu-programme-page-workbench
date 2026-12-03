"""Offline checks written BEFORE the code (2026-12-02).

1) facts.price_evidence: proof of the REGULAR price (markup) for the page builder.
2) facts.model_offer_raws: one study_models fact per model page, no LLM.
Planted errors: tests/planted_errors/fact_price_*.py and fact_model_offer_*.py.
"""
import runpy
from pathlib import Path

import pytest

from pipeline import facts
from pipeline.facts import load_fields, validate_fact, visible_text
from pipeline.fetch import write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
NOW = "2026-12-02T10:00:00Z"
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []},
       "independent_fields": {}}
U = "https://www.iu.de/bachelor/x/"
SID = "src_iu-de_bachelor_x_"


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


def snap(d, path, body, extra=None, url=U):
    write_snapshot(d, url + path + "/", page(body), NOW, 1,
                   extra or {"programme": "x", "role": "model"})   # owner_pages: price from model pages
    return SID + path


def quote_of(d, sid):
    return " ".join(visible_text(sid, d).split())


@pytest.fixture
def fields():
    return load_fields()


# ---------------- Part 1: price evidence ----------------

STRIKE = ('<p class="price"><span class="line-through">399 €</span> '
          '<strong>351 €</strong>/mtl.</p>')


def test_struck_regular_price_gives_parent_markup(tmp_path):
    sid = snap(tmp_path, "strike", STRIKE)
    ev = facts.price_evidence("399 €/mtl.", quote_of(tmp_path, sid), sid, tmp_path)
    assert ev["price_kind"] == "regular"
    m = ev["markup"]
    assert m.startswith('<p class="price"') and "351" in m and "399 €" in m
    assert "line-through" in m and len(m) <= 500 and "  " not in m and "\n" not in m


def test_promo_amount_as_value_is_not_regular(tmp_path):
    sid = snap(tmp_path, "strike", STRIKE)
    assert facts.price_evidence("351 €/mtl.", quote_of(tmp_path, sid), sid, tmp_path) is None


def test_single_amount_no_strike_gives_smallest_element(tmp_path):
    sid = snap(tmp_path, "plain",
               "<div><p>Vollzeit 36 Monate</p><p class='p'>Preis <b>359 €</b> mtl.</p></div>")
    ev = facts.price_evidence("359 € mtl.", "Preis 359 € mtl.", sid, tmp_path)
    assert ev["price_kind"] == "regular"
    assert ev["markup"].startswith("<b>359") or ev["markup"].startswith("<b")
    assert "359" in ev["markup"] and "36 Monate" not in ev["markup"]
    assert len(ev["markup"]) <= 500


def test_markup_capped_at_500_chars(tmp_path):
    sid = snap(tmp_path, "long", "<p>" + ("x " * 600) + "Preis 359 € mtl.</p>")
    ev = facts.price_evidence("359 € mtl.", "Preis 359 € mtl.", sid, tmp_path)
    assert ev is None or len(ev["markup"]) <= 500


def test_plant_promo_word_without_strike_gives_none(tmp_path, fields):
    """PLANT: no strike-through but a promo word in the quote -> no evidence."""
    p = planted("fact_price_promo_words_no_strike")
    sid = snap(tmp_path, "promo", p["HTML"])
    assert facts.price_evidence(p["VALUE"], p["QUOTE"], sid, tmp_path) is None
    fact, _ = validate_fact({"field": "price", "value": p["VALUE"], "quote": p["QUOTE"],
                             "source_id": sid, "model": "Fernstudium Vollzeit"},
                            fields, tmp_path, CFG, "x")
    assert fact is None or "evidence" not in fact


@pytest.mark.parametrize("word", ["Rabatt", "Aktion", "sparen", "spare", "statt", "nur bis",
                                  "Angebot", "%", "reduziert", "Gutschein"])
def test_every_promo_word_blocks_evidence(tmp_path, word):
    sid = snap(tmp_path, "w", "<p>Vollzeit 36 Monate 359 € mtl. " + word + " heute</p>")
    q = "Vollzeit 36 Monate 359 € mtl. " + word + " heute"
    assert facts.price_evidence("359 € mtl.", q, sid, tmp_path) is None


def test_plant_no_snapshot_html_gives_none(tmp_path):
    """PLANT: snapshot.html missing -> None."""
    p = planted("fact_price_no_snapshot_html")
    sid = snap(tmp_path, "nohtml", p["HTML"])
    (tmp_path / sid / "snapshot.html").unlink()
    assert facts.price_evidence(p["VALUE"], p["QUOTE"], sid, tmp_path) is None


def test_validate_fact_puts_evidence_on_price(tmp_path, fields):
    # a price must name its model in the quote, so this page says "Vollzeit" too
    sid = snap(tmp_path, "strike", STRIKE.replace('<span', 'Vollzeit <span', 1))
    raw = {"field": "price", "value": "399 €/mtl.", "quote": quote_of(tmp_path, sid),
           "source_id": sid, "model": "Fernstudium Vollzeit"}
    fact, problems = validate_fact(raw, fields, tmp_path, CFG, "x")
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"
    assert "line-through" in fact["evidence"]["markup"]


def test_non_price_field_never_gets_evidence(tmp_path, fields):
    sid = snap(tmp_path, "dur", "<p>Das Studium dauert 36 Monate in Vollzeit.</p>")
    raw = {"field": "duration", "value": "36 Monate",
           "quote": "Das Studium dauert 36 Monate in Vollzeit.", "source_id": sid,
           "model": "Fernstudium Vollzeit"}
    fact, problems = validate_fact(raw, fields, tmp_path, CFG, "x")
    assert problems == [] and "evidence" not in fact


# ---------------- Part 2: study model offered ----------------

def model_page(d, slug, text, programme="x"):
    url = f"https://www.iu.de/bachelor/{programme}/"
    write_snapshot(d, url + slug + "/", page(text), NOW, 1,
                   {"programme": programme, "role": "model", "model": slug})
    return f"src_iu-de_bachelor_{programme}_{slug}"


DUAL = "Willkommen. Im Dualen Studium verbindest Du Theorie und Praxis. Mehr Infos."


def test_model_offer_known_good(tmp_path, fields):
    sid = model_page(tmp_path, "duales-studium", f"<p>{DUAL}</p>")
    raws = facts.model_offer_raws("x", tmp_path)
    assert raws == [{"field": "study_models", "value": "Duales Studium",
                     "model": "Duales Studium",
                     "quote": "Im Dualen Studium verbindest Du Theorie und Praxis.",
                     "source_id": sid, "proposed_by": "rule:model_page"}]
    fact, problems = validate_fact(raws[0], fields, tmp_path, CFG, "x")
    assert problems == [] and fact["model"] == "Duales Studium"


def test_plant_model_offer_no_sentence(tmp_path):
    """PLANT: page never names the model -> no raw."""
    p = planted("fact_model_offer_no_sentence")
    model_page(tmp_path, p["MODEL"], p["HTML"])
    assert facts.model_offer_raws("x", tmp_path) == []


def test_plant_model_offer_other_programme(tmp_path):
    """PLANT: model page of programme y is not used for x."""
    p = planted("fact_model_offer_other_programme")
    model_page(tmp_path, p["MODEL"], p["HTML"], programme="y")
    assert facts.model_offer_raws("x", tmp_path) == []


def test_two_model_pages_sorted_by_source_id(tmp_path):
    a = model_page(tmp_path, "fernstudium", "<p>Das Fernstudium ist flexibel planbar.</p>")
    b = model_page(tmp_path, "duales-studium", f"<p>{DUAL}</p>")
    raws = facts.model_offer_raws("x", tmp_path)
    assert [r["source_id"] for r in raws] == sorted([a, b])
    assert {r["value"] for r in raws} == {"Fernstudium", "Duales Studium"}


def test_source_ids_filter(tmp_path):
    model_page(tmp_path, "fernstudium", "<p>Das Fernstudium ist flexibel planbar.</p>")
    b = model_page(tmp_path, "duales-studium", f"<p>{DUAL}</p>")
    assert [r["source_id"] for r in facts.model_offer_raws("x", tmp_path, [b])] == [b]


def test_sentence_split_on_line_break_and_limit(tmp_path):
    model_page(tmp_path, "duales-studium", "<p>Intro ohne Name</p><p>Dual studieren ist möglich!</p>")
    r = facts.model_offer_raws("x", tmp_path)
    assert len(r) == 1 and r[0]["quote"] == "Dual studieren ist möglich!"
    assert len(r[0]["quote"]) <= 300


def test_plant_dual_page_naming_a_sub_model_proposes_the_sub_model(tmp_path, fields):
    """PLANT (seen on wirtschaftspsychologie, 2026-12-02): the /duales-studium/ page is about
    'Duales myStudium'. The proposal must name the sub-model the sentence names, not the
    family from the URL."""
    model_page(tmp_path, "duales-studium",
               "<p>Duales myStudium Wirtschaftspsychologie | Bachelor</p>")
    raws = facts.model_offer_raws("x", tmp_path)
    assert [r["value"] for r in raws] == ["Duales myStudium"]
    assert raws[0]["model"] == "Duales myStudium"
    fact, problems = validate_fact(raws[0], fields, tmp_path, CFG, "x")
    assert problems == [] and fact["model"] == "Duales myStudium"

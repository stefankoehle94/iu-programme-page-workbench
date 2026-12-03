"""Offline checks (Stefan, 2026-12-02), written BEFORE the code: two bugs found by the page judge.

1) Promo price: a price fact must use the REGULAR price (struck through on iu.de), never the promo.
2) Value says more than the quote: study model names in a value or a model mapping need their
   own evidence in the quote.
Planted errors live in tests/planted_errors/fact_*.py; tests marked "PLANT:" must fail if the
matching check is missing.
"""
import runpy
from pathlib import Path

import pytest

from pipeline.facts import (
    load_fields,
    model_claim_problems,
    price_problems,
    struck_amounts,
    validate_fact,
)
from pipeline.fetch import write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
NOW = "2026-12-02T10:00:00Z"
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []},
       "independent_fields": {}}
QUOTE = "Vollzeit 36 Monate Höheres Lerntempo – Vollgas 351 € 399 € mtl."
PRICE_FIELD = {"key": "price"}


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


PROMO_HTML = (
    "<h3>Vollzeit</h3><p>36 Monate</p><p>Höheres Lerntempo – Vollgas</p>"
    '<span class="text-3xl font-bold">351 €</span>'
    '<span class="text-base font-bold line-through">399 €</span><span>mtl.</span>'
    "<p>Bis 05.01.2027 mit Code SOZIAL26PLUS bewerben und 2.444€ Rabatt + 1.444€ Cashback "
    "+ iPad sichern.</p>")


@pytest.fixture
def fields():
    return load_fields()


@pytest.fixture
def sources_dir(tmp_path):
    d = tmp_path / "sources"
    prog = {"programme": "x", "role": "model"}   # price is read from model/variant pages (owner_pages)
    u = "https://www.iu.de/bachelor/x/"
    write_snapshot(d, u + "preise/", page(PROMO_HTML), NOW, 1, prog)
    write_snapshot(d, u + "plain/", page("<p>Vollzeit 36 Monate Preis 359 € mtl.</p>"), NOW, 1, prog)
    write_snapshot(d, u + "two/", page("<p>Vollzeit 36 Monate 351 € oder 399 € mtl.</p>"),
                   NOW, 1, prog)
    write_snapshot(d, u + "del/", page("<p>Vollzeit <del>399 €</del> 351 € mtl.</p>"), NOW, 1, prog)
    write_snapshot(d, u + "modelle/",
                   page("<p>Du studierst in Vollzeit oder Berufsbegleitend</p>"), NOW, 1, prog)
    return d


def sid(name):
    return f"src_iu-de_bachelor_x_{name}"


def price_raw(value, quote=QUOTE, source="preise", **kw):
    r = {"field": "price", "value": value, "quote": quote, "source_id": sid(source),
         "model": "Fernstudium Vollzeit"}
    r.update(kw)
    return r


# ---- struck_amounts ----

def test_struck_amounts_reads_line_through_class(sources_dir):
    assert struck_amounts(sid("preise"), sources_dir) == {"399"}


def test_struck_amounts_reads_del_s_strike_tags(sources_dir, tmp_path):
    assert struck_amounts(sid("del"), sources_dir) == {"399"}
    d = tmp_path / "s2"
    write_snapshot(d, "https://www.iu.de/a/", page("<s>10 €</s><strike>20 €</strike>"), NOW, 1)
    assert struck_amounts("src_iu-de_a", d) == {"10", "20"}


def test_struck_amounts_empty_without_strike_through(sources_dir):
    assert struck_amounts(sid("plain"), sources_dir) == set()


def test_struck_amounts_ignores_non_struck_amounts_and_normalises(sources_dir, tmp_path):
    d = tmp_path / "s3"
    write_snapshot(d, "https://www.iu.de/b/",
                   page('<span class="line-through">1.299 €</span><span>351 €</span>'), NOW, 1)
    assert struck_amounts("src_iu-de_b", d) == {"1299"}       # thousands dot, like _numbers


# ---- price_problems ----

def test_price_promo_value_rejected(sources_dir):
    """PLANT: 351 € is the promo, 399 € (struck) is the regular price."""
    problems = price_problems(PRICE_FIELD, "351 € mtl.", QUOTE, sid("preise"), sources_dir)
    assert problems and all(p.startswith("price:") for p in problems)


def test_price_regular_value_passes(sources_dir):
    assert price_problems(PRICE_FIELD, "399 € mtl.", QUOTE, sid("preise"), sources_dir) == []


def test_price_two_amounts_none_struck_value_drops_one_rejected(sources_dir):
    problems = price_problems(PRICE_FIELD, "399 € mtl.",
                              "Vollzeit 36 Monate 351 € oder 399 € mtl.", sid("two"), sources_dir)
    assert problems and all(p.startswith("price:") for p in problems)
    assert any("regular" in p and "promo" in p for p in problems)


def test_price_two_amounts_none_struck_value_keeps_both_passes(sources_dir):
    assert price_problems(PRICE_FIELD, "351 € oder 399 € mtl.",
                          "Vollzeit 36 Monate 351 € oder 399 € mtl.", sid("two"), sources_dir) == []


def test_price_one_amount_passes(sources_dir):
    assert price_problems(PRICE_FIELD, "359 € mtl.", "Vollzeit 36 Monate Preis 359 € mtl.",
                          sid("plain"), sources_dir) == []


def test_non_price_field_has_no_price_problem(sources_dir):
    assert price_problems({"key": "duration"}, "36 Monate", QUOTE, sid("preise"), sources_dir) == []


# ---- validate_fact: promo price ----

def test_plant_promo_price_rejected_by_validate_fact(sources_dir, fields):
    """PLANT: value 351 € (promo) from the real iu.de markup."""
    r = planted("fact_promo_price")["RAW"]
    fact, problems = validate_fact(r, fields, sources_dir, CFG, programme="x")
    assert fact is None and any(p.startswith("price:") for p in problems)


def test_regular_price_accepted_with_promo_note(sources_dir, fields):
    fact, problems = validate_fact(price_raw("399 € mtl."), fields, sources_dir, CFG, "x")
    assert problems == [] and fact["value"] == "399 € mtl."
    assert "351" in fact["note"] and "351" not in fact["value"]


def test_duration_from_promo_quote_has_no_price_problem(sources_dir, fields):
    r = price_raw("36 Monate", field="duration")
    fact, problems = validate_fact(r, fields, sources_dir, CFG, "x")
    assert not any(p.startswith("price:") for p in problems)


# ---- model_claim_problems ----

def test_plant_value_names_models_quote_does_not():
    """PLANT: Teilzeit I and Teilzeit II are in the value, in neither the quote."""
    problems = model_claim_problems("Vollzeit, Teilzeit I, Teilzeit II", None,
                                    "Vollzeit oder Berufsbegleitend, 100% flexibel", None)
    assert problems and all(p.startswith("claim:") for p in problems)
    text = " ".join(problems)
    assert "Teilzeit I" in text and "Teilzeit II" in text
    assert "Vollzeit" not in text.replace("Teilzeit", "")      # Vollzeit is in the quote


def test_model_mapping_needs_own_evidence_in_quote():
    quote = "Mittleres Lerntempo – Gleichmäßigkeit 308 € 344 € mtl."
    problems = model_claim_problems("308 € mtl.", "Fernstudium Teilzeit I", quote, None)
    assert problems and all(p.startswith("claim:") for p in problems)


def test_model_named_in_quote_passes():
    quote = "Teilzeit I 48 Monate Mittleres Lerntempo – Gleichmäßigkeit 308 € 344 € mtl."
    assert model_claim_problems("308 € mtl.", "Fernstudium Teilzeit I", quote, None) == []


def test_page_model_is_the_evidence():
    assert model_claim_problems("399 € mtl.", "Duales Studium", "Preis 399 € mtl.",
                                "Duales Studium") == []


def test_page_model_of_other_model_is_no_evidence():
    assert model_claim_problems("399 € mtl.", "Duales Studium", "Preis 399 € mtl.",
                                "Fernstudium Vollzeit")


def test_alias_counts_for_canonical_model():
    assert model_claim_problems("308 €", "Fernstudium Teilzeit I", "Teilzeit 1 48 Monate 308 €",
                                None) == []


def test_teilzeit_ii_is_not_teilzeit_i():
    problems = model_claim_problems("308 €", "Fernstudium Teilzeit I", "Teilzeit II 60 Monate 250 €",
                                    None)
    assert problems and all(p.startswith("claim:") for p in problems)


def test_whole_words_only():
    assert model_claim_problems("x 1", "Fernstudium Vollzeit", "Vollzeitstudium 36 Monate", None)


def test_no_model_no_claim():
    assert model_claim_problems("359 €", None, "Preis 359 € mtl.", None) == []


def test_value_naming_only_quoted_models_passes():
    assert model_claim_problems("Vollzeit, Teilzeit I", None,
                                "Vollzeit und Teilzeit I möglich", None) == []


# ---- validate_fact: value says more than the quote ----

def test_plant_study_models_value_says_more_than_quote(sources_dir, fields):
    """PLANT: value lists Teilzeit I and II, the quote names neither."""
    r = planted("fact_value_says_more_than_quote")["RAW"]
    fact, problems = validate_fact(r, fields, sources_dir, CFG, programme="x")
    assert fact is None and any(p.startswith("claim:") for p in problems)


def test_known_good_study_models_value_matches_quote(sources_dir, fields):
    r = {"field": "study_models", "value": "Vollzeit",
         "quote": "Du studierst in Vollzeit oder Berufsbegleitend",
         "source_id": sid("modelle"), "model": None}
    fact, problems = validate_fact(r, fields, sources_dir, CFG, programme="x")
    assert problems == [] and fact


# ---- found on the real re-run (2026-12-02) ----

def test_value_with_promo_and_regular_keeps_only_regular(sources_dir, fields):
    """The extractor lists both amounts as shown; the struck one is the regular price, so the
    value becomes the regular price only and the promo is a note (never on the page)."""
    fact, problems = validate_fact(price_raw("351 € 399 € mtl."), fields, sources_dir, CFG, "x")
    assert problems == []
    assert "399" in fact["value"] and "351" not in fact["value"]
    assert "351" in fact["note"] and fact["value_as_proposed"] == "351 € 399 € mtl."


def test_plant_promo_kept_next_to_unknown_regular_still_rejected(sources_dir, fields):
    """PLANT: a value with the promo AND an amount that is not the struck price -> rejected."""
    fact, problems = validate_fact(price_raw("351 € 2.444 € mtl.", quote=QUOTE + " Bis 05.01.2027 "
                                             "mit Code SOZIAL26PLUS bewerben und 2.444€ Rabatt"),
                                   fields, sources_dir, CFG, "x")
    assert fact is None and any(p.startswith("price:") for p in problems)


def test_inflected_model_name_counts_as_evidence():
    """"im Dualen Studium oder im Dualen myStudium" names both dual models."""
    q = "Im Dualen Studium oder im Dualen myStudium"
    assert model_claim_problems("Duales Studium, Duales myStudium", None, q, None) == []


def test_plant_state_recognition_inside_practice_is_external_claim(fields):
    """PLANT: 'für die staatliche Anerkennung' is an outside-world claim in an IU field."""
    from pipeline.facts import external_claim_problems
    practice = next(f for f in fields if f["key"] == "practice")
    assert external_claim_problems(practice, "Praktikum von 100 Tagen für die staatliche Anerkennung")

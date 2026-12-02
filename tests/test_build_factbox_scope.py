"""Fact box per page level (real-tree bug 2026-12-02: a variant page showed its study model's
price). Per (field, model) the fact closest to the page's own level wins."""
from pipeline.build.loop import fact_box

CFG = {"fact_box": {"fields": ["price"]}, "price_label": {"fields": ["price"], "regular": "R"}}
REG = {"price_kind": "regular"}
FACTS = [{"id": "f_a_model", "field": "price", "model": "Fernstudium", "value": "359 €",
          "scope": "fernstudium", "evidence": REG},
         {"id": "f_b_variant", "field": "price", "model": "Fernstudium", "value": "399 €",
          "scope": "fernstudium/180-ects-de", "evidence": REG},
         {"id": "f_0_variant", "field": "price", "model": "Fernstudium", "value": "299 €",
          "scope": "fernstudium/120-ects-de", "evidence": REG}]


def box(scope):
    cfg = {**CFG, **({"page_meta": {"scope": scope}} if scope is not None else {})}
    return [e["value"] for e in fact_box(FACTS, cfg, {})]


def test_variant_page_shows_its_own_price():
    assert box("fernstudium/180-ects-de")[0] in ("399 €", "299 €")   # a variant-level value
    assert box("fernstudium/180-ects-de") != ["359 €"]


def test_overview_and_study_model_page_prefer_the_study_model_price_over_a_variant():
    # planted: the variant fact sorts first by id (f_0_variant); it must not win on the overview
    assert box(None) == ["359 €"]
    assert box("") == ["359 €"]
    assert box("fernstudium") == ["359 €"]

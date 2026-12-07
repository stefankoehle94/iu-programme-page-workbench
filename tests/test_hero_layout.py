"""The hero's reading order (the user's hero guide, 2026-12-07): eyebrow, H1, one subheadline,
buttons, one small line from a fact, proof; the long fact sentences come after. Offline."""
import pytest
from bs4 import BeautifulSoup

from pipeline.build import blocks as B
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx


def fact(i, field, value, model=None):
    return {"id": i, "field": field, "value": value, "model": model}


def test_award_year_is_not_said_twice():
    hero = B.build_hero([fact("a", "award", {"name": "Award Top Hochschule 2026", "year": "2026"})])
    assert [p["label"] for p in hero["proof"]] == ["Award Top Hochschule 2026"]
    other = B.build_hero([fact("a", "award", {"name": "Top Fernhochschule", "year": "2026"})])
    assert other["proof"][0]["label"] == "Top Fernhochschule 2026"


def test_note_under_the_buttons_comes_from_the_trial_month_fact():
    f = fact("t", "trial_month", "Starte heute & teste uns 1 Monat unverbindlich", "Fernstudium")
    assert B.build_hero([f])["note"] == {"text": "Fernstudium: 1 Monat unverbindlich testen",
                                          "fact_id": "t"}


def test_no_note_without_a_usable_trial_fact():
    assert "note" not in B.build_hero([])
    assert "note" not in B.build_hero([fact("t", "trial_month", "Teste uns", "Fernstudium")])
    # a value that excludes models and names none of its own is not turned into a promise
    assert "note" not in B.build_hero([fact(
        "t", "trial_month", "1 Monat kostenlos testen (ausgenommen Duales Studium)", "Duales Studium")])


def test_note_is_judged_and_dropped_like_any_block_value():
    page = {"hero": {"note": {"text": "Fernstudium: 1 Monat unverbindlich testen", "fact_id": "t"}}}
    assert [(j, w) for j, w, _ in B.block_values(page)] == [("note:t", "hero")]
    B.drop_rejected(page, {"t"})
    assert "note" not in page["hero"]


def _hero_page():
    page = fx.good_page()
    page["h1_subline"] = "Bachelor · B.A."
    page["hero"] = {"hook": {"text": "Menschen unterstützen."},
                    "chips": [{"label": "Abschluss", "value": "Bachelor of Arts", "fact_ids": ["d"]},
                              {"label": "Dauer", "value": "ab 36 Monaten", "fact_ids": ["u"]}],
                    "proof": [{"kind": "award", "fact_id": "a", "label": "Top Hochschule 2026"}],
                    "note": {"text": "Fernstudium: 1 Monat unverbindlich testen", "fact_id": "t"}}
    return page


def _hero():
    html = render(_hero_page(), fx.facts_by_id(), {}, build_cfg=fx.legacy_build_cfg())
    return BeautifulSoup(html, "html.parser").find("section", attrs={"data-section": "hero"})


def test_reading_order():
    hero = _hero()
    marks = [hero.find(class_="h1-subline"), hero.find("h1"), hero.find(attrs={"data-hook": True}),
             hero.find(attrs={"data-cta": "primary"}), hero.find(attrs={"data-hero-note": True}),
             hero.find(attrs={"data-proof": True}), hero.find(attrs={"data-sentence-id": True})]
    assert all(marks)
    order = list(hero.descendants)
    positions = [next(i for i, el in enumerate(order) if el is m) for m in marks]
    assert positions == sorted(positions)


@pytest.mark.parametrize("value", [
    "36 Monate Studium, den ersten Monat kostenlos testen",
    "Bis zu 3 Monate kostenlos",
    "1 Monat, nicht kostenlos",
    "1 Monat kostenlos, außer im Dualen Studium",
    "1 Monat kostenlos nur bis zum 31.12.",
])
def test_plant_a_trial_value_with_conditions_makes_no_note(value):
    assert "note" not in B.build_hero([fact("t", "trial_month", value, "Fernstudium")])


def test_degree_chip_stays_when_it_is_the_only_chip():
    page = _hero_page()
    page["hero"]["chips"] = page["hero"]["chips"][:1]
    html = render(page, fx.facts_by_id(), {}, build_cfg=fx.legacy_build_cfg())
    assert BeautifulSoup(html, "html.parser").find(attrs={"data-chips": True})


def test_degree_chip_is_not_repeated_under_the_eyebrow():
    chips = _hero().find(attrs={"data-chips": True}).get_text(" ", strip=True)
    assert "Dauer" in chips and "Abschluss" not in chips

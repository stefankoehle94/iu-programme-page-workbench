"""Holes found by code review (2026-12-02): every path to an accepted fact runs the same gates."""
import pytest

from pipeline.fact_decide import auto_decide, proof
from pipeline.facts import (_euros, external_claim_problems, load_fields, marketing_problems,
                            merge_with_previous, validate_fact)
from pipeline.fetch import write_snapshot

NOW = "2026-12-01T10:00:00Z"
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["akkreditierungsrat.de"]}},
       "blocked": {"domains": []}, "independent_fields": {"akkreditierungsrat.de": ["accreditation"]}}
FIELDS = load_fields()
BY = {f["key"]: f for f in FIELDS}
PROMO = ('<h3>Vollzeit</h3><p>36 Monate</p><span>351 €</span>'
         '<span class="line-through">399 €</span><span>mtl.</span>')


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


@pytest.fixture
def sd(tmp_path):
    d = tmp_path / "s"
    prog = {"programme": "x", "role": "hub"}
    write_snapshot(d, "https://www.iu.de/bachelor/x/preise/", page(PROMO), NOW, 1, prog)
    write_snapshot(d, "https://www.iu.de/bachelor/x/geld/",
                   page("<p>Vollzeit: Förderung per BAföG und Praxisvergütung.</p>"), NOW, 1, prog)
    write_snapshot(d, "https://akkreditierungsrat.de/r/x/",
                   page("<p>Der Studiengang ist akkreditiert bis 2030.</p>"), NOW, 2,
                   {"role": "independent", "for_programme": "x"})
    return d


P = "src_iu-de_bachelor_x_preise"


def raw(**kw):
    r = {"field": "price", "value": "399 € mtl.", "model": "Fernstudium Vollzeit",
         "quote": "Vollzeit 36 Monate 351 € 399 € mtl.", "source_id": P}
    r.update(kw)
    return r


def test_plant_trim_cannot_bring_back_a_promo(sd):
    """PLANT: value '351 € monatlich' has an extra word -> trim would set value = quote with the
    promo inside. It must be rejected, never accepted."""
    f = {**raw(value="351 € monatlich"), "id": "a", "risk": "high", "tier": 1,
         "programme": "x", "status": "auto_accepted"}
    doc, _ = auto_decide({"programme": "x", "facts": [f], "rejected": []}, FIELDS, sd, "B.A.", [])
    assert doc["facts"][0]["status"] == "rejected"


def test_plant_trim_cannot_bring_back_an_external_claim(sd):
    """PLANT: funding value with an extra word; the quote names BAföG -> reject, not trim."""
    f = {"id": "b", "field": "funding", "value": "Praxisvergütung zusätzlich gezahlt",
         "quote": "Förderung per BAföG und Praxisvergütung", "model": None, "risk": "low",
         "tier": 1, "programme": "x", "source_id": "src_iu-de_bachelor_x_geld",
         "status": "auto_accepted"}
    doc, _ = auto_decide({"programme": "x", "facts": [f], "rejected": []}, FIELDS, sd, "B.A.", [])
    assert doc["facts"][0]["status"] == "rejected"


def test_proof_has_promo_row(sd):
    p = {c["check"]: c for c in proof({**raw(value="351 € 399 € mtl."), "programme": "x"}, sd)}
    assert "no promo price" in p


def test_plant_carried_over_promo_dropped_by_merge(sd):
    """PLANT: an old approved price with the promo must not survive a merge."""
    old = {"facts": [{**raw(value="351 € mtl."), "id": "o", "status": "approved",
                      "decided_by": "user", "tier": 1, "risk": "high"}]}
    out = merge_with_previous({"facts": [], "rejected": []}, old, FIELDS, [], CFG, sources_dir=sd)
    assert not [f for f in out["facts"] if f["id"] == "o"]


def test_plant_regate_uses_current_source_not_stored_url(sd):
    """PLANT: accreditation fact whose source_id now points to an IU page, stale url kept."""
    old = {"facts": [{"id": "acc", "field": "accreditation", "value": "akkreditiert",
                      "quote": "Vollzeit: Förderung per BAföG", "model": None, "status": "approved",
                      "decided_by": "user", "tier": 2, "risk": "high",
                      "url": "https://akkreditierungsrat.de/r/x/",
                      "source_id": "src_iu-de_bachelor_x_geld"}]}
    out = merge_with_previous({"facts": [], "rejected": []}, old, FIELDS, [], CFG, sources_dir=sd)
    assert not [f for f in out["facts"] if f["id"] == "acc"]


def test_plant_one_amount_quote_on_page_with_struck_price(sd):
    """PLANT: quote holds only the promo amount; the page strikes the regular price."""
    fact, problems = validate_fact(raw(value="351 € mtl.", quote="351 € 399 € mtl.".split(" 399")[0]),
                                   FIELDS, sd, CFG, "x")
    assert fact is None and any(p.startswith("price:") for p in problems)


def test_plant_price_without_model_rejected(sd):
    fact, problems = validate_fact(raw(model=None, value="399 € mtl.",
                                       quote="351 € 399 € mtl."), FIELDS, sd, CFG, "x")
    assert fact is None and any("model" in p for p in problems)


def test_promo_cut_rebuilds_value():
    from pipeline.facts import _rebuild_price
    assert _rebuild_price("nur 351 € statt 399 € mtl.", {"399"}) == "399 € mtl."


@pytest.mark.parametrize("text,amounts", [("351,- € 399,- €", {"351", "399"}),
                                          ("351,– € und € 399", {"351", "399"}),
                                          ("399 eur", {"399"})])
def test_euro_formats(text, amounts):
    assert _euros(text) == amounts


@pytest.mark.parametrize("text", ["die besten Chancen", "ideale Wahl", "optimale Betreuung",
                                  "einzigartige Lernwelt", "führenden Anbieter",
                                  "garantierte Zulassung", "Nr.1 im Fernstudium", "100 Prozent online"])
def test_plant_inflected_marketing(text):
    assert marketing_problems(text, "")


def test_known_good_plain_words_are_not_marketing():
    assert marketing_problems("Du kannst Prüfungen online bestehen", "") == []


@pytest.mark.parametrize("text", ["Gehälter ab 3.000 €", "staatlich anerkannten Abschluss",
                                  "Studienkredite möglich", "akkreditierte Hochschule"])
def test_plant_inflected_external_words(text):
    assert external_claim_problems(BY["funding"], text)

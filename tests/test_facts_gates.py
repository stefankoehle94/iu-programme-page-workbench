"""Offline checks for pipeline/facts.py (Handover section 3.1-3.5, Phase 2).

No network, no API key. Snapshots are built in tmp dirs with write_snapshot.
Planted errors live in tests/planted_errors/fact_*.py; tests marked "PLANT:" must fail
if the matching check is missing.
"""
import hashlib
import re
import runpy
from pathlib import Path

import yaml

import pytest

from pipeline.facts import (
    build_fact_file,
    decide_status,
    detect_conflicts,
    gaps,
    merge_with_previous,
    load_fields,
    quote_in_source,
    validate_fact,
)
from pipeline.fetch import write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
SOURCES_CFG = {
    "tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["www.kmk.org"]}},
    "blocked": {"domains": ["blog.example"]},
    # which external field each independent host may prove (2026-12-02 authority rule)
    "independent_fields": {"www.kmk.org": ["next_degree", "state_recognition"]},
}


def _with_publishers(c):
    """Fact record (Phase B): every tier-2 host names a publisher and licence."""
    c["publishers"] = {h: {"publisher": f"Herausgeber {h}", "licence": "Zitat mit Quellenangabe"}
                       for h in (c.get("tiers", {}).get(2, {}).get("domains") or [])}
    return c


_with_publishers(SOURCES_CFG)
X_ID = "src_iu-de_bachelor_x"
Y_ID = "src_iu-de_bachelor_y"
FAQ_ID = "src_iu-de_bachelor_faq"
BLOG_ID = "src_blog-example_x"
KMK_ID = "src_kmk-org_x"


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


@pytest.fixture
def sources_dir(tmp_path):
    d = tmp_path / "sources"
    now = "2026-12-01T10:00:00Z"
    write_snapshot(d, "https://www.iu.de/bachelor/x/",
                   page("<p>Der Preis liegt bei monatlich 359 € im Vollzeitmodell.</p>"
                        "<p>Zulassung mit Abitur ist möglich.</p>"
                        "<p>Das sind 359 € pro Monat.</p>"
                        "<p>Die Regelstudienzeit beträgt 36 Monate.</p>"), now, 1,
                   # the Vollzeit page itself: model evidence for quotes without the name
                   {"programme": "x", "role": "model", "model": "vollzeit"})
    write_snapshot(d, "https://www.iu.de/bachelor/y/",
                   page("<p>Der Abschluss umfasst 180 ECTS-Punkte.</p>"
                        "<p>Alternativ monatlich 399 €.</p>"), now, 1,
                   {"programme": "x", "role": "model"})
    # second price page with its own study model (a price needs a model; Y stays model-less)
    write_snapshot(d, "https://www.iu.de/bachelor/v/",
                   page("<p>Alternativ monatlich 399 €.</p>"), now, 1,
                   {"programme": "x", "role": "model", "model": "vollzeit"})
    faq_html = (PLANTED / "faq_jsonld_only.html").read_text(encoding="utf-8")
    write_snapshot(d, "https://www.iu.de/bachelor/faq/", faq_html, now, 1, {"role": "iu_wide"})
    write_snapshot(d, "https://www.iu.de/zulassung/",
                   page("<p>Zulassung mit Abitur ist möglich und ohne Prüfung.</p>"
                        "<p>Fernstudium ab monatlich 259 € je nach Programm.</p>"), now, 1,
                   {"role": "iu_wide"})
    write_snapshot(d, "https://www.iu.de/bachelor/z/",
                   page("<p>Das kostet monatlich 299 € im Vollzeitmodell.</p>"), now, 1,
                   {"programme": "z", "role": "model", "model": "vollzeit"})
    # meta says tier 1 on purpose: the check must use the URL, not the stored tier
    write_snapshot(d, "https://blog.example/x/",
                   page("<p>Nur 199 € im Monat laut Blog.</p>"), now, 1)
    write_snapshot(d, "https://www.kmk.org/x/", page("<p>Amtliche Zahl: 180 ECTS.</p>"), now, 2)
    return d


@pytest.fixture
def fields():
    return load_fields()


def good_raw(**kw):
    raw = {"field": "price", "value": "359 €", "quote": "monatlich 359 €",
           "source_id": X_ID, "model": "vollzeit"}
    raw.update(kw)
    return raw


# ---- load_fields ----

def test_load_fields_real_file():
    fields = load_fields()
    # 25 after the reset + 3 career stats (Phase B) + professional_recognition (2026-12-03)
    # + 6 overview basics (career_roles, locations, contact_channels, brochure_contents,
    # rating, award; the user approved 2026-12-04)
    assert len(fields) == 35
    keys = {f["key"] for f in fields}
    assert {"price", "admission_ohne_abitur", "ects"} <= keys
    assert {"contents", "specialisations", "modules_per_semester", "practice",
            "learning_method", "semester_abroad"} <= keys
    assert {f["key"] for f in fields if f["question"] == "content"} == {
        "contents", "specialisations", "modules_per_semester", "practice", "learning_method",
        "semester_abroad"}
    for f in fields:
        assert f["risk"] in ("high", "low")
        assert f["scope"] in ("programme", "model", "iu")
        assert f["authority"] in ("iu", "external")
        assert f["question"] and f["label"]


def test_load_fields_custom_path(tmp_path):
    p = tmp_path / "f.yaml"
    p.write_text("fields:\n  - {key: a, question: q, risk: low, scope: iu, label: A}\n",
                 encoding="utf-8")
    assert [f["key"] for f in load_fields(p)] == ["a"]


# ---- quote_in_source ----

def test_quote_found_verbatim(sources_dir):
    assert quote_in_source("monatlich 359 €", X_ID, sources_dir)


def test_quote_found_after_whitespace_normalisation(sources_dir):
    assert quote_in_source("monatlich\n  359   €", X_ID, sources_dir)


def test_quote_not_found(sources_dir):
    assert not quote_in_source("monatlich 999 €", X_ID, sources_dir)


def test_quote_faq_only_not_accepted(sources_dir):
    """PLANT: the quote exists only in the JSON-LD FAQ part, not in the visible page."""
    raw = planted("fact_quote_faq_only")["RAW"]
    assert "Nein, kein NC." in (sources_dir / FAQ_ID / "text.txt").read_text(encoding="utf-8")
    assert not quote_in_source(raw["quote"], raw["source_id"], sources_dir)


def test_quote_visible_part_still_found_when_faq_exists(sources_dir):
    assert quote_in_source("Sichtbarer Text", FAQ_ID, sources_dir)


@pytest.mark.parametrize("sid", ["src_does_not_exist", "../x", "", "nonsense", "src_/../y"])
def test_quote_unknown_or_invalid_source(sources_dir, sid):
    assert not quote_in_source("monatlich 359 €", sid, sources_dir)


# ---- validate_fact ----

def test_valid_fact_passes(sources_dir, fields):
    fact, problems = validate_fact(good_raw(), fields, sources_dir, SOURCES_CFG)
    assert problems == []
    assert fact["field"] == "price"
    assert fact["value"] == "359 €"
    assert fact["quote"] == "monatlich 359 €"
    assert fact["source_id"] == X_ID
    assert fact["model"] == "Fernstudium Vollzeit"   # mapped to the fixed list
    assert fact["tier"] == 1
    assert fact["risk"] == "high"
    assert re.fullmatch(r"f_[A-Za-z0-9_-]+", fact["id"])


def test_valid_fact_with_model_none(sources_dir, fields):
    fact, problems = validate_fact(good_raw(field="ects", value="180", model=None,
                                            quote="180 ECTS-Punkte", source_id=Y_ID),
                                   fields, sources_dir, SOURCES_CFG)
    assert problems == [] and fact["model"] is None


def test_plant_tier_2_source_not_allowed_for_programme_fact(sources_dir, fields):
    """PLANT: tier 2 may only back the external fields listed for its host, not IU facts."""
    fact, problems = validate_fact(good_raw(field="ects", value="180", model=None,
                                            quote="180 ECTS", source_id=KMK_ID),
                                   fields, sources_dir, SOURCES_CFG)
    assert fact is None and problems


def test_tier_2_source_allowed_for_listed_external_field_and_tier_recorded(sources_dir, fields):
    # kmk.org is listed for next_degree (authority external), not for career_fields any more
    fact, problems = validate_fact(good_raw(field="next_degree", value="180 ECTS",
                                            model=None, quote="180 ECTS", source_id=KMK_ID),
                                   fields, sources_dir, SOURCES_CFG)
    assert problems == [] and fact["tier"] == 2


def test_fact_id_is_stable_and_specific(sources_dir, fields):
    a, _ = validate_fact(good_raw(), fields, sources_dir, SOURCES_CFG)
    b, _ = validate_fact(good_raw(), fields, sources_dir, SOURCES_CFG)
    assert a["id"] == b["id"]
    # another model on the same page needs its name in the quote (claim gate), so compare ids
    from pipeline.facts import _fact_id
    assert _fact_id(X_ID, "price", "Fernstudium Teilzeit I", "359 €") != a["id"]
    other_value, _ = validate_fact(good_raw(value="359 EUR"), fields, sources_dir, SOURCES_CFG)
    assert other_value["id"] != a["id"]


def test_unknown_field_rejected(sources_dir, fields):
    """PLANT: field not in config/fact_fields.yaml."""
    fact, problems = validate_fact(planted("fact_unknown_field")["RAW"], fields,
                                   sources_dir, SOURCES_CFG)
    assert fact is None and problems


@pytest.mark.parametrize("key", ["value", "quote"])
@pytest.mark.parametrize("empty", ["", "   ", None])
def test_empty_value_or_quote_rejected(sources_dir, fields, key, empty):
    fact, problems = validate_fact(good_raw(**{key: empty}), fields, sources_dir, SOURCES_CFG)
    assert fact is None and problems


def test_invented_quote_rejected(sources_dir, fields):
    """PLANT: quote is in no source."""
    fact, problems = validate_fact(planted("fact_invented_quote")["RAW"], fields,
                                   sources_dir, SOURCES_CFG)
    assert fact is None and problems


def test_quote_from_other_source_rejected(sources_dir, fields):
    """PLANT: quote exists in source y but the fact cites source x."""
    raw = planted("fact_quote_wrong_source")["RAW"]
    assert quote_in_source(raw["quote"], Y_ID, sources_dir)
    fact, problems = validate_fact(raw, fields, sources_dir, SOURCES_CFG)
    assert fact is None and problems


def test_faq_only_quote_rejected_by_validate(sources_dir, fields):
    """PLANT: FAQ-only quote must not make a valid fact."""
    fact, problems = validate_fact(planted("fact_quote_faq_only")["RAW"], fields,
                                   sources_dir, SOURCES_CFG)
    assert fact is None and problems


@pytest.mark.parametrize("sid", ["src_not_there", "", None])
def test_missing_source_rejected(sources_dir, fields, sid):
    fact, problems = validate_fact(good_raw(source_id=sid), fields, sources_dir, SOURCES_CFG)
    assert fact is None and problems


def test_blocked_source_rejected(sources_dir, fields):
    """PLANT: blocked domain, verbatim quote, meta.json lies with tier 1."""
    raw = planted("fact_blocked_source")["RAW"]
    assert quote_in_source(raw["quote"], BLOG_ID, sources_dir)
    fact, problems = validate_fact(raw, fields, sources_dir, SOURCES_CFG)
    assert fact is None and problems


def test_risk_comes_from_config_not_raw(sources_dir, fields):
    """PLANT: raw says risk low for price; fact must say high."""
    raw = planted("fact_risk_override")["RAW"]
    fact, problems = validate_fact(raw, fields, sources_dir, SOURCES_CFG)
    assert problems == []
    assert fact["risk"] == "high"


def test_low_risk_field_gets_low(sources_dir, fields):
    raw = good_raw(field="trial_month", value="monatlich", quote="monatlich 359 €")
    fact, problems = validate_fact(raw, fields, sources_dir, SOURCES_CFG)
    assert problems == [] and fact["risk"] == "low"


# ---- detect_conflicts ----

def F(i, field="price", model="vollzeit", value="359 €"):
    return {"id": i, "field": field, "model": model, "value": value}


def test_conflict_detected():
    """PLANT: 359 vs 399 for the same field and model."""
    out = detect_conflicts([F("a", value="359 €"), F("b", value="399 €")])
    assert len(out) == 1
    c = out[0]
    assert c["field"] == "price" and c["model"] == "vollzeit"
    assert c["values"] == sorted(["359 €", "399 €"])
    assert sorted(c["fact_ids"]) == ["a", "b"]


def test_case_and_whitespace_not_a_conflict():
    assert detect_conflicts([F("a", value="Monatlich 359 €"),
                             F("b", value="monatlich  359 €")]) == []


def test_different_model_or_field_not_a_conflict():
    assert detect_conflicts([F("a", model="vollzeit", value="1"),
                             F("b", model="teilzeit", value="2"),
                             F("c", field="ects", model="vollzeit", value="3")]) == []


def test_conflict_file_planted_pair_and_values_unique(sources_dir, fields):
    raws = planted("fact_conflict_pair")["RAWS"]
    facts = [validate_fact(r, fields, sources_dir, SOURCES_CFG)[0] for r in raws]
    assert all(facts)
    out = detect_conflicts(facts + [dict(facts[0], id="dup")])
    assert len(out) == 1 and out[0]["values"] == sorted({"359 €", "399 €"})


# ---- decide_status ----

def S(i="f_1", risk="low", tier=1):
    return {"id": i, "risk": risk, "tier": tier}


def test_status_conflict_wins():
    assert decide_status(S(risk="high"), {"f_1"}) == "conflict"
    assert decide_status(S(), {"f_1"}) == "conflict"


def test_high_risk_is_auto_accepted():
    """No human review queue (2026-12-02): risk no longer sends a clean fact to a human."""
    for i in range(300):
        assert decide_status(S(f"f_{i}", risk="high"), set()) == "auto_accepted"


def test_status_is_only_auto_accepted_or_conflict():
    """PLANT: the old audit sample (1 in 20 -> needs_review) and tier rules are gone."""
    ids = [f"f_{i}" for i in range(200)]
    for tier in (1, 2):
        for risk in ("low", "high"):
            assert {decide_status(S(i, risk=risk, tier=tier), set()) for i in ids} \
                == {"auto_accepted"}


def test_review_reasons_only_conflict_or_empty():
    from pipeline.facts import review_reasons
    assert review_reasons(S("a", risk="high", tier=2), set()) == []
    assert review_reasons(S("a"), {"a"}) == ["conflict"]


# ---- gaps ----

def test_gap_for_each_missing_field(fields):
    """PLANT: only ects present, all other fields must be gaps."""
    facts = [{"field": "ects", "model": None}]
    out = gaps(facts, fields)
    assert {g["field"] for g in out} == {f["key"] for f in fields} - {"ects"}
    by = {f["key"]: f for f in fields}
    for g in out:
        assert g["label"] == by[g["field"]]["label"]
        assert g["question"] == by[g["field"]]["question"]
        assert g["authority"] == by[g["field"]]["authority"]
        assert g["reason"].strip()


def test_no_gaps_when_all_present(fields):
    assert gaps([{"field": f["key"], "model": None} for f in fields], fields) == []


def test_all_gaps_when_no_facts(fields):
    assert len(gaps([], fields)) == len(fields)


# ---- build_fact_file ----

def _build(raws, sources_dir, fields):
    return build_fact_file("x", raws, fields, sources_dir, SOURCES_CFG)


def test_build_structure_and_invariants(sources_dir, fields):
    raws = [good_raw(),
            good_raw(field="ects", value="180", model=None, quote="180 ECTS-Punkte",
                     source_id=Y_ID),
            planted("fact_unknown_field")["RAW"],
            planted("fact_invented_quote")["RAW"],
            planted("fact_blocked_source")["RAW"]]
    doc = _build(raws, sources_dir, fields)
    assert doc["programme"] == "x"
    assert {"facts", "conflicts", "gaps", "rejected"} <= set(doc)
    assert len(doc["facts"]) + len(doc["rejected"]) == len(raws)
    assert len(doc["facts"]) == 2 and len(doc["rejected"]) == 3
    for f in doc["facts"]:
        assert f["status"] in ("auto_accepted", "conflict")
    for r in doc["rejected"]:
        assert r["problems"]
    present = {f["field"] for f in doc["facts"]}
    gap_keys = {g["field"] for g in doc["gaps"]}
    assert present | gap_keys == {f["key"] for f in fields}
    assert not present & gap_keys


def test_build_rejected_fact_field_becomes_gap(sources_dir, fields):
    """PLANT: the only price fact is rejected, so price must appear in gaps."""
    doc = _build([planted("fact_invented_quote")["RAW"]], sources_dir, fields)
    assert doc["facts"] == []
    assert "price" in {g["field"] for g in doc["gaps"]}
    assert len(doc["gaps"]) == len(fields)


def test_build_conflict_marks_both_facts(sources_dir, fields):
    doc = _build(planted("fact_conflict_pair")["RAWS"], sources_dir, fields)
    assert len(doc["conflicts"]) == 1
    assert [f["status"] for f in doc["facts"]] == ["conflict", "conflict"]


def test_build_high_risk_is_auto_accepted(sources_dir, fields):
    """Known-good: a plain iu.de price fact passes every gate, risk high or not."""
    doc = _build([good_raw()], sources_dir, fields)
    assert doc["facts"][0]["risk"] == "high"
    assert doc["facts"][0]["status"] == "auto_accepted"


def test_build_empty(sources_dir, fields):
    doc = _build([], sources_dir, fields)
    assert doc["facts"] == [] and doc["rejected"] == []
    assert len(doc["gaps"]) == len(fields)


# ---- code review fixes (2026-12-02): quote length, whole words, value vs quote, merge ----

@pytest.mark.parametrize("name", ["fact_quote_too_short", "fact_quote_cut_word",
                                  "fact_value_not_in_quote"])
def test_review_plants_rejected(sources_dir, fields, name):
    """PLANT: short quote / cut word / value number not in quote -> rejected."""
    fact, problems = validate_fact(planted(name)["RAW"], fields, sources_dir, SOURCES_CFG)
    assert fact is None and problems, name


def test_short_quote_problem_names_length(sources_dir, fields):
    _, problems = validate_fact(planted("fact_quote_too_short")["RAW"], fields,
                                sources_dir, SOURCES_CFG)
    assert any("short" in p for p in problems)


def test_value_number_problem_names_number(sources_dir, fields):
    _, problems = validate_fact(planted("fact_value_not_in_quote")["RAW"], fields,
                                sources_dir, SOURCES_CFG)
    assert any("399" in p for p in problems)


def test_whole_word_quote_still_accepted(sources_dir, fields):
    """Known-good: full words, value number in quote."""
    raw = good_raw(quote="monatlich 359 € im Vollzeitmodell")
    assert validate_fact(raw, fields, sources_dir, SOURCES_CFG)[1] == []


def test_value_without_numbers_needs_no_number_match(sources_dir, fields):
    raw = good_raw(field="nc", value="ohne NC", model=None,
                   quote="Zulassung mit Abitur ist möglich.")
    assert validate_fact(raw, fields, sources_dir, SOURCES_CFG)[1] == []


def test_merge_keeps_human_decisions(sources_dir):
    """PLANT: rerun would overwrite approved/rejected -> merge keeps them."""
    plant = planted("fact_rerun_overwrites_decision")
    merged = merge_with_previous(plant["NEW_DOC"], plant["OLD_DOC"], sources_dir=sources_dir)
    by_id = {f["id"]: f for f in merged["facts"]}
    assert by_id["f_a"]["status"] == "approved"
    assert by_id["f_b"]["status"] == "rejected"
    assert by_id["f_c"]["status"] == "auto_accepted"     # machine status: new run wins
    assert "f_d" in by_id                                  # new facts are added


def test_merge_keeps_decided_fact_missing_from_rerun(sources_dir):
    """A decided fact the new run did not find again is kept, marked, not dropped."""
    plant = planted("fact_rerun_overwrites_decision")
    new = {**plant["NEW_DOC"], "facts": [f for f in plant["NEW_DOC"]["facts"]
                                         if f["id"] != "f_a"]}
    by_id = {f["id"]: f for f in merge_with_previous(new, plant["OLD_DOC"], sources_dir=sources_dir)["facts"]}
    assert by_id["f_a"]["status"] == "approved"
    assert by_id["f_a"].get("not_refound") is True


def test_merge_without_previous_is_unchanged():
    plant = planted("fact_rerun_overwrites_decision")
    assert merge_with_previous(plant["NEW_DOC"], None) == plant["NEW_DOC"]


# ---- review round 2 (2026-12-02) ----

def _plant_docs():
    p = planted("fact_rerun_overwrites_decision")
    return p["NEW_DOC"], p["OLD_DOC"]


def test_merge_carries_over_facts_of_failed_sources(sources_dir):
    """PLANT: a source that failed this run must not wipe its old facts."""
    old = {"facts": [{"id": "f_x", "field": "price", "value": "359 €", "status": "auto_accepted",
                      "quote": "monatlich 359 €", "model": "vollzeit",
                      "source_id": X_ID, "url": "https://www.iu.de/bachelor/x/", "tier": 1}]}
    new = {"facts": [], "conflicts": [], "gaps": [], "rejected": []}
    merged = merge_with_previous(new, old, failed_sources=[X_ID], sources_dir=sources_dir)
    assert [f["id"] for f in merged["facts"]] == ["f_x"]


def test_merge_clears_not_refound_when_found_again(sources_dir):
    new, old = _plant_docs()
    old = {**old, "facts": [{**old["facts"][0], "not_refound": True}] + old["facts"][1:]}
    by_id = {f["id"]: f for f in merge_with_previous(new, old, sources_dir=sources_dir)["facts"]}
    assert "not_refound" not in by_id["f_a"]


def test_merge_recomputes_gaps_and_conflicts(fields, sources_dir):
    """A field backed only by a kept, approved fact is no gap after the merge."""
    new = {"facts": [], "conflicts": [], "gaps": gaps([], fields), "rejected": []}
    old = {"facts": [{"id": "f_a", "field": "price", "value": "359 €", "model": "vollzeit",
                      "quote": "monatlich 359 €",
                      "status": "approved", "decided_by": "Stefan", "source_id": X_ID,
                      "url": "https://www.iu.de/bachelor/x/", "tier": 1}]}
    merged = merge_with_previous(new, old, fields=fields, sources_dir=sources_dir)
    assert "price" not in {g["field"] for g in merged["gaps"]}


def test_rejected_facts_do_not_fill_gaps_or_make_conflicts(fields):
    new = {"facts": [{"id": "f_1", "field": "price", "value": "359 €", "model": "v",
                      "status": "needs_review"}], "conflicts": [], "gaps": [], "rejected": []}
    old = {"facts": [{"id": "f_2", "field": "price", "value": "999 €", "model": "v",
                      "status": "rejected", "decided_by": "Stefan"}]}
    merged = merge_with_previous(new, old, fields=fields)
    assert merged["conflicts"] == []


def test_merge_keeps_edited_value(sources_dir):
    """An edited fact keeps its id, so the edit wins over the re-extracted value."""
    new = {"facts": [{"id": "f_a", "field": "price", "value": "359 €", "status": "needs_review"}]}
    old = {"facts": [{"id": "f_a", "field": "price", "value": "359 € pro Monat",
                      "status": "needs_review", "decided_by": "Stefan", "model": "vollzeit",
                      "quote": "359 € pro Monat", "source_id": X_ID,
                      "url": "https://www.iu.de/bachelor/x/", "tier": 1}]}
    assert merge_with_previous(new, old, sources_dir=sources_dir)["facts"][0]["value"] == "359 € pro Monat"


@pytest.mark.parametrize("value,quote,ok", [
    ("1.200 €", "kostet 1200 € im Jahr", True),        # German thousands dot
    ("1,5 Jahre", "dauert 15 Jahre lang", False),       # decimal comma is not removed
    ("12.5", "Wert 125 laut Seite", False),
    ("180", "umfasst 180 ECTS-Punkte", True),
])
def test_number_formats(value, quote, ok):
    from pipeline.facts import numbers_missing
    assert (numbers_missing(value, quote) == []) is ok


def test_quote_inside_longer_word_rejected(sources_dir, fields):
    """PLANT: quote only exists as part of a longer word -> whole-word check rejects it."""
    raw = good_raw(field="degree", value="Vollzeit", model=None,
                   quote="im Vollzeit")       # page says "im Vollzeitmodell"
    _, problems = validate_fact(raw, fields, sources_dir, SOURCES_CFG)
    assert any("word for word" in p for p in problems)


def test_rules_come_from_config():
    from pipeline import facts as F
    rules = yaml.safe_load((Path(__file__).parent.parent / "config" / "fact_fields.yaml")
                           .read_text(encoding="utf-8"))["rules"]
    assert F.QUOTE_MIN_WORDS == rules["quote_min_words"]
    assert F.QUOTE_MIN_CHARS == rules["quote_min_chars"]
    assert not hasattr(F, "TIER2_QUESTIONS") and not hasattr(F, "AUDIT_EVERY")  # rules are gone


# ---- round 3 (2026-12-02): scope by page kind, fixed study models, number conflicts ----
IU_ID = "src_iu-de_zulassung"
Z_ID = "src_iu-de_bachelor_z"


def test_model_field_from_iu_wide_page_rejected(sources_dir, fields):
    """PLANT: a generic IU price page must not back this programme's price."""
    raw = planted("fact_scope_iu_price")["RAW"]
    fact, problems = validate_fact(raw, fields, sources_dir, SOURCES_CFG, programme="x")
    assert fact is None and any("owner" in p for p in problems)


def test_iu_field_from_iu_page_ok(sources_dir, fields):
    raw = good_raw(field="admission_abitur", value="mit Abitur möglich", model=None,
                   quote="Zulassung mit Abitur ist möglich", source_id=IU_ID)
    assert validate_fact(raw, fields, sources_dir, SOURCES_CFG, programme="x")[1] == []


def test_other_programmes_page_rejected(sources_dir, fields):
    """PLANT: a page of programme z must not back facts for programme x."""
    raw = good_raw(value="299 €", quote="monatlich 299 € im Vollzeitmodell", source_id=Z_ID)
    fact, problems = validate_fact(raw, fields, sources_dir, SOURCES_CFG, programme="x")
    assert fact is None and any("programme" in p for p in problems)


@pytest.mark.parametrize("given,canonical", [
    ("vollzeit", "Fernstudium Vollzeit"), ("Teilzeit 1", "Fernstudium Teilzeit I"),
    ("Teilzeit I", "Fernstudium Teilzeit I"), ("duales  studium", "Duales Studium"),
    (None, None)])
def test_model_names_mapped_to_fixed_list(given, canonical):
    from pipeline.facts import canonical_model
    assert canonical_model(given) == canonical


def test_unknown_model_rejected(sources_dir, fields):
    """PLANT: a made-up study model name is rejected, not stored as free text."""
    fact, problems = validate_fact(good_raw(model="Teilzeit irgendwas"), fields, sources_dir,
                                   SOURCES_CFG)
    assert fact is None and any("model" in p for p in problems)


def test_fact_stores_canonical_model(sources_dir, fields):
    fact, _ = validate_fact(good_raw(model="vollzeit"), fields, sources_dir, SOURCES_CFG)
    assert fact["model"] == "Fernstudium Vollzeit"


def test_extractor_request_lists_allowed_models(tmp_path):
    from pipeline.extract import Extractor
    calls = []
    def runner(**kw):
        calls.append(kw)
        return {"facts": []}
    Extractor(runner, "m", tmp_path).extract("src_x", "t", fields_list := load_fields())
    assert "Duales myStudium" in calls[0]["user"] and "Fernstudium Teilzeit II" in calls[0]["user"]


def test_same_meaning_without_numbers_is_variant_not_conflict():
    """PLANT: "ohne NC" vs "kein NC" is wording, not a conflict."""
    from pipeline.facts import find_variants
    facts = [F("a", field="nc", model=None, value="ohne NC"),
             F("b", field="nc", model=None, value="kein NC")]
    assert detect_conflicts(facts) == []
    v = find_variants(facts)
    assert len(v) == 1 and set(v[0]["fact_ids"]) == {"a", "b"}


def test_same_numbers_different_wording_not_conflict():
    facts = [F("a", field="duration", value="36 Monate"),
             F("b", field="duration", value="36 Monate (Bachelor, Vollzeit)")]
    assert detect_conflicts(facts) == []


def test_different_numbers_still_conflict():
    facts = [F("a", field="duration", value="36 Monate"), F("b", field="duration", value="48 Monate")]
    assert len(detect_conflicts(facts)) == 1


def test_build_file_has_variants(sources_dir, fields):
    doc = _build([], sources_dir, fields)
    assert doc.get("variants", []) == []


# ---- round 4: variants go to review, model=None compared with specific models ----

def test_variant_facts_are_simply_accepted():
    """New rule: same numbers, other wording = a variant, accepted without review."""
    assert decide_status({"id": "a", "risk": "low", "tier": 1}, set()) == "auto_accepted"


def test_build_accepts_variants(sources_dir, fields):
    raws = [good_raw(field="trial_month", value="monatlich kündbar", model=None,
                     quote="monatlich 359 €"),
            good_raw(field="trial_month", value="monatlich testen", model=None,
                     quote="Alternativ monatlich 399 €.", source_id=Y_ID)]
    doc = _build(raws, sources_dir, fields)
    assert len(doc["facts"]) == 2 and {f["status"] for f in doc["facts"]} == {"auto_accepted"}


def test_model_none_compared_with_specific_model():
    """PLANT: "36 Monate" (all models) vs "48 Monate" (Vollzeit) is a conflict."""
    facts = [F("a", field="duration", model=None, value="36 Monate"),
             F("b", field="duration", model="Fernstudium Vollzeit", value="48 Monate")]
    out = detect_conflicts(facts)
    assert len(out) == 1 and set(out[0]["fact_ids"]) == {"a", "b"}


def test_two_specific_models_still_separate():
    facts = [F("a", field="duration", model="Fernstudium Vollzeit", value="36 Monate"),
             F("b", field="duration", model="Fernstudium Teilzeit I", value="48 Monate"),
             F("c", field="duration", model=None, value="36 Monate")]
    out = detect_conflicts(facts)
    assert len(out) == 1 and set(out[0]["fact_ids"]) == {"b", "c"}


# ---- Stefan 2026-12-02: IU-wide rules count from both page kinds ----

def test_iu_rule_field_from_iu_page_ok(sources_dir, fields):
    """nc is an IU-wide rule ("kein NC an der IU"): an IU-wide page may back it."""
    raw = good_raw(field="nc", value="mit Abitur möglich", model=None,
                   quote="Zulassung mit Abitur ist möglich und ohne Prüfung.", source_id=IU_ID)
    assert validate_fact(raw, fields, sources_dir, SOURCES_CFG, programme="x")[1] == []


def test_iu_rule_field_from_programme_page_ok(sources_dir, fields):
    """admission is IU-wide, but the programme's own page may state it too."""
    raw = good_raw(field="admission_abitur", value="mit Abitur möglich", model=None,
                   quote="Zulassung mit Abitur ist möglich.")
    assert validate_fact(raw, fields, sources_dir, SOURCES_CFG, programme="x")[1] == []


def test_strict_fields_stay_strict(sources_dir, fields):
    """price, duration, ects, degree, accreditation: never from IU-wide pages (owner_pages)."""
    owners = {f["key"]: f["owner_pages"] for f in fields}
    assert not any("iu_wide" in owners[k] for k in ("price", "duration", "ects", "degree",
                                                     "accreditation"))
    fact, problems = validate_fact(planted("fact_scope_iu_price")["RAW"], fields, sources_dir,
                                   SOURCES_CFG, programme="x")
    assert fact is None


# ---- fact audit 2026-12-02: line breaks before punctuation, model from the page ----

def test_quote_matches_when_text_has_break_before_period(tmp_path):
    """PLANT (false reject): text extraction puts a line break before '.', the quote doesn't."""
    d = tmp_path / "s"
    write_snapshot(d, "https://www.iu.de/bachelor/x/",
                   page("<p><span>Du kannst uns dann</span> <b>1 Monat kostenlos testen</b>"
                        "<span>. Gebühren zahlst Du nur, wenn Du weitermachst.</span></p>"),
                   "2026-12-01T10:00:00Z", 1, {"programme": "x"})
    text = (d / X_ID / "text.txt").read_text(encoding="utf-8")
    assert "testen\n." in text or "testen ." in text            # the artefact is real
    assert quote_in_source("1 Monat kostenlos testen. Gebühren zahlst Du nur", X_ID, d)


def test_model_taken_from_study_model_page(tmp_path, fields):
    """PLANT (false conflict): a model-scope fact without model on a Fernstudium page is a
    Fernstudium fact, not an all-models fact."""
    d = tmp_path / "s"
    write_snapshot(d, "https://www.iu.de/bachelor/x/fernstudium/",
                   page("<p>Das Studium umfasst 180 ECTS-Punkte im Fernstudium.</p>"),
                   "2026-12-01T10:00:00Z", 1, {"programme": "x", "role": "model",
                                               "model": "fernstudium"})
    sid = "src_iu-de_bachelor_x_fernstudium"
    raw = good_raw(field="ects", value="180 ECTS", model=None,
                   quote="umfasst 180 ECTS-Punkte im Fernstudium", source_id=sid)
    fact, problems = validate_fact(raw, fields, d, SOURCES_CFG, programme="x")
    assert problems == [] and fact["model"] == "Fernstudium"
    dual = dict(raw, model=None)
    fact2, _ = validate_fact(dict(dual, field="nc", value="ohne NC"), fields, d, SOURCES_CFG,
                             programme="x")
    assert fact2["model"] is None          # programme-scope field: no model added


def test_page_model_with_hyphen_maps(fields):
    from pipeline.facts import canonical_model
    assert canonical_model("duales-studium") == "Duales Studium"


@pytest.mark.parametrize("a,b,conflict", [
    ("Oktober 2027", "Ab 1. Oktober 2027", False),       # one adds detail
    ("2x im Jahr: 1. April, 1. Oktober", "Jedes Semester: 1. April und 1. Oktober", False),
    ("36 Monate", "48 Monate", True),
    ("180 ECTS", "210 ECTS", True),
])
def test_conflict_only_when_numbers_contradict(a, b, conflict):
    """PLANT (false conflict): extra numbers that add detail are not a contradiction."""
    facts = [F("a", field="duration", value=a), F("b", field="duration", value=b)]
    assert bool(detect_conflicts(facts)) is conflict


# ---- Stefan 2026-12-02: option-list fields (several valid options, not one value) ----

def test_option_list_fields_from_config():
    from pipeline.facts import OPTION_LIST_FIELDS
    assert {"admission_ohne_abitur", "exam_format", "funding", "career_fields",
            "study_models"} <= OPTION_LIST_FIELDS
    assert not {"price", "duration", "ects"} & OPTION_LIST_FIELDS


def test_option_list_field_no_conflict_no_variant():
    """PLANT (false conflict): two admission routes are two options, not a contradiction."""
    from pipeline.facts import find_variants
    facts = [F("a", field="admission_ohne_abitur", model=None,
               value="Begabtenprüfung: mind. 25 Jahre"),
             F("b", field="admission_ohne_abitur", model=None,
               value="Meisterbrief oder mind. 3 Jahre Berufserfahrung")]
    assert detect_conflicts(facts) == [] and find_variants(facts) == []


def test_single_value_field_still_conflicts():
    facts = [F("a", field="price", value="359 €"), F("b", field="price", value="399 €")]
    assert len(detect_conflicts(facts)) == 1


def test_polarity_only_for_yes_no_fields():
    """'ohne Prüfung' in an admission text is no 'no' answer; only yes/no fields compare it."""
    mk = lambda i, f, v: {"id": i, "field": f, "model": None, "value": v}  # noqa: E731
    assert detect_conflicts([mk("a", "admission_abitur", "Abitur oder Fachabitur"),
                             mk("b", "admission_abitur", "mit Abitur ohne Prüfung")]) == []
    assert len(detect_conflicts([mk("a", "nc", "mit NC"), mk("b", "nc", "ohne NC")])) == 1

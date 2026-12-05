"""Fact review queue (Stefan, 2026-12-02): show what needs review and WHY, most important first."""
import pytest

from pipeline.facts import build_fact_file, decide_status, load_fields, review_reasons
from tests.test_facts_gates import SOURCES_CFG, X_ID, Y_ID, good_raw, sources_dir  # noqa: F401

from pipeline.fact_decide import quote_context, value_warnings  # noqa: E402


def fact(i, **kw):
    f = {"id": i, "field": "price", "model": "Fernstudium Vollzeit", "value": "359 €",
         "quote": "monatlich 359 €", "risk": "high", "tier": 1, "status": "needs_review",
         "source_id": X_ID, "review_reasons": ["high_risk"]}
    f.update(kw)
    return f


# ---- reasons are stored by the pipeline ----

def test_no_reason_for_high_risk_any_more():
    """No human review queue (2026-12-02): risk alone is no reason to ask a human."""
    assert review_reasons({"id": "a", "risk": "high", "tier": 1}, set(), set()) == []


def test_reasons_for_conflict_only():
    r = review_reasons({"id": "a", "risk": "low", "tier": 1}, {"a"}, {"a"})
    assert r == ["conflict"]


def test_auto_accepted_has_no_reasons():
    f = {"id": "x-not-audited", "risk": "low", "tier": 1}
    assert decide_status(f, set()) == "auto_accepted"
    assert review_reasons(f, set(), set()) == []


def test_build_stores_no_reasons_on_accepted_fact(sources_dir):  # noqa: F811
    doc = build_fact_file("x", [good_raw()], load_fields(), sources_dir, SOURCES_CFG)
    f = doc["facts"][0]
    assert f["status"] == "auto_accepted" and f["review_reasons"] == []


# ---- queue: grouping and order ----

def doc_with(facts, conflicts=(), variants=()):
    return {"facts": facts, "conflicts": list(conflicts), "variants": list(variants)}


# ---- coded warnings on a card ----

def test_warning_when_value_says_more_than_quote():
    """PLANT: value adds 'Probestudium' which the quote does not say."""
    w = value_warnings(fact("a", value="mit Berufsausbildung, zunächst Probestudium",
                            quote="mit abgeschlossener Berufsausbildung studieren"), "B.A.")
    assert any("Probestudium" in x for x in w)


def test_warning_for_master_fact_on_bachelor_page():
    """PLANT: a Master admission rule offered for a Bachelor programme."""
    w = value_warnings(fact("a", value="Bachelor- oder Diplomabschluss",
                            quote="Um Deinen Master zu beginnen, brauchst Du einen Bachelor"),
                       "B.A.")
    assert any("Master" in x for x in w)


def test_no_warning_for_clean_fact():
    assert value_warnings(fact("a", value="359 €", quote="monatlich 359 €"), "B.A.") == []


# ---- quote shown in its sentence ----

def test_quote_context_finds_quote_in_page(sources_dir):  # noqa: F811
    before, quote, after = quote_context("monatlich 359 €", X_ID, sources_dir)
    assert quote == "monatlich 359 €" and "Preis" in before and "Vollzeit" in after


def test_quote_context_missing_quote(sources_dir):  # noqa: F811
    assert quote_context("gibt es nicht", X_ID, sources_dir) is None


# ---- Stefan 2026-12-02: minimum human review -> proof + recommendation build trust ----
from app.review import rejected_summary  # noqa: E402
from pipeline.fact_decide import proof  # noqa: E402


def test_proof_lists_passed_checks(sources_dir):  # noqa: F811
    p = proof(fact("a"), sources_dir)
    names = [c["check"] for c in p]
    assert {"quote on page", "allowed source", "no marketing", "model named in quote",
            "numbers match", "study model"} <= set(names)
    assert all(c["passed"] for c in p)


def test_proof_fails_when_quote_gone(sources_dir):  # noqa: F811
    """PLANT: the page changed, the quote is gone -> the proof shows it, not a green tick."""
    p = {c["check"]: c for c in proof(fact("a", quote="gibt es nicht mehr"), sources_dir)}
    assert p["quote on page"]["passed"] is False


def test_rejected_summary_in_plain_words():
    doc = {"rejected": [
        {"raw": {"field": "price", "value": "259 €"}, "problems": ["scope: 'price' is a programme fact; IU-wide pages may not back it"]},
        {"raw": {"field": "ects", "value": "180"}, "problems": ["number(s) in value not in quote: 180"]},
        {"raw": {"field": "nc", "value": "x"}, "problems": ["quote not found word for word in the cited source"]}]}
    s = rejected_summary(doc)
    assert {r["why"] for r in s} and all(len(r["why"]) > 20 for r in s)
    assert sum(r["count"] for r in s) == 3


# ---- tuning after the first real look (2026-12-02) ----

def test_bachelor_or_master_wording_is_no_master_warning():
    f = fact("a", value="Staatlich anerkannt",
             quote="mit dem staatlich anerkannten Bachelor- oder Masterabschluss")
    assert value_warnings(f, "B.A.") == []


def test_words_from_the_surrounding_sentence_are_no_warning():
    """Value paraphrases words that stand right next to the quote on the page."""
    f = fact("a", value="Meisterbrief oder Aufstiegsfortbildung", risk="low",
             quote="kannst Du an der IU starten")
    ctx = "Mit Meisterbrief oder einer Aufstiegsfortbildung kannst Du an der IU starten."
    assert value_warnings(f, "B.A.", context=ctx) == []
    assert value_warnings(f, "B.A.")                      # without context it is flagged


# ---- code review round (2026-12-02) ----

def test_keep_one_resolves_conflict(tmp_path):
    """PLANT (blocker): choosing one fact of a conflict rejects the others."""
    import json
    from app.facts import keep_one
    facts_dir, log = tmp_path / "facts", tmp_path / "log.jsonl"
    facts_dir.mkdir()
    doc = {"facts": [fact("c1", status="conflict"), fact("c2", status="conflict")]}
    (facts_dir / "x.json").write_text(json.dumps(doc), encoding="utf-8")
    keep_one(facts_dir, tmp_path, "c1", ["c1", "c2"], "page is newer", log)
    st = {f["id"]: f["status"] for f in json.loads((facts_dir / "x.json").read_text())["facts"]}
    assert st == {"c1": "approved", "c2": "rejected"}


def test_page_kind_proof_is_a_real_check(sources_dir):  # noqa: F811
    """PLANT (blocker): a price backed by an IU-wide page must show a failing page-kind row."""
    from tests.test_facts_gates import IU_ID
    p = {c["check"]: c for c in proof(fact("a", source_id=IU_ID,
                                           quote="ab monatlich 259 € je nach Programm",
                                           value="259 €"), sources_dir)}
    assert p["right page kind"]["passed"] is False


def test_merge_recomputes_reasons_and_status(sources_dir):  # noqa: F811
    """PLANT: a new fact conflicting with a kept decided fact must not stay auto-accepted."""
    from pipeline.facts import merge_with_previous
    new = {"facts": [{"id": "n", "field": "duration", "model": "vollzeit", "value": "48 Monate",
                      "risk": "low", "tier": 1, "status": "auto_accepted", "review_reasons": []}]}
    old = {"facts": [{"id": "o", "field": "duration", "model": "vollzeit", "value": "36 Monate",
                      "quote": "Regelstudienzeit beträgt 36 Monate", "source_id": X_ID,
                      "risk": "low", "tier": 1, "status": "approved", "decided_by": "Stefan",
                      "url": "https://www.iu.de/bachelor/x/", "tier": 1}]}
    by = {f["id"]: f for f in merge_with_previous(new, old, sources_dir=sources_dir)["facts"]}
    assert by["n"]["status"] == "conflict" and "conflict" in by["n"]["review_reasons"]
    assert by["o"]["status"] == "approved"


@pytest.mark.parametrize("value,quote,warn", [
    ("Zahlung mit Mastercard", "Zahlung mit Mastercard möglich", False),
    ("Bachelor/Master", "Abschlüsse Bachelor/Master", False),
    ("danach Master möglich", "Nach dem Bachelor kannst Du den Master anschließen", False),
    ("Bachelor- oder Diplomabschluss", "Um Deinen Master zu starten, brauchst Du einen Bachelor", True),
])
def test_master_rule(value, quote, warn):
    w = [x for x in value_warnings(fact("a", value=value, quote=quote, risk="low"), "B.A.")
         if "Master" in x]
    assert bool(w) is warn


def test_negation_in_value_not_in_quote_is_flagged():
    """PLANT: 'kein Probemonat' when the quote says there is one."""
    w = value_warnings(fact("a", risk="low", value="kein Probemonat",
                            quote="1 Monat kostenlos testen"), "B.A.",
                       context="Probemonat: 1 Monat kostenlos testen")
    assert w


def test_high_risk_value_checked_against_quote_only():
    """High-risk: words from the surrounding text don't count, only the quote."""
    f = fact("a", value="359 € Vollzeit", quote="monatlich 359 €")
    assert value_warnings(f, "B.A.", context="Preis im Vollzeit-Modell: monatlich 359 €")


def test_verzichtet_counts_as_negation_on_the_page():
    """PLANT (false reject): 'verzichtet auf einen NC' means 'ohne NC'."""
    f = fact("a", field="nc", value="ohne NC",
             quote="Die IU verzichtet ganz bewusst auf einen Numerus Clausus (NC)")
    assert not [w for w in value_warnings(f, "B.A.") if "no/not" in w]

"""Fact review queue (Stefan, 2026-12-02): show what needs review and WHY, most important first."""
import pytest

from pipeline.facts import build_fact_file, decide_status, load_fields, review_reasons
from tests.test_facts_gates import SOURCES_CFG, X_ID, Y_ID, good_raw, sources_dir  # noqa: F401

from app.review import REASON_TEXT, quote_context, review_queue, value_warnings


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


def test_every_reason_has_plain_text():
    for code in ("conflict", "same_meaning", "high_risk", "not_tier1", "audit", "not_refound"):
        assert len(REASON_TEXT[code]) > 15


# ---- queue: grouping and order ----

def doc_with(facts, conflicts=(), variants=()):
    return {"facts": facts, "conflicts": list(conflicts), "variants": list(variants)}


def test_queue_orders_conflict_then_high_risk_then_same_meaning_then_audit():
    facts = [fact("aud", risk="low", review_reasons=["audit"], field="trial_month"),
             fact("v1", risk="low", field="nc", review_reasons=["same_meaning"]),
             fact("v2", risk="low", field="nc", review_reasons=["same_meaning"]),
             fact("hr"),
             fact("c1", status="conflict", field="duration", review_reasons=["conflict", "high_risk"]),
             fact("c2", status="conflict", field="duration", review_reasons=["conflict", "high_risk"])]
    q = review_queue(doc_with(facts,
                              conflicts=[{"field": "duration", "model": None, "fact_ids": ["c1", "c2"]}],
                              variants=[{"field": "nc", "model": None, "fact_ids": ["v1", "v2"]}]))
    assert [item["kind"] for item in q] == ["conflict", "single", "same_meaning", "single"]
    assert {f["id"] for f in q[0]["facts"]} == {"c1", "c2"}
    assert q[-1]["facts"][0]["id"] == "aud"


def test_decided_and_auto_accepted_facts_are_not_in_queue():
    facts = [fact("done", status="approved", decided_by="Stefan"),
             fact("auto", status="auto_accepted", review_reasons=[]), fact("open")]
    assert [i["facts"][0]["id"] for i in review_queue(doc_with(facts))] == ["open"]


def test_each_item_says_why_in_plain_words():
    q = review_queue(doc_with([fact("hr")]))
    assert q[0]["why"] and all(len(w) > 15 for w in q[0]["why"])


def test_fact_in_two_groups_shown_once():
    facts = [fact("a", risk="low", field="nc", model=None, review_reasons=["same_meaning"]),
             fact("b", risk="low", field="nc", model=None, review_reasons=["same_meaning"])]
    v = [{"field": "nc", "model": "M1", "fact_ids": ["a", "b"]},
         {"field": "nc", "model": "M2", "fact_ids": ["a", "b"]}]
    q = review_queue(doc_with(facts, variants=v))
    ids = [f["id"] for item in q for f in item["facts"]]
    assert sorted(ids) == ["a", "b"]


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
from app.review import proof, recommend, rejected_summary  # noqa: E402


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


def test_recommend_approve_clean_high_risk_fact(sources_dir):  # noqa: F811
    item = review_queue(doc_with([fact("a")]))[0]
    r = recommend(item, "B.A.", sources_dir)
    assert r["action"] == "approve" and r["because"]


def test_recommend_reject_master_fact(sources_dir):  # noqa: F811
    f = fact("a", field="admission_ohne_abitur", value="mit Bachelor", risk="high",
             quote="monatlich 359 €")
    f["quote"] = "Preis liegt bei monatlich 359 €"  # in page; value talks about Master below
    f["value"] = "Master: Bachelor nötig"
    r = recommend(review_queue(doc_with([f]))[0], "B.A.", sources_dir)
    assert r["action"] == "reject"


def test_recommend_edit_when_value_says_more(sources_dir):  # noqa: F811
    f = fact("a", value="359 € inklusive Laptop")
    assert recommend(review_queue(doc_with([f]))[0], "B.A.", sources_dir)["action"] == "edit"


def test_recommend_approve_same_meaning_group_when_all_clean(sources_dir):  # noqa: F811
    fs = [fact("v1", risk="low", field="nc", value="monatlich", review_reasons=["same_meaning"]),
          fact("v2", risk="low", field="nc", value="359 €", review_reasons=["same_meaning"])]
    item = review_queue(doc_with(fs, variants=[{"field": "nc", "model": None,
                                                  "fact_ids": ["v1", "v2"]}]))[0]
    assert recommend(item, "B.A.", sources_dir)["action"] == "approve"


def test_recommend_choose_for_conflict(sources_dir):  # noqa: F811
    fs = [fact("c1", status="conflict", review_reasons=["conflict"]),
          fact("c2", status="conflict", value="399 €", quote="monatlich 399 €", source_id=Y_ID,
               review_reasons=["conflict"])]
    item = review_queue(doc_with(fs, conflicts=[{"field": "price", "model": "Fernstudium Vollzeit",
                                                   "fact_ids": ["c1", "c2"]}]))[0]
    assert recommend(item, "B.A.", sources_dir)["action"] == "choose"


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


def test_group_recommendation_is_per_fact(sources_dir):  # noqa: F811
    """PLANT: one bad fact must not sink the clean ones in the same group."""
    fs = [fact("ok", risk="low", field="nc", value="monatlich", review_reasons=["same_meaning"]),
          fact("bad", risk="low", field="nc", value="359 € für den Master",
               review_reasons=["same_meaning"])]
    item = review_queue(doc_with(fs, variants=[{"field": "nc", "model": None,
                                                  "fact_ids": ["ok", "bad"]}]))[0]
    r = recommend(item, "B.A.", sources_dir)
    assert r["per_fact"]["ok"] == "approve" and r["per_fact"]["bad"] == "reject"
    assert r["action"] == "mixed"


# ---- code review round (2026-12-02) ----

def test_conflict_fact_alone_is_never_recommended_for_approval(sources_dir):  # noqa: F811
    """PLANT (blocker): partner decided -> lone conflict fact must not become bulk-approvable."""
    f = fact("c1", status="conflict", review_reasons=["conflict"])
    item = review_queue(doc_with([f, fact("c2", status="rejected", decided_by="Stefan")],
                                 conflicts=[{"field": "price", "model": "Fernstudium Vollzeit",
                                             "fact_ids": ["c1", "c2"]}]))[0]
    from app.review import bulk_approvable
    assert recommend(item, "B.A.", sources_dir)["per_fact"]["c1"] != "approve"
    assert bulk_approvable([(item, recommend(item, "B.A.", sources_dir))]) == []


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


def test_fact_without_stored_reasons_says_unknown():
    q = review_queue(doc_with([fact("old", review_reasons=None)]))
    assert any("unknown" in w.lower() for w in q[0]["why"])


def test_needs_source_fact_is_in_queue():
    q = review_queue(doc_with([fact("ns", status="needs_source", review_reasons=[])]))
    assert q and q[0]["facts"][0]["id"] == "ns"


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

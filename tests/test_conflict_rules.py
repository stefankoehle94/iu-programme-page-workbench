"""E3: conflicts are settled by rule before the user is asked (the user approved "All core
evals" 2026-12-04). Order (config/fact_fields.yaml conflict_rules): same meaning (no conflict)
-> same page, newer snapshot -> model-specific beats all-models for that model -> page order
-> tier order -> newer snapshot day. Only same tier, same day and a real contradiction reach the
user. Labelled cases; written BEFORE the code."""
import copy
from pathlib import Path

import pytest

from pipeline import fact_decide
from pipeline.fact_decide import auto_decide
from pipeline.facts import build_fact_file, load_fields
from pipeline.fetch import write_snapshot

CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []}}
D1, D2 = "2026-12-01T10:00:00Z", "2026-12-04T10:00:00Z"
A, B = "Das Studium dauert 36 Monate.", "Das Studium dauert 48 Monate."


def page(d, slug, text, at=D2, role="variant", model="fernstudium", variant="v"):
    meta = {"programme": "x", "role": role}
    if model:
        meta["model"] = model
    if variant:
        meta["variant"] = variant
    url = f"https://www.iu.de/bachelor/x/{slug}/"
    return write_snapshot(d, url, f"<html><body><p>{text}</p></body></html>", at, 1, meta).name


def raw(sid, text, model=None, field="duration"):
    return {"field": field, "value": text, "quote": text, "source_id": sid, "model": model}


def decide(d, raws, edit=None):
    fields = load_fields()
    doc = build_fact_file("x", raws, fields, d, CFG)
    if edit:
        edit(doc)
    return auto_decide(doc, fields, d, "B.A.", [])


def status(doc, field="duration"):
    return {f["value"]: f["status"] for f in doc["facts"] if f["field"] == field}


def asks_user(dec):
    return any(x.get("exception_kind") == "unresolved_conflict" for x in dec)


def rule_of(dec, value):
    return next(x for x in dec if x.get("action") == "reject" and value in str(x))


# ---- labelled cases ----

def test_same_meaning_is_no_conflict(tmp_path):
    a = page(tmp_path, "a", "Das Studium dauert 36 Monate.")
    b = page(tmp_path, "b", "Regelstudienzeit: 36 Monate.")
    doc, dec = decide(tmp_path, [raw(a, "Das Studium dauert 36 Monate."),
                                 raw(b, "Regelstudienzeit: 36 Monate.")])
    assert "conflict" not in status(doc).values() and not asks_user(dec)


def test_same_page_newer_snapshot_wins(tmp_path):
    """An older fact from the SAME page (kept from an earlier run) loses to the newer one."""
    a = page(tmp_path, "a", f"{A} {B}")

    def older(doc):
        old = next(f for f in doc["facts"] if f["value"] == A)
        old["fetched_at"] = D1
    doc, dec = decide(tmp_path, [raw(a, A), raw(a, B)], older)
    assert status(doc) == {A: "rejected", B: "auto_accepted"} and not asks_user(dec)
    assert "same_page_newer" in rule_of(dec, A)["reason"]


def test_model_specific_beats_general_for_that_model(tmp_path):
    hub = page(tmp_path, "hub", A, role="model", model=None, variant=None)   # all models
    fern = page(tmp_path, "fern", B, role="model", variant=None)
    dual = page(tmp_path, "dual", A, role="model", model="duales-studium", variant=None)
    doc, dec = decide(tmp_path, [raw(hub, A), raw(fern, B, model="Fernstudium"),
                                 raw(dual, A, model="Duales Studium")])
    st = status(doc)
    assert st[B] == "auto_accepted" and not asks_user(dec)
    general = next(f for f in doc["facts"] if f["value"] == A)
    assert general["status"] == "auto_accepted"              # kept for the other models
    assert general.get("superseded_for") == ["Fernstudium"]
    assert any("model_specific" in x.get("reason", "") for x in dec)


def test_tier_order_from_config(tmp_path, monkeypatch):
    a = page(tmp_path, "a", A)
    b = page(tmp_path, "b", B)

    def tiers(doc):
        for f in doc["facts"]:
            f["tier"] = 1 if f["value"] == A else 2
    doc, dec = decide(tmp_path, [raw(a, A), raw(b, B)], tiers)
    assert status(doc) == {A: "auto_accepted", B: "rejected"}
    assert "tier_order" in rule_of(dec, B)["reason"]


def test_newer_day_wins_between_equal_pages(tmp_path):
    a = page(tmp_path, "a", A, at=D1)
    b = page(tmp_path, "b", B, at=D2)
    doc, dec = decide(tmp_path, [raw(a, A), raw(b, B)])
    assert status(doc) == {A: "rejected", B: "auto_accepted"} and not asks_user(dec)
    assert "newer_date" in rule_of(dec, A)["reason"]


def test_same_tier_same_day_real_contradiction_reaches_the_user(tmp_path):
    a = page(tmp_path, "a", A)
    b = page(tmp_path, "b", B)
    doc, dec = decide(tmp_path, [raw(a, A), raw(b, B)])
    assert set(status(doc).values()) == {"conflict"} and asks_user(dec)


# ---- switch-off proofs: the rules come from config ----

@pytest.mark.parametrize("rule", ["newer_date", "same_page_newer"])
def test_rule_removed_from_config_leaves_it_to_the_user(tmp_path, monkeypatch, rule):
    rules = copy.deepcopy(fact_decide._rules())
    off = {rule, "newer_date"}            # newer_date would settle an older snapshot too
    rules["conflict_rules"] = [r for r in rules["conflict_rules"] if r not in off]
    monkeypatch.setattr(fact_decide, "_rules", lambda: rules)
    if rule == "newer_date":
        a, b = page(tmp_path, "a", A, at=D1), page(tmp_path, "b", B, at=D2)
        doc, dec = decide(tmp_path, [raw(a, A), raw(b, B)])
    else:
        a = page(tmp_path, "a", f"{A} {B}")

        def older(doc):
            next(f for f in doc["facts"] if f["value"] == A)["fetched_at"] = D1
        doc, dec = decide(tmp_path, [raw(a, A), raw(a, B)], older)
    assert asks_user(dec)


def test_config_lists_the_rules_in_order():
    assert fact_decide._rules()["conflict_rules"] == [
        "same_page_newer", "model_specific", "page_order", "tier_order", "newer_date"]


# ---- code review 2026-12-04 ----

def test_general_fact_replaced_for_every_model_is_rejected(tmp_path):
    """Fernstudium is the only model of the field and has its own value: the all-models value
    is true for no model any more -> rejected by rule model_specific (recomputed each run)."""
    gen = page(tmp_path, "gen", A, role="model", model=None, variant=None)
    fern = page(tmp_path, "fern", B, role="model", variant=None)
    doc, dec = decide(tmp_path, [raw(gen, A), raw(fern, B, model="Fernstudium")])
    assert status(doc) == {A: "rejected", B: "auto_accepted"} and not asks_user(dec)
    assert "model_specific" in rule_of(dec, A)["reason"]


def test_unknown_tier_is_not_ranked(tmp_path, monkeypatch):
    rules = copy.deepcopy(fact_decide._rules())
    rules["conflict_rules"] = ["tier_order"]
    monkeypatch.setattr(fact_decide, "_rules", lambda: rules)
    a, b = page(tmp_path, "a", A), page(tmp_path, "b", B)

    def tiers(doc):
        for f in doc["facts"]:
            f["tier"] = 1 if f["value"] == A else "zwei"
    doc, dec = decide(tmp_path, [raw(a, A), raw(b, B)], tiers)
    assert asks_user(dec)


def test_newer_date_needs_both_dates(tmp_path, monkeypatch):
    rules = copy.deepcopy(fact_decide._rules())
    rules["conflict_rules"] = ["newer_date"]
    monkeypatch.setattr(fact_decide, "_rules", lambda: rules)
    monkeypatch.setattr(fact_decide, "_day", lambda f, d: "" if f["value"] == A else D2)
    a, b = page(tmp_path, "a", A), page(tmp_path, "b", B)
    doc, dec = decide(tmp_path, [raw(a, A), raw(b, B)])
    assert asks_user(dec)

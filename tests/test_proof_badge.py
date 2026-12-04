"""F2: the named exception proof_badge_from_iu (the user 2026-12-04: ratings/awards "fine for
now taking what's already on the pages"; spec §10a.2). Written BEFORE the code.

A rating or award shown on an iu.de page may be shown as iu.de shows it. Only fields rating and
award, only host www.iu.de; the decision is logged with the reason "proof badge as shown on
iu.de (the user 2026-12-04)". Any other field or host: the normal source rule (rejected).
Switch-off proof: without the exception in config the same iu.de badge is rejected.
"""
from pathlib import Path

import yaml

from pipeline.fact_decide import auto_decide
from pipeline.facts import (build_fact_file, exception_problems, load_exceptions, load_fields,
                            merge_with_previous, validate_fact)
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-04T09:00:00Z"
CFG = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
REASON = "proof badge as shown on iu.de (the user 2026-12-04)"
BODY = ('<html><body><img alt="Award Top Hochschule 2026" src="a.png">'
        "<p>4,6 von 5 Sternen bei FernstudiumCheck</p><p>Ab 259 Euro im Monat studieren.</p>"
        "</body></html>")
RATING = {"score": "4,6", "scale": "5", "label": "4,6 von 5 Sternen bei FernstudiumCheck"}


def _sid(base, url="https://www.iu.de/bachelor/x/", tier=1):
    return write_snapshot(base, url, BODY, NOW, tier, {"programme": "x", "role": "hub"}).name


def _rating_raw(sid, exception="proof_badge_from_iu"):
    raw = {"field": "rating", "value": RATING, "quote": RATING["label"], "source_id": sid,
           "proposed_by": "rule:basics"}
    return {**raw, "exception": exception} if exception else raw


def test_rating_from_iu_page_auto_accepted(tmp_path):
    doc = build_fact_file("x", [_rating_raw(_sid(tmp_path))], load_fields(), tmp_path, CFG)
    assert [f["field"] for f in doc["facts"]] == ["rating"], doc["rejected"]
    doc, decisions = auto_decide(doc, load_fields(), tmp_path, "B.A.", [])
    fact = doc["facts"][0]
    assert fact["status"] == "auto_accepted" and fact["exception"] == "proof_badge_from_iu"
    assert fact["value"] == RATING and fact["statement"] == RATING["label"]   # no "laut …"
    d = next(x for x in decisions if x["subject"] == fact["id"])
    assert d["action"] == "accept" and REASON in d["reason"]
    assert d["evidence"].get("exception") == "proof_badge_from_iu"


def test_proof_badge_requires_iu_source(tmp_path):
    cfg = {**CFG, "tiers": {**CFG["tiers"], 2: {"domains": [*(CFG["tiers"][2].get("domains") or []),
                                                          "www.example-check.de"]}},
           "publishers": {**CFG["publishers"], "www.example-check.de": {"publisher": "X",
                                                                       "licence": "x"}}}
    sid = _sid(tmp_path, "https://www.example-check.de/iu/", tier=2)
    fact, problems = validate_fact(_rating_raw(sid), load_fields(), tmp_path, cfg, "x")
    assert fact is None and any("www.iu.de" in p for p in problems)


def test_proof_badge_only_rating_and_award(tmp_path):
    sid = _sid(tmp_path)
    raw = {"field": "price", "value": "Ab 259 Euro im Monat", "quote": "Ab 259 Euro im Monat",
           "source_id": sid, "exception": "proof_badge_from_iu"}
    field = next(f for f in load_fields() if f["key"] == "price")
    assert exception_problems(field, "https://www.iu.de/x/", "proof_badge_from_iu")
    doc = build_fact_file("x", [raw], load_fields(), tmp_path, CFG)
    assert doc["facts"] == [] and any("exception" in p for r in doc["rejected"]
                                      for p in r["problems"])


def test_badge_without_exception_is_rejected(tmp_path):
    """Switch-off proof: the same iu.de badge without the exception (or with the exception
    removed from config) is an outside claim on IU's own page -> rejected."""
    sid = _sid(tmp_path)
    fact, problems = validate_fact(_rating_raw(sid, exception=None), load_fields(), tmp_path,
                                   CFG, "x")
    assert fact is None and any("authority" in p for p in problems)
    field = next(f for f in load_fields() if f["key"] == "rating")
    assert exception_problems(field, "https://www.iu.de/x/", "proof_badge_from_iu", {})


def test_unknown_exception_name_is_rejected(tmp_path):
    fact, problems = validate_fact(_rating_raw(_sid(tmp_path), exception="anything_goes"),
                                   load_fields(), tmp_path, CFG, "x")
    assert fact is None and any("not an approved exception" in p for p in problems)


def test_exception_config_is_exactly_the_approved_one():
    exc = load_exceptions()
    assert exc == {"proof_badge_from_iu": {"fields": ["rating", "award"], "hosts": ["www.iu.de"],
                                           "reason": REASON}}


def test_rerun_keeps_badge_and_regates_it(tmp_path):
    doc = build_fact_file("x", [_rating_raw(_sid(tmp_path))], load_fields(), tmp_path, CFG)
    doc, _ = auto_decide(doc, load_fields(), tmp_path, "B.A.", [])
    old = {**doc, "facts": [{**doc["facts"][0], "status": "approved", "decided_by": "workbench"}]}
    merged = merge_with_previous(doc, old, load_fields(), sources_cfg=CFG, sources_dir=tmp_path)
    assert [f["field"] for f in merged["facts"]] == ["rating"]
    stripped = {**old, "facts": [{k: v for k, v in old["facts"][0].items() if k != "exception"}]}
    merged = merge_with_previous(doc, stripped, load_fields(), sources_cfg=CFG,
                                 sources_dir=tmp_path)
    assert merged["facts"] == [] or all(f.get("exception") for f in merged["facts"])

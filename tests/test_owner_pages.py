"""Phase B part 2 (docs/fact_model.md §2, approved 2026-12-03), written BEFORE the code.

One owner page per field: config/fact_fields.yaml `owner_pages` lists, in order, the page roles
a field is read from (hub, model, variant, iu_wide, independent). A page of another role cannot
prove the field. When several owner roles have a fact for the same field and study model, the
first role in the list wins and the others are rejected with a logged reason: the facts are no
longer cross-checked against every other IU page. A programme brief (user input) and a fact the
user approved always stay, so conflicts happen only against them (or within the owner page).
Fixtures only.
"""
from pathlib import Path


from pipeline.fact_record import page_role
from pipeline.facts import build_fact_file, load_fields, owner_precedence, scope_problems
from pipeline.fetch import write_snapshot
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-03T10:00:00Z"
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": []}}, "blocked": {"domains": []},
       "independent_fields": {}, "brief_sources": {"scheme": "brief", "tier": 1},
       "publishers": {"www.iu.de": {"publisher": "IU Internationale Hochschule",
                                    "licence": "IU-eigene Angaben"}}}
HUB = "https://www.iu.de/bachelor/x/"
MODEL = "https://www.iu.de/bachelor/x/fernstudium/"
VAR = "https://www.iu.de/bachelor/x/fernstudium/180-ects-de/"
WIDE = "https://www.iu.de/fernstudium/lerntools-und-pruefungen/"


def _field(key):
    return next(f for f in load_fields() if f["key"] == key)


def _snap(d, url, text, meta):
    return write_snapshot(d, url, f"<html><body><p>{text}</p></body></html>", NOW, 1, meta).name


# ---------------- config ----------------

def test_every_field_has_owner_pages_from_the_known_roles():
    cfg = read_yaml(ROOT / "config" / "fact_fields.yaml")
    assert fields_without_owner(cfg) == []


def fields_without_owner(cfg):
    roles = {"hub", "model", "variant", "iu_wide", "independent"}
    return [f["key"] for f in cfg["fields"]
            if not f.get("owner_pages") or not set(f["owner_pages"]) <= roles]


def test_planted_field_without_owner_is_caught():
    assert fields_without_owner({"fields": [{"key": "a"}, {"key": "b", "owner_pages": ["blog"]}]}) \
        == ["a", "b"]


def test_external_fields_are_owned_only_by_independent_pages():
    """Except the fields of a named, approved exception (proof_badge_from_iu: rating and award
    as shown on iu.de, the user 2026-12-04); every other external field: independent only."""
    from pipeline.facts import load_exceptions
    excepted = {k for e in load_exceptions().values() for k in e.get("fields") or []}
    assert excepted == {"rating", "award"}
    for f in load_fields():
        if f.get("authority") == "external" and f["key"] not in excepted:
            assert f["owner_pages"] == ["independent"], f["key"]


def test_both_page_kinds_rule_is_gone():
    cfg = read_yaml(ROOT / "config" / "fact_fields.yaml")
    assert "both_page_kinds" not in cfg["rules"]


# ---------------- the gate ----------------

def test_page_role_from_meta():
    assert page_role({"role": "variant", "programme": "x"}) == "variant"
    assert page_role({"programme": "x"}) == "other"               # no role: not ranked
    assert page_role({"role": "baseline"}) == "other"
    assert page_role({"role": "iu_wide"}) == "iu_wide"
    assert page_role({"role": "brief", "programme": "x"}) == "brief"


def test_non_owner_page_cannot_prove_the_field():
    f = {**_field("degree"), "owner_pages": ["hub"]}
    assert scope_problems(f, {"role": "hub", "programme": "x"}, "x") == []
    probs = scope_problems(f, {"role": "variant", "programme": "x"}, "x")
    assert probs and "owner" in probs[0] and "hub" in probs[0]


def test_brief_may_prove_any_iu_field():
    f = {**_field("degree"), "owner_pages": ["hub"]}
    assert scope_problems(f, {"role": "brief", "programme": "x"}, "x") == []


def test_planted_scope_check_switched_off_lets_a_variant_prove_degree(tmp_path, monkeypatch):
    """Switch-off proof: the same variant-page fact passes once the owner gate is removed."""
    import pipeline.facts as facts_mod
    sid = _snap(tmp_path, VAR, "Du schließt mit dem Bachelor of Arts ab.",
                {"programme": "x", "role": "variant", "model": "fernstudium",
                 "variant": "180-ects-de"})
    raw = {"field": "degree", "value": "Bachelor of Arts", "source_id": sid,
           "quote": "Du schließt mit dem Bachelor of Arts ab."}
    fact, probs = facts_mod.validate_fact(raw, load_fields(), tmp_path, CFG, programme="x")
    assert fact is None and any("owner" in p for p in probs)
    monkeypatch.setattr(facts_mod, "scope_problems", lambda *a, **k: [])
    fact, probs = facts_mod.validate_fact(raw, load_fields(), tmp_path, CFG, programme="x")
    assert probs == [] and fact["value"] == "Bachelor of Arts"


def test_external_field_owner_is_left_to_the_authority_gate():
    f = {**_field("accreditation")}
    assert scope_problems(f, {"role": "hub", "programme": "x"}, "x") == []


# ---------------- precedence ----------------

def _fact(fid, field, value, role, model="Fernstudium", **kw):
    return {"id": fid, "field": field, "value": value, "model": model, "owner": role,
            "status": "pending", **kw}


def test_first_owner_role_wins_and_others_are_rejected_with_reason():
    fields = [{**_field("duration"), "owner_pages": ["variant", "model"]}]
    facts = [_fact("m", "duration", "36 bis 48 Monate", "model"),
             _fact("v", "duration", "36 Monate", "variant")]
    kept, rejected = owner_precedence(facts, fields)
    assert [f["id"] for f in kept] == ["v"]
    assert len(rejected) == 1
    reason = rejected[0]["problems"][0]
    assert "owner" in reason and "variant" in reason and "model" in reason


def test_lower_owner_is_used_when_the_first_has_nothing():
    fields = [{**_field("duration"), "owner_pages": ["variant", "model"]}]
    kept, rejected = owner_precedence([_fact("m", "duration", "36 Monate", "model")], fields)
    assert [f["id"] for f in kept] == ["m"] and rejected == []


def test_precedence_is_per_study_model_family():
    fields = [{**_field("duration"), "owner_pages": ["variant", "model"]}]
    facts = [_fact("v", "duration", "36 Monate", "variant", model="Fernstudium Vollzeit"),
             _fact("d", "duration", "42 Monate", "model", model="Duales Studium")]
    kept, _ = owner_precedence(facts, fields)
    assert {f["id"] for f in kept} == {"v", "d"}


def test_brief_and_user_facts_always_stay():
    fields = [{**_field("duration"), "owner_pages": ["variant", "model"]}]
    facts = [_fact("v", "duration", "36 Monate", "variant"),
             _fact("b", "duration", "48 Monate", "brief"),
             _fact("u", "duration", "40 Monate", "model", status="approved", decided_by="user")]
    kept, rejected = owner_precedence(facts, fields)
    assert {f["id"] for f in kept} == {"v", "b", "u"} and rejected == []


def test_planted_no_precedence_keeps_both_and_they_conflict(tmp_path, monkeypatch):
    """End to end: a model page and a variant page disagree. With owner_pages only the variant
    is used, so there is no conflict; the planted config (both roles equal, as before) conflicts."""
    d = tmp_path
    m = _snap(d, MODEL, "Das Fernstudium dauert 48 Monate in Teilzeit.",
              {"programme": "x", "role": "model", "model": "fernstudium"})
    v = _snap(d, VAR, "Das Fernstudium dauert 36 Monate in Vollzeit.",
              {"programme": "x", "role": "variant", "model": "fernstudium", "variant": "180-ects-de"})
    raws = [{"field": "duration", "value": "48 Monate", "quote": "Das Fernstudium dauert 48 Monate",
             "model": "Fernstudium", "source_id": m},
            {"field": "duration", "value": "36 Monate", "quote": "Das Fernstudium dauert 36 Monate",
             "model": "Fernstudium", "source_id": v}]
    good = [{**_field("duration"), "owner_pages": ["variant", "model"]}]
    doc = build_fact_file("x", raws, good, d, CFG)
    assert [f["value"] for f in doc["facts"]] == ["36 Monate"]
    assert doc["conflicts"] == []
    assert any("owner" in p for r in doc["rejected"] for p in r["problems"])
    import pipeline.facts as facts_mod                     # planted: precedence switched off
    monkeypatch.setattr(facts_mod, "owner_precedence", lambda fs, flds: (fs, []))
    doc = build_fact_file("x", raws, good, d, CFG)
    assert doc["conflicts"]


def test_all_models_iu_wide_fact_outranks_model_page_facts():
    fields = [{**_field("admission_abitur"), "owner_pages": ["iu_wide", "hub", "model"]}]
    facts = [_fact("w", "admission_abitur", "mit Abitur", "iu_wide", model=None),
             _fact("m", "admission_abitur", "mit Fachabitur", "model", model="Fernstudium")]
    kept, rejected = owner_precedence(facts, fields)
    assert [f["id"] for f in kept] == ["w"] and len(rejected) == 1


def test_unranked_roles_are_all_kept_not_one_by_chance():
    fields = [{**_field("duration"), "owner_pages": ["variant", "model"]}]
    facts = [_fact("a", "duration", "36 Monate", "other"), _fact("b", "duration", "48 Monate", "other")]
    kept, rejected = owner_precedence(facts, fields)
    assert {f["id"] for f in kept} == {"a", "b"} and rejected == []


def test_merge_applies_owner_rule_to_carried_over_facts(tmp_path):
    """A fact carried over from a source that failed this run must not beat the owner page."""
    from pipeline.facts import merge_with_previous
    d = tmp_path
    m = _snap(d, MODEL, "Das Fernstudium dauert 48 Monate in Teilzeit.",
              {"programme": "x", "role": "model", "model": "fernstudium"})
    v = _snap(d, VAR, "Das Fernstudium dauert 36 Monate in Vollzeit.",
              {"programme": "x", "role": "variant", "model": "fernstudium", "variant": "180-ects-de"})
    good = [{**_field("duration"), "owner_pages": ["variant", "model"]}]
    raw_m = {"field": "duration", "value": "48 Monate", "quote": "Das Fernstudium dauert 48 Monate",
             "model": "Fernstudium", "source_id": m}
    raw_v = {"field": "duration", "value": "36 Monate", "quote": "Das Fernstudium dauert 36 Monate",
             "model": "Fernstudium", "source_id": v}
    old = build_fact_file("x", [raw_m], good, d, CFG)          # the model page alone, earlier
    old["facts"][0].pop("owner")                                # saved before Phase B
    new = build_fact_file("x", [raw_v], good, d, CFG)
    merged = merge_with_previous(new, old, good, failed_sources=[m], sources_cfg=CFG,
                                 sources_dir=d)
    live = [f["value"] for f in merged["facts"] if f.get("status") != "rejected"]
    assert live == ["36 Monate"] and merged["conflicts"] == []


# ---------------- content from every own page (2026-12-07) ----------------
# The user: "Was lernst Du" said almost nothing. contents / specialisations from the study-model
# and variant pages were extracted but lost to the hub's one fact. Fields in
# config/fact_fields.yaml rules.combine_owner_fields keep the facts of every owner role side
# by side (overview_max still limits them); every other field keeps the first-owner rule.

def test_content_fields_keep_every_own_page():
    fields = [_field("contents"), _field("specialisations")]
    facts = [_fact("h", "contents", "Grundlagen der Psychologie", "hub", model=None),
             _fact("m", "contents", "Entwicklungspsychologie", "model"),
             _fact("v", "contents", "Experimentelle Forschung im PC-Labor", "variant"),
             _fact("s1", "specialisations", "Klinische Psychologie", "hub", model=None),
             _fact("s2", "specialisations", "Kriminalpsychologie", "model")]
    kept, rejected = owner_precedence(facts, fields)
    assert sorted(f["id"] for f in kept) == ["h", "m", "s1", "s2", "v"] and rejected == []


def test_content_fields_are_read_from_variant_pages():
    assert "variant" in _field("contents")["owner_pages"]
    assert "variant" in _field("specialisations")["owner_pages"]


def test_planted_other_fields_keep_the_first_owner_rule():
    """PLANT: a duration from a lower owner page must still be rejected (combine is only for
    the listed content fields)."""
    fields = [_field("duration")]
    first = _field("duration")["owner_pages"][0]
    other = _field("duration")["owner_pages"][1]
    kept, rejected = owner_precedence([_fact("a", "duration", "36 Monate", first),
                                       _fact("b", "duration", "48 Monate", other)], fields)
    assert [f["id"] for f in kept] == ["a"] and len(rejected) == 1

"""Gaps per study model (decided 2026-12-02, fact-auditor finding): a field-level fact can exist
while a model the programme offers has none (practice only for Duales Studium, semester_abroad
only for Fernstudium, price only for some time models). Planted errors are inline facts."""
from pipeline.decisions import load_decisions, open_exceptions
from pipeline.fact_decide import auto_decide, log_new_decisions
from pipeline.facts import load_fields

FIELDS = load_fields()
FV, T1, T2 = "Fernstudium Vollzeit", "Fernstudium Teilzeit I", "Fernstudium Teilzeit II"
FERN_ALL = {FV, T1, T2, "Fernstudium"}


def fact(i, field="price", model=FV, value="359 €", status="auto_accepted", **kw):
    f = {"id": i, "field": field, "model": model, "value": value, "quote": "monatlich 359 €",
         "risk": "high", "tier": 1, "status": status, "source_id": "s", "programme": "x"}
    f.update(kw)
    return f


def models_fact(i, value):
    return fact(i, field="study_models", model=None, value=value, risk="low")


def gaps_for(facts, offered, field=None):
    from pipeline.facts import model_gaps
    return [(g["field"], g["model"]) for g in model_gaps(facts, FIELDS, sorted(offered))
            if field is None or g["field"] == field]


# ---- offered_models ----

def test_offered_models_from_values_and_fact_models():
    from pipeline.facts import offered_models
    facts = [models_fact("m", "Fernstudium Vollzeit und im Dualen Studium"),
             fact("p", field="practice", model="Duales myStudium", value="Praxisphase")]
    assert offered_models(facts) == [FV, "Duales Studium", "Duales myStudium"]   # config order


def test_offered_models_ignores_rejected_and_unaccepted():
    from pipeline.facts import offered_models
    facts = [models_fact("m", "Fernstudium Teilzeit I"),
             models_fact("r", "Virtuelles Duales Studium"),
             fact("c", model=T2)]
    facts[1]["status"] = "rejected"
    facts[2]["status"] = "conflict"
    assert offered_models(facts) == [T1]


def test_offered_models_whole_words_only():
    """PLANT: 'Dualer' / 'Teilzeitjob' contain alias text but do not name a model."""
    from pipeline.facts import offered_models
    assert offered_models([models_fact("m", "Teilzeitjob, Vollzeitkraft, Dualer Partner")]) == []


def test_offered_models_sorted_and_approved_counts():
    from pipeline.facts import offered_models
    facts = [models_fact("m", "Teilzeit II, Vollzeit", ), fact("a", model=T1, status="approved")]
    assert offered_models(facts) == [FV, T1, T2]


# ---- model_gaps ----

def test_known_good_price_for_all_fernstudium_time_models():
    facts = [fact(f"p{i}", model=m) for i, m in enumerate([FV, T1, T2])]
    assert gaps_for(facts, FERN_ALL, "price") == []      # and the family itself is not checked


def test_family_not_checked_but_leaf_missing_is_a_gap():
    """PLANT: price only for Vollzeit + Teilzeit I -> Teilzeit II gap; 'Fernstudium' never."""
    facts = [fact("p1", model=FV), fact("p2", model=T1)]
    assert gaps_for(facts, FERN_ALL, "price") == [("price", T2)]


def test_family_checked_when_no_sub_model_offered():
    assert gaps_for([], {"Fernstudium"}, "price") == [("price", "Fernstudium")]


def test_planted_practice_only_for_duales_studium():
    """PLANT: practice fact only for 'Duales Studium'; 'Duales myStudium' is offered too."""
    facts = [fact("pr", field="practice", model="Duales Studium", value="Praxisphase")]
    got = gaps_for(facts, {"Duales Studium", "Duales myStudium"}, "practice")
    assert got == [("practice", "Duales myStudium")]


def test_planted_semester_abroad_only_for_fernstudium():
    """PLANT: a Fernstudium fact covers its time models, not the dual models."""
    facts = [fact("sa", field="semester_abroad", model="Fernstudium", value="ja")]
    got = gaps_for(facts, FERN_ALL | {"Duales Studium"}, "semester_abroad")
    assert got == [("semester_abroad", "Duales Studium")]


def test_model_none_fact_covers_all():
    facts = [fact("pr", field="practice", model=None, value="Praxisphase")]
    assert gaps_for(facts, {FV, "Duales Studium"}, "practice") == []


def test_rejected_and_conflict_facts_cover_nothing():
    """PLANT: the only price facts are rejected / in conflict."""
    facts = [fact("a", model=FV, status="rejected"), fact("b", model=T1, status="conflict")]
    assert gaps_for(facts, {FV, T1}, "price") == [("price", FV), ("price", T1)]


def test_low_risk_model_scope_field_gives_no_model_gap():
    """study_start is scope model but risk low."""
    assert gaps_for([], {FV, "Duales Studium"}, "study_start") == []


def test_gap_shape_and_only_high_risk_model_fields():
    from pipeline.facts import model_gaps
    gaps = model_gaps([], FIELDS, [FV])
    keys = {g["field"] for g in gaps}
    assert keys == {"price", "duration", "ects", "practice", "semester_abroad"}
    g = next(g for g in gaps if g["field"] == "price")
    assert g["model"] == FV and g["label"] == "Preis je Studien- und Zeitmodell"
    assert g["reason"] == "no accepted fact for this study model"


def test_no_offered_models_no_model_gaps():
    from pipeline.facts import model_gaps
    assert model_gaps([], FIELDS, []) == []


# ---- build_fact_file ----

def test_build_fact_file_has_model_gaps_key(tmp_path):
    from pipeline.facts import build_fact_file
    doc = build_fact_file("x", [], FIELDS, tmp_path, {})
    assert doc["model_gaps"] == []


# ---- decisions ----

def run(facts):
    doc = {"programme": "x", "facts": facts, "conflicts": [], "variants": [], "gaps": [],
           "rejected": []}
    return auto_decide(doc, FIELDS, None, "B.A.", ["price", "degree"])


def user(i, **kw):
    return fact(i, status="approved", decided_by="user", **kw)


def test_auto_decide_one_gap_decision_per_model_gap_no_exception():
    facts = [user("m", field="study_models", model=None, value="Vollzeit und Teilzeit I",
                  risk="low"),
             user("p", model=FV)]
    doc, dec = run(facts)
    assert [(g["field"], g["model"]) for g in doc["model_gaps"] if g["field"] == "price"] \
        == [("price", T1)]
    mine = [d for d in dec if d["subject"] == f"field:price:{T1}"]
    assert len(mine) == 1 and mine[0]["action"] == "gap"
    assert T1 in mine[0]["reason"] and "exception_kind" not in mine[0]
    assert len([d for d in dec if str(d["subject"]).startswith("field:") and
                d["subject"].count(":") == 2]) == len(doc["model_gaps"])
    assert not [d for d in dec if d["action"] == "exception" and d["subject"].count(":") == 2]


def test_auto_decide_recomputes_model_gaps_on_final_statuses():
    """PLANT: a stale model_gaps list must not survive; a rejected-by-user fact leaves a gap."""
    facts = [user("m", field="study_models", model=None, value="Vollzeit", risk="low"),
             fact("p", model=FV, status="rejected", decided_by="user")]
    doc = {"programme": "x", "facts": facts, "conflicts": [], "variants": [], "gaps": [],
           "rejected": [], "model_gaps": []}
    doc, _ = auto_decide(doc, FIELDS, None, "B.A.", [])
    assert ("price", FV) in [(g["field"], g["model"]) for g in doc["model_gaps"]]


def test_log_new_decisions_model_gaps_idempotent(tmp_path):
    facts = [user("m", field="study_models", model=None, value="Vollzeit und Teilzeit I",
                  risk="low"), user("p", model=FV)]
    _, dec = run(facts)
    assert log_new_decisions(tmp_path, "x", dec) > 0
    assert any(d["subject"] == f"field:price:{T1}" for d in load_decisions(tmp_path, "x"))
    assert log_new_decisions(tmp_path, "x", dec) == 0
    assert not [e for e in open_exceptions(load_decisions(tmp_path, "x"))
                if e["subject"].count(":") == 2]

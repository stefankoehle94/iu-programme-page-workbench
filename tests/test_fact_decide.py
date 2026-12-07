"""Facts decide themselves (Stefan, 2026-12-02): every accepted, trimmed, rejected or gap fact
gets a reason and evidence; only top-fact gaps and unresolved conflicts reach the user."""
import pytest

from pipeline.fact_decide import auto_decide, closeness, log_new_decisions
from pipeline.decisions import load_decisions, open_exceptions
from pipeline.facts import load_fields
from tests.test_facts_gates import IU_ID, SOURCES_CFG, X_ID, Y_ID, sources_dir  # noqa: F401

V_ID = "src_iu-de_bachelor_v"     # second price page, model vollzeit
FIELDS = load_fields()
TOP = ["price", "degree"]


def fact(i, **kw):
    f = {"id": i, "field": "price", "model": "Fernstudium Vollzeit", "value": "359 €",
         "quote": "monatlich 359 €", "risk": "high", "tier": 1, "status": "needs_review",
         "source_id": X_ID, "programme": "x", "review_reasons": ["high_risk"]}
    f.update(kw)
    return f


def run(facts, sources_dir, conflicts=(), variants=()):  # noqa: F811
    doc = {"programme": "x", "facts": facts, "conflicts": list(conflicts),
           "variants": list(variants), "gaps": [], "rejected": []}
    return auto_decide(doc, FIELDS, sources_dir, "B.A.", TOP)


def by_id(doc):
    return {f["id"]: f for f in doc["facts"]}


def test_clean_fact_accepted_with_reason(sources_dir):  # noqa: F811
    doc, dec = run([fact("a")], sources_dir)
    assert by_id(doc)["a"]["status"] == "auto_accepted"
    d = next(d for d in dec if d["subject"] == "a")
    assert d["action"] == "accept" and d["reason"] and d["evidence"]["quote_found"] is True


def test_value_beyond_quote_is_trimmed_to_quote(sources_dir):  # noqa: F811
    """PLANT: value adds 'inklusive Laptop' -> value becomes the quote, never kept as is."""
    doc, dec = run([fact("a", value="359 € inklusive Laptop")], sources_dir)
    f = by_id(doc)["a"]
    assert f["status"] == "auto_accepted" and f["value"] == "monatlich 359 €"
    d = next(d for d in dec if d["subject"] == "a")
    assert d["action"] == "trim" and d["evidence"]["original_value"] == "359 € inklusive Laptop"
    assert d["evidence"]["value"] == "monatlich 359 €"          # the log shows the new value


def test_master_fact_rejected(sources_dir):  # noqa: F811
    """PLANT: a Master rule on a Bachelor page."""
    doc, dec = run([fact("a", field="admission_ohne_abitur", value="für Deinen Master",
                         quote="Preis liegt bei monatlich 359 €")], sources_dir)
    assert by_id(doc)["a"]["status"] == "rejected"


def test_quote_gone_rejected(sources_dir):  # noqa: F811
    """PLANT: the saved page no longer has the quote."""
    doc, _ = run([fact("a", quote="gibt es nicht mehr")], sources_dir)
    assert by_id(doc)["a"]["status"] == "rejected"


def test_conflict_programme_page_beats_iu_page(sources_dir):  # noqa: F811
    a = fact("own", status="conflict", review_reasons=["conflict"])
    b = fact("iu", status="conflict", value="259 €", quote="ab monatlich 259 € je nach Programm",
             source_id=IU_ID, review_reasons=["conflict"])
    doc, dec = run([a, b], sources_dir,
                   conflicts=[{"field": "price", "model": "Fernstudium Vollzeit",
                               "fact_ids": ["own", "iu"]}])
    assert by_id(doc)["own"]["status"] == "auto_accepted"
    assert by_id(doc)["iu"]["status"] == "rejected"


def test_unresolved_conflict_is_exception_and_gap(sources_dir):  # noqa: F811
    """PLANT: two programme pages, same tier, different numbers -> no guess."""
    a = fact("x1", status="conflict", review_reasons=["conflict"])
    b = fact("y1", status="conflict", value="399 €", quote="monatlich 399 €", source_id=V_ID,
             model="Fernstudium Vollzeit", review_reasons=["conflict"])  # a price needs its model
    doc, dec = run([a, b], sources_dir,
                   conflicts=[{"field": "price", "model": "Fernstudium Vollzeit",
                               "fact_ids": ["x1", "y1"]}])
    assert {by_id(doc)[i]["status"] for i in ("x1", "y1")} == {"conflict"}
    exc = [d for d in dec if d["action"] == "exception"]
    assert any(d["exception_kind"] == "unresolved_conflict" for d in exc)
    # one card per problem: the conflict card already asks about price (review 2026-12-02)
    assert not any(d["exception_kind"] == "top_fact_gap" and d["subject"] == "field:price"
                   for d in exc)
    assert next(g for g in doc["gaps"] if g["field"] == "price")["reason"] == "conflict unresolved"


def test_same_meaning_keeps_closest_to_quote(sources_dir):  # noqa: F811
    a = fact("close", field="nc", risk="low", model=None, value="monatlich 359 €",
             review_reasons=["same_meaning"])
    b = fact("loose", field="nc", risk="low", model=None, value="monatlich",
             quote="Alternativ monatlich 399 €.", source_id=Y_ID, review_reasons=["same_meaning"])
    doc, _ = run([a, b], sources_dir,
                 variants=[{"field": "nc", "model": None, "fact_ids": ["close", "loose"]}])
    st = {i: by_id(doc)[i]["status"] for i in ("close", "loose")}
    assert list(st.values()).count("auto_accepted") == 1


def test_top_fact_gap_is_exception_other_gap_is_not(sources_dir):  # noqa: F811
    doc, dec = run([fact("a")], sources_dir)
    exc = {d["subject"] for d in dec if d["action"] == "exception"}
    assert "field:degree" in exc and "field:ects" not in exc
    assert any(d["action"] == "gap" and d["subject"] == "field:ects" for d in dec)


def test_user_decision_is_never_redecided(sources_dir):  # noqa: F811
    doc, dec = run([fact("a", status="rejected", decided_by="user")], sources_dir)
    assert by_id(doc)["a"]["status"] == "rejected"
    assert not [d for d in dec if d["subject"] == "a"]


def test_every_decision_has_reason_and_valid_step(sources_dir):  # noqa: F811
    _, dec = run([fact("a"), fact("b", value="359 € extra Bonus")], sources_dir)
    assert dec and all(d["reason"] and d["step"] == "facts" for d in dec)


def test_closeness():
    assert closeness({"value": "monatlich 359 €", "quote": "monatlich 359 €"}) == 1.0
    assert closeness({"value": "teuer", "quote": "monatlich 359 €"}) == 0.0


def test_log_only_changed_decisions(tmp_path, sources_dir):  # noqa: F811
    _, dec = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec)
    n = len(load_decisions(tmp_path, "x"))
    log_new_decisions(tmp_path, "x", dec)            # same run again: nothing new
    assert len(load_decisions(tmp_path, "x")) == n
    assert any(e["exception_kind"] == "top_fact_gap" for e in open_exceptions(load_decisions(tmp_path, "x")))


def test_rerun_gives_same_decisions(tmp_path, sources_dir):  # noqa: F811
    """PLANT: a pipeline 'rejected' must not be kept as if a human decided it."""
    from pipeline.facts import merge_with_previous
    a = fact("close", field="nc", risk="low", model=None, value="monatlich 359 €")
    b = fact("loose", field="nc", risk="low", model=None, value="Alternativ monatlich",
             quote="Alternativ monatlich 399 €.", source_id=Y_ID)
    v = [{"field": "nc", "model": None, "fact_ids": ["close", "loose"]}]
    import copy
    first, _ = run(copy.deepcopy([a, b]), sources_dir, variants=v)
    new = {"programme": "x", "facts": copy.deepcopy([a, b]), "conflicts": [], "variants": v,
           "gaps": [], "rejected": []}
    merged = merge_with_previous(new, first, FIELDS)
    second, _ = auto_decide(merged, FIELDS, sources_dir, "B.A.", TOP)
    assert {f["id"]: f["status"] for f in first["facts"]} == \
        {f["id"]: f["status"] for f in second["facts"]}


# ---- code review round 2026-12-02 ----

def test_facts_run_never_closes_other_steps_exceptions(tmp_path, sources_dir):  # noqa: F811
    """PLANT (blocker): an open build exception must survive a facts run."""
    from pipeline.decisions import append_decision
    append_decision(tmp_path, "x", step="write", subject="page", action="exception",
                    exception_kind="hard_fail_3x", reason="Du check fails 3x", evidence={})
    _, dec = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec)
    assert any(e["step"] == "write" for e in open_exceptions(load_decisions(tmp_path, "x")))


def test_resolved_exception_does_not_come_back(tmp_path, sources_dir):  # noqa: F811
    """PLANT (blocker): the user accepted the gap; the same gap must not reopen on re-run."""
    from pipeline.decisions import append_decision
    _, dec = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec)
    for e in open_exceptions(load_decisions(tmp_path, "x")):
        append_decision(tmp_path, "x", step="facts", subject=e["subject"], action="resolve",
                        reason="gap accepted", evidence={}, who="user", overrules=e["id"])
    _, dec2 = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec2)
    assert open_exceptions(load_decisions(tmp_path, "x")) == []


def test_conflict_with_user_approved_fact_is_found(sources_dir):  # noqa: F811
    """PLANT (blocker): user approved 36 Monate; a pipeline fact says 48 -> it must lose."""
    a = fact("user", field="duration", value="36 Monate", quote="monatlich 359 €",
             status="approved", decided_by="user")
    b = fact("pipe", field="duration", value="monatlich 399 €", quote="monatlich 399 €",
             source_id=Y_ID)
    doc, _ = run([a, b], sources_dir)
    assert by_id(doc)["user"]["status"] == "approved"
    assert by_id(doc)["pipe"]["status"] == "rejected"


def test_contradicting_months_are_not_same_meaning(sources_dir):  # noqa: F811
    """PLANT (blocker): 'Start im Oktober' vs 'Start im April' is a contradiction, not wording."""
    from pipeline.facts import detect_conflicts
    fs = [{"id": "o", "field": "study_start", "model": "M", "value": "Start im Oktober"},
          {"id": "a", "field": "study_start", "model": "M", "value": "Start im April"}]
    assert len(detect_conflicts(fs)) == 1


def test_negated_vs_plain_is_a_conflict():
    """'mit NC' vs 'ohne NC' contradicts; 'ohne NC' vs 'kein NC' does not."""
    from pipeline.facts import detect_conflicts
    mk = lambda i, v: {"id": i, "field": "nc", "model": None, "value": v}  # noqa: E731
    assert len(detect_conflicts([mk("a", "mit NC"), mk("b", "ohne NC")])) == 1
    assert detect_conflicts([mk("a", "kein NC"), mk("b", "ohne NC")]) == []


def test_master_word_in_extra_words_is_not_a_master_reject(sources_dir):  # noqa: F811
    """PLANT: 'Masterstudium' as an extra word must trim, not hard-reject."""
    doc, dec = run([fact("a", risk="low", field="contents",
                         value="monatlich 359 € Masterstudium")], sources_dir)
    assert by_id(doc)["a"]["status"] == "auto_accepted"


def test_unresolved_top_conflict_gives_one_card_not_two(sources_dir):  # noqa: F811
    a = fact("x1")
    b = fact("y1", value="399 €", quote="monatlich 399 €", source_id=V_ID,
             model="Fernstudium Vollzeit")
    _, dec = run([a, b], sources_dir)
    kinds = [d["exception_kind"] for d in dec if d["action"] == "exception"
             and "price" in d["subject"]]
    assert kinds == ["unresolved_conflict"]


def test_gap_closed_is_logged(tmp_path, sources_dir):  # noqa: F811
    _, dec = run([fact("a")], sources_dir)                      # degree is a gap
    log_new_decisions(tmp_path, "x", dec)
    deg = fact("d", field="degree", model=None, risk="high", value="monatlich 359 €")
    _, dec2 = run([fact("a"), deg], sources_dir)
    log_new_decisions(tmp_path, "x", dec2)
    from pipeline.decisions import latest
    assert latest(load_decisions(tmp_path, "x"))["field:degree"]["action"] == "filled"


def test_general_fact_decided_once_across_model_groups(sources_dir):  # noqa: F811
    """A general (all models) fact in two model groups ends with ONE consistent status."""
    g = fact("gen", model=None, value="359 €")
    m1 = fact("m1", model="Fernstudium Vollzeit", value="359 €")
    m2 = fact("m2", model="Fernstudium Teilzeit I", value="monatlich 399 €",
              quote="monatlich 399 €", source_id=Y_ID)
    doc, dec = run([g, m1, m2], sources_dir)
    subj = [d for d in dec if d["subject"] == "gen"]
    assert len(subj) == 1


def test_changed_gap_reason_is_logged_again(tmp_path):
    """A gap whose reason changed (e.g. no longer waiting for a hand-saved page) gets a new line;
    the same reason again writes nothing."""
    d1 = {"step": "facts", "subject": "field:accreditation", "action": "gap",
          "reason": "No accepted fact (waiting for hand-saved source).", "evidence": {"field": "accreditation"}}
    d2 = {**d1, "reason": "No accepted fact (independent source checked, no matching statement)."}
    assert log_new_decisions(tmp_path, "x", [d1]) == 1
    assert log_new_decisions(tmp_path, "x", [d1]) == 0
    assert log_new_decisions(tmp_path, "x", [d2]) == 1


def _gap_exc(reason):
    return {"step": "facts", "subject": "field:state_recognition", "action": "exception",
            "exception_kind": "top_fact_gap", "reason": "Top fact missing.",
            "evidence": {"gap_reason": reason}}


def test_plant_changed_exception_evidence_leaves_one_open_exception(tmp_path):
    """PLANT (seen 2026-12-02: 6 copies of one exception): the same exception with new
    evidence replaces the old one; exactly one stays open."""
    from pipeline.fact_decide import log_new_decisions
    for reason in ("reason A", "reason B", "reason C"):
        log_new_decisions(tmp_path, "x", [_gap_exc(reason)])
    still = [e for e in open_exceptions(load_decisions(tmp_path, "x"))
             if e["subject"] == "field:state_recognition"]
    assert len(still) == 1 and still[0]["evidence"]["gap_reason"] == "reason C"


def test_old_duplicate_exceptions_are_closed_on_the_next_run(tmp_path):
    """Logs written before the fix hold several open copies; the next run closes all but the
    newest, even when nothing changed."""
    from pipeline.decisions import append_decision
    from pipeline.fact_decide import log_new_decisions
    for reason in ("reason A", "reason B"):
        append_decision(tmp_path, "x", **_gap_exc(reason))
    log_new_decisions(tmp_path, "x", [_gap_exc("reason B")])
    still = [e for e in open_exceptions(load_decisions(tmp_path, "x"))
             if e["subject"] == "field:state_recognition"]
    assert len(still) == 1 and still[0]["evidence"]["gap_reason"] == "reason B"


def test_settled_top_fact_gap_stays_closed_when_only_the_fact_count_changes(tmp_path, sources_dir):  # noqa: F811
    """PLANT (the user 2026-12-07): re-extracting facts asked again for Staatliche Anerkennung,
    which the user had settled. Only the number of facts checked had changed: that is not new
    evidence, the card must stay closed."""
    import json as _json
    from pipeline.decisions import append_decision
    _, dec = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec)
    for e in open_exceptions(load_decisions(tmp_path, "x")):
        append_decision(tmp_path, "x", step="facts", subject=e["subject"], action="resolve",
                        reason="gap accepted", evidence={}, who="user", overrules=e["id"])
    _, dec2 = run([fact("a"), fact("b", field="duration", value="36 Monate")], sources_dir)
    for d in dec2:                                  # a later run checked more facts
        if d["action"] == "exception":
            d["evidence"] = {**d["evidence"], "facts_checked": 99}
    log_new_decisions(tmp_path, "x", dec2)
    assert open_exceptions(load_decisions(tmp_path, "x")) == []
    assert _json  # noqa


def test_planted_new_source_url_reopens_a_settled_gap(tmp_path, sources_dir):  # noqa: F811
    """A settled gap whose evidence really changed (a new page to save by hand) asks again."""
    from pipeline.decisions import append_decision
    _, dec = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec)
    opened = open_exceptions(load_decisions(tmp_path, "x"))
    for e in opened:
        append_decision(tmp_path, "x", step="facts", subject=e["subject"], action="resolve",
                        reason="gap accepted", evidence={}, who="user", overrules=e["id"])
    _, dec2 = run([fact("a")], sources_dir)
    for d in dec2:
        if d["action"] == "exception":
            d["evidence"] = {**d["evidence"], "url": "https://www.example.org/new-proof"}
    log_new_decisions(tmp_path, "x", dec2)
    assert len(open_exceptions(load_decisions(tmp_path, "x"))) == len(opened) > 0


def test_a_card_reopened_by_an_older_run_is_closed_again(tmp_path, sources_dir):  # noqa: F811
    """The logs already hold a reopened copy (written before the fix): the next run closes it,
    naming the user's earlier decision."""
    from pipeline.decisions import append_decision
    _, dec = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec)
    for e in open_exceptions(load_decisions(tmp_path, "x")):
        append_decision(tmp_path, "x", step="facts", subject=e["subject"], action="resolve",
                        reason="gap accepted", evidence={}, who="user", overrules=e["id"])
    for d in dec:                                   # the old bug: a copy with a new fact count
        if d["action"] == "exception":
            append_decision(tmp_path, "x", **{**d, "evidence": {**d["evidence"], "facts_checked": 7}})
    assert open_exceptions(load_decisions(tmp_path, "x"))
    _, dec2 = run([fact("a")], sources_dir)
    log_new_decisions(tmp_path, "x", dec2)
    assert open_exceptions(load_decisions(tmp_path, "x")) == []

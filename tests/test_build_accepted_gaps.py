"""Accepted gaps (spec section "Accepted gaps"): a top-fact gap the user accepted in the
Workbench no longer blocks release. Offline, FakeRunner."""
from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, M


def gap_doc():
    """fact_doc() with the state_recognition fact rejected: a top-fact gap."""
    doc = fx.fact_doc()
    next(f for f in doc["facts"] if f["id"] == "f_recog")["status"] = "rejected"
    return doc


def exc(field="state_recognition", eid="d_exc_1", slug="testprogramm", kind="top_fact_gap"):
    return {"at": "2026-12-02T10:00:00Z", "slug": slug, "step": "facts",
            "subject": f"field:{field}", "action": "exception", "reason": "Top fact missing",
            "evidence": {"field": field}, "who": "pipeline", "exception_kind": kind, "id": eid}


def resolve(eid="d_exc_1", who="user", slug="testprogramm", reason="Publish without it",
            field="state_recognition"):
    return {"at": "2026-12-02T11:00:00Z", "slug": slug, "step": "facts",
            "subject": f"field:{field}", "action": "resolve", "reason": reason, "evidence": {},
            "who": who, "overrules": eid, "id": "d_res_1"}


def run(tmp_path, decisions, doc=None):
    return build_page(fx.PROGRAMME, doc or gap_doc(), FakeRunner(), settings=fx.settings(),
                      build_cfg=fx.build_cfg(), models=M, source_urls=fx.make_sources(tmp_path),
                      sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary(),
                      decisions=decisions)


def writer_without_recog():
    out = fx.good_writer_output()
    rec = next(s for s in out["sections"] if s["key"] == "recognition")
    rec["sentences"] = [fx._s("Du schließt das Studium mit dem Abschluss B.A. ab.", ["f_deg"])]
    return out


def run_ok(tmp_path, decisions, doc=None):
    return build_page(fx.PROGRAMME, doc or gap_doc(), FakeRunner(writer_outputs=[writer_without_recog()]),
                      settings=fx.settings(), build_cfg=fx.build_cfg(), models=M,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                      keyword_map=fx.keyword_map_primary(), decisions=decisions)


def test_a_user_accepted_gap_no_longer_blocks_release(tmp_path):
    r = run_ok(tmp_path, [exc(), resolve()])
    assert r["status"] == "auto_released", r["report"]["decision"]
    acc = r["report"]["accepted_gaps"]
    assert [a["field"] for a in acc] == ["state_recognition"]
    assert acc[0]["who"] == "user" and acc[0]["reason"] == "Publish without it"
    assert acc[0]["when"] == "2026-12-02T11:00:00Z" and acc[0]["decision_id"] == "d_res_1"
    assert "state_recognition" in r["report"]["decision"]["reason"]


def test_planted_gap_without_a_user_resolve_still_blocks(tmp_path):
    # PLANTS: the exception, no resolve. Must stay an exception.
    r = run_ok(tmp_path, [exc()])
    assert r["status"] == "exception" and r["report"]["accepted_gaps"] == []


def test_planted_resolve_by_the_pipeline_does_not_count(tmp_path):
    # PLANTS: a resolve with who=pipeline. Must stay an exception.
    r = run_ok(tmp_path, [exc(), resolve(who="pipeline")])
    assert r["status"] == "exception" and r["report"]["accepted_gaps"] == []


def test_planted_resolve_for_another_programme_does_not_count(tmp_path):
    # PLANTS: the exception and resolve belong to another programme. Must stay an exception.
    r = run_ok(tmp_path, [exc(slug="anderes"), resolve(slug="anderes")])
    assert r["status"] == "exception"


def test_planted_resolve_for_another_field_does_not_count(tmp_path):
    # PLANTS: the user accepted the gap of another field. Must stay an exception.
    r = run_ok(tmp_path, [exc(field="price"), resolve(field="price")])
    assert r["status"] == "exception" and r["report"]["accepted_gaps"] == []


def test_planted_resolve_of_another_exception_kind_does_not_count(tmp_path):
    # PLANTS: a user resolve of a conflict exception for the same field. Must stay an exception.
    r = run_ok(tmp_path, [exc(kind="unresolved_conflict"), resolve()])
    assert r["status"] == "exception"


def test_an_accepted_gap_is_void_once_the_field_has_a_usable_fact(tmp_path):
    r = run(tmp_path, [exc(), resolve()], doc=fx.fact_doc())       # f_recog is approved here
    assert r["report"]["accepted_gaps"] == []
    assert r["status"] == "auto_released"


def test_without_decisions_the_gap_blocks(tmp_path):
    r = run_ok(tmp_path, None)
    assert r["status"] == "exception" and r["report"]["accepted_gaps"] == []


def test_rationale_shows_the_accepted_gap(tmp_path):
    from pipeline.build.rationale import build_rationale
    d = [exc(), resolve()]
    r = run_ok(tmp_path, d)
    report = {**r["report"], "status": r["status"]}
    rat = build_rationale("testprogramm", report, r["page"], gap_doc(), fx.keyword_map_primary(),
                          d, fx.build_cfg(), fx.settings())
    rows = [x for x in rat["decisions"] if isinstance(x, dict) and x.get("action") == "gap accepted"]
    assert rows and rows[0]["subject"] == "state_recognition" and rows[0]["reason"] == "Publish without it"
    gap_rows = [x for x in rat["facts"] if isinstance(x, dict) and x.get("value") == "gap"
                and x.get("field") == "state_recognition"]
    assert gap_rows and "gap accepted by the user" in gap_rows[0]["note"]



def test_planted_resolve_without_a_slug_does_not_count(tmp_path):
    # PLANTS: exception and resolve without "slug". Must stay an exception (review 2026-12-02).
    e, r = exc(), resolve()
    e.pop("slug"); r.pop("slug")
    assert run_ok(tmp_path, [e, r])["status"] == "exception"


def test_every_exception_carries_a_diagnosis_key(tmp_path):
    r = run_ok(tmp_path, [exc()])                       # top-fact gap exception from finish()
    assert r["status"] == "exception" and "diagnosis" in r["report"]["decision"]

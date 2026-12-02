"""Helpers for tests/test_build_price_gap.py (price as a top-fact gap) and
tests/test_build_short_name.py. Made-up programme, offline, FakeRunner."""
import copy

from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, M

NOT_RUN_WHEN_GAP = {"price_label": ["price"]}


def exc(field="price", eid="d_exc_p", slug="testprogramm", kind="top_fact_gap"):
    return {"at": "2026-12-02T10:00:00Z", "slug": slug, "step": "facts",
            "subject": f"field:{field}", "action": "exception", "reason": "Top fact missing",
            "evidence": {"field": field}, "who": "pipeline", "exception_kind": kind, "id": eid}


def resolve(eid="d_exc_p", who="user", slug="testprogramm", field="price",
            reason="Publish without a price"):
    return {"at": "2026-12-02T11:00:00Z", "slug": slug, "step": "facts",
            "subject": f"field:{field}", "action": "resolve", "reason": reason, "evidence": {},
            "who": who, "overrules": eid, "id": "d_res_p"}


def doc_without_price() -> dict:
    doc = fx.fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f["field"] != "price"]
    return doc


def doc_with_unlabelled_price() -> dict:
    """Price facts are usable but carry no regular-price evidence: left off the page."""
    doc = fx.fact_doc()
    for f in doc["facts"]:
        f.pop("evidence", None)
    return doc


def writer_without_price() -> dict:
    out = fx.good_writer_output()
    cost = next(s for s in out["sections"] if s["key"] == "cost")
    cost["sentences"] = [fx._s("Hier siehst Du die Kosten.")]
    return out


def cfg_with(not_run_when_gap=NOT_RUN_WHEN_GAP) -> dict:
    cfg = fx.build_cfg()
    if not_run_when_gap is None:
        cfg.pop("not_run_when_gap", None)
    else:
        cfg["not_run_when_gap"] = copy.deepcopy(not_run_when_gap)
    return cfg


def run(tmp_path, *, doc=None, decisions=None, cfg=None, settings=None, writer=None,
        keyword_map=fx.keyword_map_primary, programme=None):
    km = keyword_map() if callable(keyword_map) else keyword_map
    return build_page(programme or fx.PROGRAMME, doc or doc_without_price(),
                      FakeRunner(writer_outputs=[writer or writer_without_price()]),
                      settings=settings or fx.settings(), build_cfg=cfg or cfg_with(), models=M,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                      keyword_map=km, decisions=decisions)

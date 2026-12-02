"""For the Workbench agent monitor (IU · 1–3, 2026-12-02): every tree page has a decision naming
it (evidence.request_id), and tree.json says when a page's sources changed since its build."""
import json

from pipeline.build import command
from pipeline.decisions import load_decisions
from tests.test_page_tree import EchoRunner, TREE_LAYERS, TSLUG, TSRC, _layers_file, troot  # noqa: F401


def _tree(root):
    return json.loads((root / f"data/pages/{TSLUG}/tree.json").read_text(encoding="utf-8"))


def _build(root):
    _layers_file(root, TSLUG, TREE_LAYERS)
    (root / "data/sources" / TSRC / "text.txt").write_text("Seite v1", encoding="utf-8")
    return command.build_tree(TSLUG, EchoRunner(), root=root)


def test_every_tree_page_logs_a_built_decision_naming_it(troot):
    rows = _build(troot)
    built = [d for d in load_decisions(troot / "data/decisions", TSLUG)
             if d.get("step") == "write" and d.get("action") == "built"]
    ids = [r["request_id"] for r in rows if r["request_id"]]
    assert sorted(d["evidence"]["request_id"] for d in built) == sorted(ids)
    for d in built:
        assert set(d["evidence"]) >= {"request_id", "status", "score", "blocked_by"}


def test_report_records_the_hashes_of_cited_sources(troot):
    _build(troot)
    rep = json.loads((troot / f"data/pages/{TSLUG}/report.json").read_text(encoding="utf-8"))
    assert TSRC in rep["source_hashes"] and len(rep["source_hashes"][TSRC]) == 64


def test_fresh_tree_is_not_stale(troot):
    _build(troot)
    pages = _tree(troot)["pages"]
    assert all(p["stale"] is False and p["stale_reason"] is None and p["stale_sources"] == []
               for p in pages if p["built"])


def test_planted_changed_source_marks_its_pages_stale(troot):
    _build(troot)
    (troot / "data/sources" / TSRC / "text.txt").write_text("Seite v2: neuer Preis", encoding="utf-8")
    command.write_tree_index(TSLUG, root=troot)
    pages = _tree(troot)["pages"]
    stale = [p for p in pages if p["stale"]]
    assert stale and all(TSRC in p["stale_sources"] and TSRC in p["stale_reason"] for p in stale)


def test_page_built_before_hashes_existed_is_unknown_never_fresh(troot):
    _build(troot)
    rp = troot / f"data/pages/{TSLUG}/report.json"
    rep = json.loads(rp.read_text(encoding="utf-8"))
    rep.pop("source_hashes")
    rp.write_text(json.dumps(rep), encoding="utf-8")
    command.write_tree_index(TSLUG, root=troot)
    ov = _tree(troot)["pages"][0]
    assert ov["stale"] is None and "not run" in ov["stale_reason"]

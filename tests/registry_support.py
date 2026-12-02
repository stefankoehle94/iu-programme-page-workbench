"""Shared helpers for tests/test_registry.py and tests/planted_errors/registry/*.py.
Builds a temp root with the fake programme "baumtest" (reused from tests/test_page_tree.py)."""
import json
from pathlib import Path

from pipeline import page_selection as ps
from pipeline.build import request as R
from pipeline.build.request import request_id
from tests.test_page_tree import (TFERN, TPROG, TREE_LAYERS, TSLUG, TSRC, V1, V2,  # noqa: F401
                                  _fact_doc, _layers_file)
from tests.test_phase5_offline import make_root

OVERVIEW = f"{TSLUG}__overview"
SM = f"{TSLUG}__study_model__fernstudium"
ID1 = f"{TSLUG}__variant__fernstudium--180-ects-de"
ID2 = f"{TSLUG}__variant__fernstudium--120-ects-de"
V3 = "fernstudium/60-ects-de"
ID3 = f"{TSLUG}__variant__fernstudium--60-ects-de"


def make_troot(tmp_path, layers=TREE_LAYERS):
    """Same root as the `troot` fixture of test_page_tree (+ the layers file when given)."""
    r = make_root(tmp_path, [], extra_programme=TPROG)
    (r / f"data/facts/{TSLUG}.json").write_text(json.dumps(_fact_doc()), encoding="utf-8")
    (r / "data/sources" / TSRC).mkdir(parents=True)
    (r / "data/sources" / TSRC / "meta.json").write_text(json.dumps(
        {"id": TSRC, "url": TPROG["hub_url"], "tier": 1, "fetched_at": "2026-12-02T00:00:00Z"}),
        encoding="utf-8")
    if layers is not None:
        _layers_file(r, TSLUG, layers)
    return r


def synced(tmp_path, layers=TREE_LAYERS):
    """(root, registry module) with the registry synced once."""
    from pipeline import registry
    root = make_troot(tmp_path, layers)
    registry.sync(TSLUG, root=root)
    return root, registry


def ids(entries):
    return [e["id"] for e in entries]


def decisions(root, slug=TSLUG):
    from pipeline.decisions import load_decisions
    return load_decisions(Path(root) / "data" / "decisions", slug)

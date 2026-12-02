"""data/pages/<slug>/tree.json: the index the Workbench reads to show a programme's page tree
(2026-12-02). Built from the reports on disk, so it also works after a run."""
import json

from pipeline.build import command
from tests.test_page_tree import EchoRunner, TREE_LAYERS, TSLUG, _layers_file, troot  # noqa: F401

KEYS = {"request_id", "page_type", "scope", "model", "label", "path", "status", "score", "built"}


def test_tree_json_lists_every_page_of_the_tree_in_order(troot):
    _layers_file(troot, TSLUG, TREE_LAYERS)
    rows = command.build_tree(TSLUG, EchoRunner(), root=troot)
    idx = json.loads((troot / f"data/pages/{TSLUG}/tree.json").read_text(encoding="utf-8"))
    assert [p["request_id"] for p in idx["pages"]] == [r["request_id"] for r in rows if r["request_id"]]
    for p in idx["pages"]:
        assert KEYS <= set(p)
        assert p["built"] is True and (troot / p["path"]).is_file()
        assert p["status"] in ("auto_released", "exception")
    assert idx["pages"][0]["page_type"] == "overview" and idx["pages"][0]["path"] == \
        f"data/pages/{TSLUG}/default.html"


def test_planted_page_without_report_is_listed_as_not_built(troot):
    _layers_file(troot, TSLUG, TREE_LAYERS)
    command.build_tree(TSLUG, EchoRunner(), root=troot)
    idx0 = json.loads((troot / f"data/pages/{TSLUG}/tree.json").read_text(encoding="utf-8"))
    gone = troot / idx0["pages"][-1]["path"]
    gone.parent.joinpath("report.json").unlink()
    idx = command.write_tree_index(TSLUG, root=troot)
    last = idx["pages"][-1]
    assert last["built"] is False and last["status"] == "not built" and last["score"] is None


def test_no_tree_lists_the_overview_and_says_not_run(troot):
    command.build_tree(TSLUG, EchoRunner(), root=troot)
    idx = json.loads((troot / f"data/pages/{TSLUG}/tree.json").read_text(encoding="utf-8"))
    assert [p["page_type"] for p in idx["pages"]] == ["overview"]
    assert idx["layer_pages"] == "not run: no page tree (no layers file and no pages in the brief)"

"""Control (2026-12-03, Rebuild at 16:29): the create path stopped at Images because of a
problem in a manifest that is not the page's own programme; the Workbench then showed the old
page as if it were current; and the run still exited 0.
1. The images step judges only the page's own programme. Anything else is a warning.
2. A stop before Write writes progress.json: "stopped at <step>; the page shown is from <time>".
3. A stop before Write is never ok: exit code 1."""
import json
import os
import shutil
from pathlib import Path

from pipeline import run as run_mod
from pipeline.create import create_page
from pipeline.images import select

REPO = Path(__file__).resolve().parent.parent
ALL_BUILT = {k: True for k in ("research", "facts", "seo", "write")}


def _stub_select(monkeypatch):
    monkeypatch.setattr(select, "select", lambda slug, root, rules: (
        {"programme": slug, "mode": "none", "images": []},
        {"programme": slug, "mode": "none", "candidates": [], "empty_slots": []}))
    monkeypatch.setattr(select, "_download", lambda *a, **k: [])
    monkeypatch.setattr(select, "snapshots", lambda slug, root: [])


def test_plant_bad_site_manifest_is_a_warning_not_a_stop(tmp_path, monkeypatch):
    """Planted: the shared site manifest names a snapshot that does not exist."""
    shutil.copytree(REPO / "config", tmp_path / "config")
    shutil.copytree(REPO / "templates", tmp_path / "templates")
    shutil.copytree(REPO / "tests/fixtures/site_images", tmp_path / "data/images/_site")  # no sources
    _stub_select(monkeypatch)
    out = select.run(["p"], root=tmp_path)
    assert out["_site"]["warnings"], "the stale site manifest must still be reported"
    assert not out["_site"].get("problems")
    assert out["p"]["problems"] == []
    assert select.exit_code(out, ["p"]) == 0


def test_plant_bad_other_programme_never_stops_this_one():
    out = {"_site": {"warnings": ["x"]}, "other": {"problems": ["broken"]},
           "p": {"problems": []}}
    assert select.exit_code(out, ["p"]) == 0
    assert select.exit_code(out, ["other"]) == 1           # its own problem still stops it
    assert select.exit_code({"p": {"problems": ["own broken"]}}, ["p"]) == 1


def _old_page(tmp_path):
    d = tmp_path / "pages" / "x"
    d.mkdir(parents=True)
    (d / "report.json").write_text("{}", encoding="utf-8")
    os.utime(d / "report.json", (1_700_000_000, 1_700_000_000))     # 2023-11-14T22:13:20Z
    (d / "progress.json").write_text(json.dumps({"done": True, "status": "exception"}))
    return d


def test_stop_before_write_says_where_and_how_old_the_page_is(tmp_path):
    """The one stop left (2026-12-07): Write itself is not built, there is nothing to check."""
    d = _old_page(tmp_path)
    out = create_page("x", runner=lambda step, args: (0, "ok"),
                      built={**ALL_BUILT, "write": False, "images": True},
                      decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages")
    assert out["stopped_at"] == "write"
    p = json.loads((d / "progress.json").read_text(encoding="utf-8"))
    assert p["done"] is True and p["stopped_at"] == "write"
    assert p["page_from"] == "2023-11-14T22:13:20+00:00"
    assert "Stopped at Write" in p["message"] and "2023-11-14" in p["message"]
    assert out["page_from"] == p["page_from"]


def test_stop_before_write_without_an_old_page_says_so(tmp_path):
    out = create_page("x", runner=lambda step, args: (0, "ok"),
                      built={**ALL_BUILT, "write": False, "images": True},
                      decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages")
    p = json.loads((tmp_path / "pages/x/progress.json").read_text(encoding="utf-8"))
    assert out["stopped_at"] == "write" == p["stopped_at"] and p["page_from"] is None
    assert "no page yet" in p["message"]


def _cmd(monkeypatch, stopped_at):
    import pipeline.create as create
    from pipeline.build import command
    monkeypatch.setattr(create, "create_page", lambda slug, **kw: {
        "status": "exception", "stopped_at": stopped_at, "outputs": {}})
    monkeypatch.setattr(command, "_page_entry", lambda pid, root: ("x", {"request": {}}))
    monkeypatch.setattr(command, "_log_built", lambda *a: None)
    return run_mod.main(["create", "--page", "x__overview"])


def test_plant_stop_before_write_exits_1(monkeypatch):
    assert _cmd(monkeypatch, "images") == 1


def test_a_finished_build_with_an_exception_still_exits_0(monkeypatch):
    assert _cmd(monkeypatch, "write") == 0

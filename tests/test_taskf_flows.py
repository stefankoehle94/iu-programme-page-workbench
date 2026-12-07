"""Task F: gaps in the Workbench flows for pages with personalisation variants.
Fixtures and fakes only: no live data, no model calls."""
import json

import pytest

from pipeline.build import command
from tests.fixtures.demo_root import SLUG, build_demo_root
from tests.taskf_support import FakeChrome, HookRunner

PID = f"{SLUG}__overview"


@pytest.fixture
def env(tmp_path):
    runner = HookRunner()
    root = build_demo_root(tmp_path / "root", runner=runner)
    return root, runner, FakeChrome(), root / "data/pages" / SLUG


def _alts(d):
    page = json.loads((d / "page.json").read_text(encoding="utf-8"))
    return sorted(page["variants"]["slots"]["hero_hook"]["alternatives"])


# ---------- item 1: a Lighthouse fix never drops an interest's hook ----------

def test_lighthouse_fix_reviser_returning_only_default_keeps_alternatives(env):
    root, runner, chrome, d = env
    before = _alts(d)
    assert len(before) > 1                       # the fixture really has alternatives
    chrome.fixable, runner.reviser_mode = True, "default_only"
    out = command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
    assert "reviser" in runner.calls and out["revised"].startswith("kept")
    assert _alts(d) == before


def test_lighthouse_fix_that_loses_an_alternative_is_thrown_away(tmp_path):
    from tests.taskf_support import JudgeFailsHookAfterRevise
    runner = JudgeFailsHookAfterRevise()
    root = build_demo_root(tmp_path / "root", runner=runner)
    d, chrome = root / "data/pages" / SLUG, FakeChrome()
    before = _alts(d)
    page_before = (d / "page.json").read_bytes()
    chrome.fixable = True
    out = command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
    assert "reviser" in runner.calls
    assert out["revised"].startswith("thrown away") and "alternative" in out["revised"]
    assert _alts(d) == before and (d / "page.json").read_bytes() == page_before


# ---------- item 2: the create card for a layout-shift block is resolved by a passing recheck ----------

def _open_cards(root):
    from pipeline.decisions import load_decisions, open_exceptions
    return open_exceptions(load_decisions(root / "data/decisions", SLUG))


def test_create_card_for_layout_shift_is_resolved_by_a_passing_recheck(tmp_path):
    from pipeline import create
    runner, chrome = HookRunner(), FakeChrome()
    root = build_demo_root(tmp_path / "root", runner=runner, build=False)
    dd = root / "data/decisions"
    chrome.cls = {"cost-": 0.3}

    def step_runner(step, args):
        if step != "write":
            return 0, "ok"
        code, summary = command.build(SLUG, runner, root=root)
        if code == 0:
            lh = command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
            summary += f" · lighthouse {lh['status']}"
        return code, summary

    out = create._create_page(SLUG, runner=step_runner, built={s: True for s in create.STEP_ORDER},
                              decisions_dir=dd, pages_dir=root / "data/pages")
    assert out["status"] == "exception"
    cards = [e for e in _open_cards(root) if e["exception_kind"] == "release_blocked"]
    assert cards                                          # the shift blocks the release
    chrome.cls = {}
    command.recheck_page(PID, root=root, audit=chrome.audit)
    left = [e for e in _open_cards(root) if e["exception_kind"] == "release_blocked"]
    assert left == []                                     # RED before: an orphan card stayed
    rep = json.loads((root / "data/pages" / SLUG / "report.json").read_text(encoding="utf-8"))
    assert rep["status"] == "auto_released"


# ---------- item 4: refresh parks, restores and promotes the page's whole file set ----------

def _sha(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_refresh_keeps_live_lighthouse_and_views_matching_the_live_page(env):
    from pipeline import refresh
    from tests import taskf_support
    root, runner, chrome, d = env
    command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
    live_lh = (d / "lighthouse.json").read_bytes()
    live_views = {p.name: p.read_bytes() for p in (d / ".views").glob("*.html")}
    assert live_views and live_lh
    live_rationale = (d / "rationale.json").read_bytes()
    taskf_support.HOOKS["default"] = "Finde in Ruhe heraus, ob das Studium zu Dir passt."
    try:
        def run():
            code, summary = command.build(SLUG, runner, root=root)
            command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)   # a rebuild audits too
            return code, summary
        code, guard = refresh._rebuild_keeping_release(root, SLUG, "20261207T000000Z", run)
    finally:
        taskf_support.HOOKS["default"] = "Finde heraus, ob Klangökologie zu Dir passt."
    assert guard["page"] == "new version waits"
    # the live folder is exactly what it was: page, audit, views, rationale all from one build
    assert json.loads((d / "lighthouse.json").read_text())["page_sha256"] == _sha(d / "default.html")
    assert (d / "lighthouse.json").read_bytes() == live_lh
    assert {p.name: p.read_bytes() for p in (d / ".views").glob("*.html")} == live_views
    assert (d / "rationale.json").read_bytes() == live_rationale
    # the waiting version carries its own
    v = d / "versions" / "20261207T000000Z"
    assert json.loads((v / "lighthouse.json").read_text())["page_sha256"] == _sha(v / "default.html")
    assert (v / "rationale.json").is_file() and list((v / ".views").glob("*.html"))
    # publishing it brings the version's files, and removes none of them from the live page
    refresh.promote_version(SLUG, "20261207T000000Z", root)
    assert json.loads((d / "lighthouse.json").read_text())["page_sha256"] == _sha(d / "default.html")
    assert (d / "default.html").read_bytes() == (v / "default.html").read_bytes()
    assert (d / "rationale.json").read_bytes() == (v / "rationale.json").read_bytes()
    assert {p.name for p in (d / ".views").glob("*.html")} == {p.name for p in (v / ".views").glob("*.html")}


def test_refresh_restore_removes_files_the_live_page_did_not_have(env):
    from pipeline import refresh
    root, runner, chrome, d = env
    assert not (d / "lighthouse.json").exists()          # never audited
    def run():
        command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)   # the rebuild left an audit
        return 0, ""
    refresh._rebuild_keeping_release(root, SLUG, "20261207T000001Z", run)
    assert not (d / "lighthouse.json").exists() and not (d / ".views").exists()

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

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

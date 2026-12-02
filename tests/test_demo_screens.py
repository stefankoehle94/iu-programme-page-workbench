"""Part 1 step 3 with the Page builder: every Workbench screen renders the made-up demo programme
(tests/fixtures/demo_root.py, built offline) and shows each page state the way it is, never as
fine when it isn't."""
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tests.fixtures.demo_root import build_demo_root

REPO = Path(__file__).resolve().parents[1]
MAIN = str(REPO / "app" / "main.py")


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    root = tmp_path_factory.mktemp("demo")
    build_demo_root(root)
    if not (root / "docs").exists():                     # Rules screen documents
        shutil.copytree(REPO / "docs", root / "docs",
                        ignore=shutil.ignore_patterns("mockups", "screenshots", "*.png"))
    return root


def _slug(demo):
    import yaml
    return yaml.safe_load((demo / "config/programmes.yaml").read_text())["programmes"][0]["slug"]


def _run(demo, monkeypatch, **qp):
    monkeypatch.setenv("WORKBENCH_ROOT", str(demo))
    at = AppTest.from_file(MAIN, default_timeout=90)
    for k, v in qp.items():
        at.query_params[k] = v
    at.run()
    assert not at.exception, at.exception
    return at


def _texts(at) -> str:
    out = []
    for kind in ("html", "markdown", "caption", "header", "subheader", "title", "expander", "error"):
        for el in at.get(kind):
            for attr in ("body", "value", "label"):
                v = getattr(el.proto, attr, None)
                if isinstance(v, str):
                    out.append(v)
    return "\n".join(out)


@pytest.mark.parametrize("screen", ["pages", "workspace", "how", "rules", "system"])
def test_every_screen_renders_the_demo_programme(demo, monkeypatch, screen):
    _run(demo, monkeypatch, screen=screen)


def test_overview_lists_its_blocked_pages(demo, monkeypatch):
    t = _texts(_run(demo, monkeypatch, screen="pages"))
    assert "Klang" in t and "held back" in t


def test_tree_shows_the_programme_aggregate(demo, monkeypatch):
    t = _texts(_run(demo, monkeypatch, screen="workspace", page=_slug(demo)))
    assert "pages blocked" in t


@pytest.mark.parametrize("pid,expect", [
    ("__overview", "held back"),
    ("__study_model__fernstudium", "held back"),
    ("__study_model__duales-studium", "released"),
    ("__variant__fernstudium--teilzeit", "removed"),
    ("__variant__fernstudium--kompakt", "waits for your decision"),
])
def test_each_page_state_reads_as_it_is(demo, monkeypatch, pid, expect):
    slug = _slug(demo)
    at = _run(demo, monkeypatch, screen="workspace", page=slug, pid=slug + pid)
    caption = next(c.proto.body for c in at.caption if " · " in c.proto.body and "checks" not in c.proto.body)
    assert expect in caption


def test_plant_blocked_page_shows_its_failing_check_first(demo, monkeypatch):
    """PLANT: the overview is blocked by iu_framing; its first check row must be a failure."""
    slug = _slug(demo)
    at = _run(demo, monkeypatch, screen="workspace", page=slug, pid=slug + "__overview")
    rows = [e.proto.label for e in at.expander if e.proto.label[:1] in "✕○!✓"]
    assert rows[0].startswith("✕")


def test_plant_unbuilt_pages_never_show_passed_checks(demo, monkeypatch):
    slug = _slug(demo)
    for pid in ("__variant__fernstudium--teilzeit", "__variant__fernstudium--kompakt"):
        at = _run(demo, monkeypatch, screen="workspace", page=slug, pid=slug + pid)
        summary = _texts(at).split("wb-checksum")[1].split("</div>")[0]
        assert "not run" in summary and "✓" not in summary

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


def test_overview_lists_the_programme_with_its_real_page_status(demo, monkeypatch):
    """The demo overview page is auto-released; it shows that word, never a made-up state.
    (Before Phase B this passed only via the "0 held back" KPI tile label.)"""
    t = _texts(_run(demo, monkeypatch, screen="pages"))
    assert "Klang" in t and "wb-tag-done'>Released<" in t










def test_r1_one_primary_on_the_demo_page_view(demo, monkeypatch):
    """R1: exactly one primary. Nothing waits on the demo page → it is Rebuild this page;
    something waits → its own button leads instead."""
    at = _run(demo, monkeypatch, screen="workspace", page=_slug(demo))
    prim = [b for b in at.button if b.proto.type == "primary"] + \
           [b for b in at.get("link_button") if getattr(b.proto, "type", "") == "primary"]
    assert len(prim) == 1 and prim[0].key != "pd-rebuild"     # a check needs the user: it leads

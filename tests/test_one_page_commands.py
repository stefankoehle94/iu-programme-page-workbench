"""One-page commands for the Workbench page workspace (Control 2026-12-02):
  command.rebuild_page(page_id, runner, root=)   CLI: build --page <id>
  command.recheck_page(page_id, root=, lighthouse=True, audit=None)   CLI: recheck --page <id>
recheck never rewrites the page (page.json, default.html, report.json byte-identical), makes no
model call, writes recheck.json and logs a decision with request_id. A missing Lighthouse result
is "not run", never a pass. Offline (EchoRunner), Lighthouse faked."""
import json

import pytest

from pipeline import registry
from pipeline.build import command
from tests.fixtures import demo_root as demo
from tests.test_phase5_offline import EchoRunner


OV = f"{demo.SLUG}__overview"


@pytest.fixture
def built(tmp_path):
    return demo.build_demo_root(tmp_path / "root")


def _folder(root, pid):
    return root / registry.get(pid, root=root)["build"]["report_path"].rsplit("/", 1)[0]


def _snapshot(folder):
    return {f: (folder / f).read_bytes() for f in ("page.json", "default.html", "report.json")}


class NoModel:
    def __call__(self, **kw):
        raise AssertionError("recheck must not call a model")


def test_recheck_changes_nothing_and_writes_its_result(built):
    folder = _folder(built, OV)
    before = _snapshot(folder)
    out = command.recheck_page(OV, root=built, lighthouse=False)
    assert _snapshot(folder) == before
    saved = json.loads((folder / "recheck.json").read_text(encoding="utf-8"))
    assert saved["request_id"] == OV and saved["checks"] == out["checks"]
    assert {"claims_cited", "keyword_fit"} <= {c["name"] for c in out["checks"]}


def test_recheck_finds_a_planted_error_in_the_built_html(built):
    """Plant: the built HTML is edited after the build (a second primary CTA). The recheck must
    fail one_primary_cta although report.json still says the page passed."""
    folder = _folder(built, OV)
    html = (folder / "default.html").read_text(encoding="utf-8")
    cta = html[html.index("<a", html.index('data-cta="primary"') - 200):]
    tag = cta[:cta.index("</a>") + 4]
    (folder / "default.html").write_text(html.replace("</main>", tag + "</main>"), encoding="utf-8")
    out = command.recheck_page(OV, root=built, lighthouse=False)
    assert "one_primary_cta" in out["failed"]


def test_recheck_without_a_lighthouse_result_is_not_run(built):
    def no_chrome(root, slug, rel, cfg):
        raise RuntimeError("Chrome not found")
    out = command.recheck_page(OV, root=built, audit=no_chrome)
    lh = next(c for c in out["checks"] if c["name"] == "lighthouse")
    assert lh["status"] == "not_run" and "audit failed" in out["lighthouse"]


def test_recheck_audits_the_overview_folder(built):
    seen = []
    command.recheck_page(OV, root=built, audit=lambda r, s, rel, c: seen.append(rel))
    assert seen == [""]


def test_recheck_is_logged_with_the_request_id(built):
    from pipeline.decisions import load_decisions
    command.recheck_page(OV, root=built, lighthouse=False)
    rows = [d for d in load_decisions(built / "data/decisions", demo.SLUG)
            if d.get("action") == "recheck"]
    assert rows and rows[-1]["evidence"]["request_id"] == OV


def test_recheck_of_an_unbuilt_or_unknown_page_fails_plainly(tmp_path):
    root = demo.build_demo_root(tmp_path / "root", build=False)
    with pytest.raises(ValueError, match="not built"):
        command.recheck_page(OV, root=root, lighthouse=False)
    with pytest.raises(ValueError, match="unknown page"):
        command.recheck_page(f"{demo.SLUG}__variant__nope--x", root=root, lighthouse=False)


def test_rebuild_page_rebuilds_the_overview(built):
    ov = _folder(built, OV)
    (ov / "default.html").write_text("<html>broken</html>", encoding="utf-8")
    code, summary = command.rebuild_page(OV, EchoRunner(), root=built)
    assert OV in summary and code == 0
    assert "broken" not in (ov / "default.html").read_text(encoding="utf-8")
    assert registry.get(OV, root=built)["build"] is not None


def test_cli_has_both_commands():
    import pipeline.run as run
    src = open(run.__file__, encoding="utf-8").read()
    assert '"--page"' in src and 'add_parser("recheck"' in src

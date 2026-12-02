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
from tests import registry_support as rs
from tests.test_phase5_offline import EchoRunner


@pytest.fixture
def built(tmp_path):
    root = rs.make_troot(tmp_path)
    command.build_tree(rs.TSLUG, EchoRunner(), root=root)
    return root


def _folder(root, pid):
    return root / registry.get(pid, root=root)["build"]["report_path"].rsplit("/", 1)[0]


def _snapshot(folder):
    return {f: (folder / f).read_bytes() for f in ("page.json", "default.html", "report.json")}


class NoModel:
    def __call__(self, **kw):
        raise AssertionError("recheck must not call a model")


def test_recheck_changes_nothing_and_writes_its_result(built):
    folder = _folder(built, rs.SM)
    before = _snapshot(folder)
    out = command.recheck_page(rs.SM, root=built, lighthouse=False)
    assert _snapshot(folder) == before
    saved = json.loads((folder / "recheck.json").read_text(encoding="utf-8"))
    assert saved["request_id"] == rs.SM and saved["checks"] == out["checks"]
    assert {"claims_cited", "keyword_fit", "links"} <= {c["name"] for c in out["checks"]}


def test_recheck_finds_a_planted_error_in_the_built_html(built):
    """Plant: the built HTML is edited after the build (a second primary CTA). The recheck must
    fail one_primary_cta although report.json still says the page passed."""
    folder = _folder(built, rs.SM)
    html = (folder / "default.html").read_text(encoding="utf-8")
    cta = html[html.index("<a", html.index('data-cta="primary"') - 200):]
    tag = cta[:cta.index("</a>") + 4]
    (folder / "default.html").write_text(html.replace("</main>", tag + "</main>"), encoding="utf-8")
    out = command.recheck_page(rs.SM, root=built, lighthouse=False)
    assert "one_primary_cta" in out["failed"]


def test_recheck_without_a_lighthouse_result_is_not_run(built):
    def no_chrome(root, slug, rel, cfg):
        raise RuntimeError("Chrome not found")
    out = command.recheck_page(rs.SM, root=built, audit=no_chrome)
    lh = next(c for c in out["checks"] if c["name"] == "lighthouse")
    assert lh["status"] == "not_run" and "audit failed" in out["lighthouse"]


def test_recheck_audits_the_right_folder(built):
    seen = []
    command.recheck_page(rs.OVERVIEW, root=built, audit=lambda r, s, rel, c: seen.append(rel))
    command.recheck_page(rs.SM, root=built, audit=lambda r, s, rel, c: seen.append(rel))
    assert seen[0] == "" and seen[1] == "study_model/fernstudium"


def test_recheck_is_logged_with_the_request_id(built):
    command.recheck_page(rs.SM, root=built, lighthouse=False)
    rows = [d for d in rs.decisions(built) if d.get("action") == "recheck"]
    assert rows and rows[-1]["evidence"]["request_id"] == rs.SM


def test_recheck_of_an_unbuilt_or_unknown_page_fails_plainly(tmp_path):
    root = rs.make_troot(tmp_path)
    registry.sync(rs.TSLUG, root)
    with pytest.raises(ValueError, match="not built"):
        command.recheck_page(rs.SM, root=root, lighthouse=False)
    with pytest.raises(ValueError, match="unknown page"):
        command.recheck_page(f"{rs.TSLUG}__variant__nope--x", root=root, lighthouse=False)


def test_rebuild_page_rebuilds_only_that_page(built):
    sm, ov = _folder(built, rs.SM), _folder(built, rs.OVERVIEW)
    ov_before = (ov / "report.json").read_bytes()
    (sm / "default.html").write_text("<html>broken</html>", encoding="utf-8")
    code, summary = command.rebuild_page(rs.SM, EchoRunner(), root=built)
    assert rs.SM in summary
    assert "broken" not in (sm / "default.html").read_text(encoding="utf-8")
    assert (ov / "report.json").read_bytes() == ov_before
    assert registry.get(rs.SM, root=built)["build"] is not None


def test_rebuild_page_refuses_a_switched_off_page(built):
    registry.set_switch(rs.SM, False, "test", root=built)
    with pytest.raises(ValueError, match="not built"):
        command.rebuild_page(rs.SM, EchoRunner(), root=built)


def test_cli_has_both_commands():
    import pipeline.run as run
    src = open(run.__file__, encoding="utf-8").read()
    assert '"--page"' in src and 'add_parser("recheck"' in src

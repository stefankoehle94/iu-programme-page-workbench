"""Lighthouse and the layout-shift gate are switched off (the user 2026-12-07: "put them on the
side under a 'not implemented' flag and dont run them"). config/lighthouse.yaml `enabled: false`
as shipped. Off: nothing calls Lighthouse (build, recheck, lighthouse_fix, the CLI), the two
checks are neither "not run" nor a blocker, the "Layout not checked" card never opens, and the
Workbench lists both under "Not implemented". On: the old behaviour is back.
This module reads the config as shipped (tests/conftest.py); the switch-on tests use a copy."""
import json

import pytest

from app import page_checks
from pipeline import lighthouse
from pipeline.build import command
from pipeline.decisions import load_decisions, open_exceptions
from tests.test_personalise_lighthouse import _fake_audit, _variants_demo


@pytest.fixture
def switch_on(monkeypatch, tmp_path):
    copy = tmp_path / "lighthouse_on.yaml"
    text = lighthouse.CONFIG.read_text(encoding="utf-8")
    copy.write_text(text.replace("\nenabled: false\n", "\nenabled: true\n"), encoding="utf-8")
    monkeypatch.setattr(lighthouse, "CONFIG", copy)


def _no_lighthouse(*a, **k):
    raise AssertionError("Lighthouse was called while it is switched off")


def _cards(root, slug, kind):
    return [e for e in open_exceptions(load_decisions(root / "data" / "decisions", slug))
            if e.get("exception_kind") == kind]


def test_it_ships_switched_off():
    assert lighthouse.lighthouse_enabled() is False


def test_a_config_without_the_key_keeps_the_old_behaviour():
    assert lighthouse.lighthouse_enabled({"form_factors": ["mobile"]}) is True
    assert lighthouse.lighthouse_enabled({"enabled": False}) is False


def test_both_rows_are_listed_as_not_implemented():
    from pipeline.build.inputs import load_build_config
    rows = lighthouse.not_implemented_rows(load_build_config())
    assert sorted(r["key"] for r in rows) == ["lighthouse", "no_layout_shift"]
    html = page_checks.not_implemented_html(rows)
    assert "Not implemented" in html and "Fast and accessible" in html \
        and "No layout shift in any variation" in html
    assert page_checks.not_implemented_html([]) == ""


def test_switched_off_rows_are_not_in_groups_or_catalogue():
    from pipeline.build.inputs import load_build_config
    cfg = lighthouse.without_switched_off(load_build_config())
    assert "lighthouse" not in cfg["checks"] and "no_layout_shift" not in cfg["checks"]
    assert all("lighthouse" not in g["checks"] and "no_layout_shift" not in g["checks"]
               for g in cfg["check_groups"])
    assert "Performance" not in [g["label"] for g in cfg["check_groups"]]   # no empty group left


def test_switch_on_keeps_the_config_untouched(switch_on):
    from pipeline.build.inputs import load_build_config
    cfg = load_build_config()
    assert lighthouse.without_switched_off(cfg) is cfg
    assert lighthouse.not_implemented_rows(cfg) == []


def test_workbench_rows_leave_out_both_checks_even_with_variants():
    rows = page_checks.check_rows({}, None, lighthouse.load_lighthouse_config(), has_variants=True)
    assert not [r for r in rows if r["name"] in ("lighthouse", "no_layout_shift")]


def test_workbench_rows_come_back_when_switched_on(switch_on):
    rows = page_checks.check_rows({}, None, lighthouse.load_lighthouse_config(), has_variants=True)
    assert {"lighthouse", "no_layout_shift"} <= {r["name"] for r in rows}


def test_an_older_recheck_row_is_hidden_too():
    recheck = {"page_sha256": "x", "checks": [{"name": "no_layout_shift", "status": "not_run",
                                               "kind": "gate", "issues": []}]}
    rows = page_checks.check_rows({}, None, lighthouse.load_lighthouse_config(), recheck, "x",
                                  has_variants=True)
    assert not [r for r in rows if r["name"] == "no_layout_shift"]


def test_recheck_never_calls_lighthouse_and_blocks_nothing(tmp_path):
    root, pid, folder, slug = _variants_demo(tmp_path)
    before = json.loads((folder / "report.json").read_text("utf-8"))
    out = command.recheck_page(pid, root=root, lighthouse=True, audit=_no_lighthouse)
    names = {c["name"] for c in out["checks"]}
    assert out["lighthouse"] == "switched off"
    assert not names & {"lighthouse", "no_layout_shift"}
    assert not set(out["failed"]) & {"lighthouse", "no_layout_shift"}
    assert not set(out["not_run"]) & {"lighthouse", "no_layout_shift"}
    after = json.loads((folder / "report.json").read_text("utf-8"))
    assert after["status"] == before["status"] == "auto_released"      # release not blocked
    assert not _cards(root, slug, "layout_not_checked") and not _cards(root, slug, "release_blocked")


def test_lighthouse_fix_never_calls_lighthouse_or_a_model(tmp_path):
    root, pid, folder, slug = _variants_demo(tmp_path)
    before = (folder / "report.json").read_bytes()

    def no_model(**kw):
        raise AssertionError("no model call while Lighthouse is off")
    out = command.lighthouse_fix(pid, no_model, root=root, audit=_no_lighthouse)
    assert out["status"] == "switched_off"
    assert (folder / "report.json").read_bytes() == before            # not even a "lighthouse" entry
    assert not [d for d in load_decisions(root / "data/decisions", slug)
                if d["action"] == "lighthouse"]


def test_the_layout_not_checked_card_does_not_open(tmp_path):
    root, pid, folder, slug = _variants_demo(tmp_path)
    assert command.layout_gate_without_audit(pid, root=root) is False
    assert not _cards(root, slug, "layout_not_checked")


def test_the_card_opens_when_switched_on(tmp_path, switch_on):
    root, pid, folder, slug = _variants_demo(tmp_path)
    assert command.layout_gate_without_audit(pid, root=root) is True
    assert len(_cards(root, slug, "layout_not_checked")) == 1


def test_recheck_audits_again_when_switched_on(tmp_path, switch_on):
    root, pid, folder, slug = _variants_demo(tmp_path)
    out = command.recheck_page(pid, root=root, audit=_fake_audit({"cost-comparing": 0.2}))
    assert out["lighthouse"] == "audited now" and "no_layout_shift" in out["failed"]
    assert _cards(root, slug, "release_blocked")                       # the old gate is back


def test_lighthouse_fix_audits_when_switched_on(tmp_path, switch_on):
    root, pid, folder, slug = _variants_demo(tmp_path)
    calls = []

    def audit(r, s, rel, cfg):
        calls.append(1)
        _fake_audit({})(r, s, rel, cfg)
    command.lighthouse_fix(pid, lambda **k: {}, root=root, audit=audit)
    assert calls


def test_mark_live_is_not_held_by_the_switched_off_gate_and_never_calls_lighthouse(tmp_path,
                                                                                   monkeypatch):
    from app.refresh_view import version_ready
    root, pid, folder, slug = _variants_demo(tmp_path)
    monkeypatch.setattr(lighthouse, "audit_built_page", _no_lighthouse)
    command.recheck_page(pid, root=root, audit=_no_lighthouse)
    version = folder / "versions" / "v1"
    version.mkdir(parents=True)
    (version / "report.json").write_text(json.dumps({"status": "auto_released"}), encoding="utf-8")
    exc = open_exceptions(load_decisions(root / "data" / "decisions", slug))
    ok, reasons = version_ready(root, slug, "v1", exc, {"id": "none"})
    assert ok, reasons


def test_the_cli_does_not_run_lighthouse(capsys, monkeypatch):
    monkeypatch.setattr(lighthouse, "audit_pages", _no_lighthouse)
    assert lighthouse.main([]) == 0
    assert "switched off" in capsys.readouterr().out


def test_a_terminal_build_skips_the_audit_and_the_card(monkeypatch):
    from pipeline import run
    import pipeline.llm as llm
    monkeypatch.setattr(command, "build", lambda slug, runner: (0, "built"))
    called = []             # the build swallows a raising stub (a score never fails a build): record
    monkeypatch.setattr(command, "lighthouse_fix", lambda *a, **k: called.append("fix"))
    monkeypatch.setattr(command, "layout_gate_without_audit", lambda *a, **k: called.append("card"))
    monkeypatch.setattr(run, "_programmes", lambda: [])
    monkeypatch.setattr(llm, "cached_runner", lambda r: r)
    args = type("A", (), {"page": None, "programme": "x", "no_lighthouse": False})()
    assert run.cmd_build(args) == 0
    assert called == []


def test_a_build_report_has_no_performance_group_and_no_not_run_for_them(tmp_path):
    from tests.fixtures import demo_root as demo
    root = demo.build_demo_root(tmp_path / "root")
    rep = json.loads((root / "data/pages" / demo.SLUG / "report.json").read_text("utf-8"))
    seen = {c["name"] for r in rep["rounds"] for g in r["groups"] for c in g["checks"]}
    assert not seen & {"lighthouse", "no_layout_shift"}
    assert "Performance" not in {g["label"] for r in rep["rounds"] for g in r["groups"]}


def test_a_build_report_keeps_the_performance_group_when_switched_on(tmp_path, switch_on):
    from tests.fixtures import demo_root as demo
    root = demo.build_demo_root(tmp_path / "root")
    rep = json.loads((root / "data/pages" / demo.SLUG / "report.json").read_text("utf-8"))
    assert "Performance" in {g["label"] for r in rep["rounds"] for g in r["groups"]}

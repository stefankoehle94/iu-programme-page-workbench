"""pipeline/run.py error paths (code audit 2026-12-05: "raise coverage with tests of error
paths"). Each command says what went wrong with a plain line and an exit code, never a
traceback. No network and no model: every collaborator that would reach out is replaced."""
from types import SimpleNamespace as A

import pytest

from pipeline import run


def _out(capsys) -> str:
    c = capsys.readouterr()
    return c.out + c.err


def test_unknown_programme_is_refused_by_every_command(capsys):
    assert run.cmd_fetch(A(programme="zz-nope", independent_only=False, reuse=False)) == 2
    assert run.cmd_facts(A(programme="zz-nope", all=False, fetch=False, dry_run=True)) == 2
    assert run.cmd_questions(A(programme="zz-nope", no_research=True)) == 2
    assert _out(capsys).count("Unknown programme: zz-nope") == 3


def test_import_source_refused(monkeypatch, capsys):
    from pipeline import fetch
    monkeypatch.setattr(fetch, "import_source", lambda *a, **k: (_ for _ in ()).throw(ValueError("not allowed")))
    assert run.cmd_import_source(A(url="https://x.test/", file="f.html", programme="p")) == 2
    assert "REFUSED: not allowed" in _out(capsys)


@pytest.mark.parametrize("exc, code, word", [
    ("ClaudeUnavailable", 3, "STOPPED"), ("ValueError", 1, "FAILED"), ("RuntimeError", 1, "FAILED")])
def test_build_failures_are_plain(monkeypatch, capsys, tmp_path, exc, code, word):
    from pipeline import create, llm
    from pipeline.build import command
    err = getattr(llm, exc) if exc == "ClaudeUnavailable" else {"ValueError": ValueError,
                                                                 "RuntimeError": RuntimeError}[exc]
    monkeypatch.setattr(create, "PAGES_DIR", tmp_path)
    monkeypatch.setattr(command, "build", lambda slug, runner: (_ for _ in ()).throw(err("boom")))
    assert run.cmd_build(A(page=None, programme="x", no_lighthouse=True)) == code
    assert f"{word}: boom" in _out(capsys)


def test_build_needs_a_target(capsys):
    assert run.cmd_build(A(page=None, programme=None)) == 2
    assert "give --programme" in _out(capsys)


def test_build_lighthouse_failure_never_fails_the_build(monkeypatch, capsys, tmp_path):
    from pipeline import create
    from pipeline.build import command
    monkeypatch.setattr(create, "PAGES_DIR", tmp_path)
    monkeypatch.setattr(command, "rebuild_page", lambda pid, runner: (0, "built"))
    monkeypatch.setattr(command, "lighthouse_fix", lambda *a: (_ for _ in ()).throw(OSError("no chrome")))
    assert run.cmd_build(A(page="x__overview", programme=None, no_lighthouse=False)) == 0
    assert "lighthouse not run: OSError: no chrome" in _out(capsys)


def test_recheck_failure_and_result(monkeypatch, capsys):
    from pipeline.build import command
    monkeypatch.setattr(command, "recheck_page", lambda *a, **k: (_ for _ in ()).throw(ValueError("no page")))
    assert run.cmd_recheck(A(page="x__overview", no_lighthouse=True)) == 1
    monkeypatch.setattr(command, "recheck_page", lambda *a, **k: {
        "checks": [1, 2], "failed": ["du"], "not_run": [], "lighthouse": "not run"})
    assert run.cmd_recheck(A(page="x__overview", no_lighthouse=True)) == 1
    out = _out(capsys)
    assert "FAILED: no page" in out and "failed ['du']" in out


@pytest.mark.parametrize("brief", ["- just a list\n", "images: {files: nope}\n", ":\n  - [bad"])
def test_add_with_a_broken_brief_adds_nothing(tmp_path, capsys, brief):
    f = tmp_path / "brief.yaml"
    f.write_text(brief)
    assert run.cmd_add(A(brief=str(f), slug="zz-new", name="Neu", degree="B.A.", hub_url="")) == 2
    assert "Not added:" in _out(capsys)


def test_research_error_is_one_line(monkeypatch, capsys):
    from pipeline import research
    monkeypatch.setattr(research, "research", lambda *a: (_ for _ in ()).throw(ValueError("unknown field 'x'")))
    assert run.cmd_research(A(programme="p", fields="x")) == 2
    assert "unknown field 'x'" in _out(capsys)


def test_create_unknown_page_is_refused(capsys):
    assert run.cmd_create(A(all=False, programme=None, page="zz-nope__overview", volume=None,
                            approve_usd=None, refresh=False)) == 2
    assert "zz-nope" in _out(capsys)


def test_source_evals_needs_a_page(capsys):
    assert run.cmd_source_evals(A(list=False, refresh=False, overrule=None, page=None, field=None,
                                  term=None)) == 2
    assert "needs --page" in _out(capsys)


def test_source_evals_list_is_json(capsys):
    assert run.cmd_source_evals(A(list=True)) == 0
    assert _out(capsys).strip().startswith("[")


def test_extractor_evals_without_the_model_stop(monkeypatch, capsys):
    from pipeline import extractor_evals as ee
    from pipeline.llm import ClaudeUnavailable
    monkeypatch.setattr(ee, "run_evals", lambda *a, **k: (_ for _ in ()).throw(ClaudeUnavailable("not logged in")))
    assert run.cmd_extractor_evals(A()) == 2
    assert "STOPPED: not logged in" in _out(capsys)

"""Phase 8 CLI guards (pipeline/experiments/__main__.py), code review 2026-12-02."""
import pytest

from pipeline.experiments import __main__ as cli


@pytest.mark.parametrize("slug", ["../x", "a/b", "", "Soziale Arbeit"])
def test_overrule_refuses_a_bad_slug(slug, capsys):
    assert cli.main(["overrule", "d_x", "--slug", slug, "--reason", "r"]) == 1
    assert "slug" in capsys.readouterr().err


def test_promote_with_missing_inputs_is_not_run_not_a_crash(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "load_plan", lambda d, i: {"spec": {"slug": "nope", "id": i}})
    monkeypatch.setattr(cli, "_cfg", lambda: {"experiments": [], "winner_rule": {}})

    def missing(slug):
        raise FileNotFoundError("data/facts/nope.json")
    monkeypatch.setattr(cli, "_page_inputs", missing)
    assert cli.promote("x", {"decision": {"action": "winner"}}) == 1
    assert "not run" in capsys.readouterr().err.lower()

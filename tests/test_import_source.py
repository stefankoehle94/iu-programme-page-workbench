"""import_source: the user saved an official page by hand (Stefan, 2026-12-02). Written BEFORE
the code. No network: the function must not make any call. Planted errors live in
tests/planted_errors/import_source_*.py."""
import json
import runpy
from pathlib import Path

import httpx
import pytest
import yaml

import pipeline.fetch as fetch
from pipeline.fetch import verify_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["akkreditierungsrat.de"]}},
           "blocked": {"domains": ["blog.example"]}}
URL = "https://akkreditierungsrat.de/register/x/"
HTML = "<html><body><p>Der Studiengang ist akkreditiert bis 2030.</p></body></html>"
WHEN = "2026-12-01T09:00:00Z"


def import_source(*a, **k):
    return fetch.import_source(*a, **k)   # looked up at call time: a missing name fails the test


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("import_source must not touch the network")
    monkeypatch.setattr(httpx.Client, "send", boom)
    monkeypatch.setattr(httpx, "get", boom)


def _file(tmp_path, html=HTML):
    f = tmp_path / "saved.html"
    f.write_text(html, encoding="utf-8")
    return f


def test_known_good_import_writes_a_verified_snapshot(tmp_path):
    out = tmp_path / "sources"
    d = import_source(URL, _file(tmp_path), SOURCES, out, programme="x", saved_at=WHEN)
    assert d.parent == out and verify_snapshot(d) == []
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    assert meta["url"] == URL and meta["fetched_at"] == WHEN
    assert meta["hash"].startswith("sha256:") and meta["tier"] == 2
    assert meta["role"] == "independent" and meta["for_programme"] == "x"
    assert meta["fetch_method"] == "hand-saved" and meta["saved_by"] == "user"
    assert "akkreditiert bis 2030" in (d / "text.txt").read_text(encoding="utf-8")


def test_saved_at_defaults_to_now_iso(tmp_path):
    d = import_source(URL, _file(tmp_path), SOURCES, tmp_path / "s")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    assert meta["fetched_at"][:4].isdigit() and verify_snapshot(d) == []
    assert meta["for_programme"] is None


def test_plant_iu_page_refused(tmp_path):
    """PLANT: tier 1 host is not independent."""
    url = planted("import_source_iu_host")["URL"]
    with pytest.raises(ValueError, match="independent"):
        import_source(url, _file(tmp_path), SOURCES, tmp_path / "s")
    assert not (tmp_path / "s").exists() or not list((tmp_path / "s").iterdir())


def test_plant_unknown_host_refused(tmp_path):
    """PLANT: host not in the config."""
    url = planted("import_source_unknown_host")["URL"]
    with pytest.raises(ValueError):
        import_source(url, _file(tmp_path), SOURCES, tmp_path / "s")
    assert not (tmp_path / "s").exists() or not list((tmp_path / "s").iterdir())


def test_plant_empty_file_refused(tmp_path):
    """PLANT: nothing in the file."""
    html = planted("import_source_empty_file")["HTML"]
    with pytest.raises(ValueError):
        import_source(URL, _file(tmp_path, html), SOURCES, tmp_path / "s")
    assert not (tmp_path / "s").exists() or not list((tmp_path / "s").iterdir())


# ---- CLI ----

@pytest.fixture
def cli(tmp_path, monkeypatch):
    import pipeline.run as run
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sources.yaml").write_text(yaml.safe_dump(
        {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["akkreditierungsrat.de"]}},
         "blocked": {"domains": []}}), encoding="utf-8")
    monkeypatch.setattr(run, "CONFIG", cfg)
    monkeypatch.setattr(run, "SOURCES_DIR", tmp_path / "sources")
    return run


def test_cli_known_good_prints_source_id(cli, tmp_path, capsys):
    rc = cli.main(["import-source", "--url", URL, "--file", str(_file(tmp_path)),
                   "--programme", "x"])
    assert rc == 0
    assert "src_akkreditierungsrat-de_register_x" in capsys.readouterr().out
    assert verify_snapshot(tmp_path / "sources" / "src_akkreditierungsrat-de_register_x") == []


def test_cli_plant_refused_host_returns_2(cli, tmp_path):
    """PLANT: iu.de page through the CLI."""
    url = planted("import_source_iu_host")["URL"]
    rc = cli.main(["import-source", "--url", url, "--file", str(_file(tmp_path)),
                   "--programme", "x"])
    assert rc == 2
    assert not (tmp_path / "sources").exists() or not list((tmp_path / "sources").iterdir())

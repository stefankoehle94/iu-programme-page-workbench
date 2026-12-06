"""`build` command (pipeline/build/command.py): files written, report traceable, no model calls."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from pipeline.build.command import INPUT_FILES, build
from pipeline.run import main
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def root(tmp_path, monkeypatch):
    for rel in INPUT_FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [fx.PROGRAMME]}), encoding="utf-8")
    # the fake writer writes the legacy sections (fixtures.legacy_cfg; basics 2026-12-04)
    (tmp_path / "config/build.yaml").write_text(
        yaml.safe_dump(fx.legacy_build_cfg(), allow_unicode=True, sort_keys=False), encoding="utf-8")
    models = read_yaml(ROOT / "config/models.yaml")
    models["agents"].update({**fx.MODELS, "fresh_check": fx.MODELS["judge"]})          # so the fake runner can tell the agents apart
    (tmp_path / "config/models.yaml").write_text(yaml.safe_dump(models), encoding="utf-8")
    fx.make_sources(tmp_path / "data" / "sources")
    (tmp_path / "data/facts").mkdir(parents=True)
    (tmp_path / "data/facts/testprogramm.json").write_text(json.dumps(fx.fact_doc()), encoding="utf-8")
    (tmp_path / "data/keywords").mkdir(parents=True)
    (tmp_path / "data/keywords/testprogramm.json").write_text(json.dumps(fx.keyword_map_primary()),
                                                              encoding="utf-8")
    return tmp_path


def test_unknown_programme_exits_2(root):
    assert build("nope", FakeRunner(), root=root)[0] == 2


def test_missing_fact_file_exits_2(root):
    (root / "data/facts/testprogramm.json").unlink()
    code, msg = build("testprogramm", FakeRunner(), root=root)
    assert code == 2 and "facts --programme" in msg


def test_good_build_writes_page_html_and_traceable_report(root):
    code, summary = build("testprogramm", FakeRunner(), root=root)
    out = root / "data/pages/testprogramm"
    assert code == 0 and "auto_released" in summary
    assert 'data-cta="primary"' in (out / "default.html").read_text(encoding="utf-8")
    page = json.loads((out / "page.json").read_text(encoding="utf-8"))
    assert page["sections"][0]["sentences"][0]["fact_ids"] == ["f_deg"]
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["status"] == "auto_released"
    assert report["models"] == {**fx.MODELS, "fresh_check": fx.MODELS["judge"]}   # fresh check on its own model (2026-12-04)
    assert report["inputs"]["facts"]["sha256"]
    assert all(report["inputs"][p] for p in INPUT_FILES)


def test_no_usable_facts_writes_report_only_and_removes_an_old_page(root):
    out = root / "data/pages/testprogramm"
    out.mkdir(parents=True)
    (out / "default.html").write_text("old page", encoding="utf-8")
    doc = fx.fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f["status"] not in fx.ALLOWED]
    (root / "data/facts/testprogramm.json").write_text(json.dumps(doc), encoding="utf-8")
    runner = FakeRunner()
    code, summary = build("testprogramm", runner, root=root)
    assert code == 1 and runner.calls == []
    assert not (out / "default.html").exists()
    assert json.loads((out / "report.json").read_text(encoding="utf-8"))["status"] == "exception"


def test_cli_build_is_registered(monkeypatch):
    calls = []
    monkeypatch.setattr("pipeline.build.command.build",
                        lambda slug, runner: calls.append(slug) or (0, "ok"))
    assert main(["build", "--programme", "x"]) == 0 and calls == ["x"]

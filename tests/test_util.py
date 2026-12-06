"""pipeline/util.py: the shared YAML reader and time stamp."""
import re

import pytest
import yaml

from pipeline import util
from pipeline.util import load_yaml, utc_now


def test_load_yaml_reads_a_mapping(tmp_path):
    (tmp_path / "a.yaml").write_text("x: 1\n", encoding="utf-8")
    assert load_yaml(tmp_path / "a.yaml") == {"x": 1}
    assert load_yaml(str(tmp_path / "a.yaml")) == {"x": 1}


def test_plant_empty_file_is_an_empty_dict(tmp_path):
    (tmp_path / "e.yaml").write_text("", encoding="utf-8")
    assert load_yaml(tmp_path / "e.yaml") == {}


def test_plant_missing_or_broken_file_raises_for_the_caller(tmp_path):
    with pytest.raises(OSError):
        load_yaml(tmp_path / "nope.yaml")
    (tmp_path / "b.yaml").write_text("x: [1,\n", encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        load_yaml(tmp_path / "b.yaml")


def test_plant_python_tags_are_refused(tmp_path):
    (tmp_path / "t.yaml").write_text("x: !!python/object/apply:os.system ['true']\n", encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        load_yaml(tmp_path / "t.yaml")


def test_utc_now_format():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", utc_now())


def test_plant_without_libyaml_the_python_safe_loader_gives_the_same(tmp_path, monkeypatch):
    (tmp_path / "a.yaml").write_text("x: [1, 2]\ny: {z: ok}\n", encoding="utf-8")
    fast = load_yaml(tmp_path / "a.yaml")
    monkeypatch.setattr(util, "_FAST", False)
    assert load_yaml(tmp_path / "a.yaml") == fast == {"x": [1, 2], "y": {"z": "ok"}}
    (tmp_path / "t.yaml").write_text("x: !!python/object/apply:os.system ['true']\n", encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        load_yaml(tmp_path / "t.yaml")

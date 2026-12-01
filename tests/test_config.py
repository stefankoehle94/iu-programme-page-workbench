"""Checks that the four config files exist and have the agreed shape."""
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parent.parent / "config"


def load(name):
    path = CONFIG / name
    assert path.exists(), f"missing config file: {path}"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{name} must be a YAML mapping"
    return data


def test_settings():
    """settings.yaml has score target, rounds, weights summing to 1, images off."""
    s = load("settings.yaml")
    assert isinstance(s["target_score"], (int, float))
    assert 0 <= s["target_score"] <= 100
    assert isinstance(s["max_rounds"], int)
    assert s["max_rounds"] >= 1
    w = s["weights"]
    assert abs(w["quality"] + w["seo"] - 1.0) < 1e-9
    assert s["images"]["generate"] is False


def test_programmes():
    """programmes.yaml lists programmes with unique slugs and no study models."""
    programmes = load("programmes.yaml")["programmes"]
    assert isinstance(programmes, list) and programmes
    for p in programmes:
        for key in ("slug", "name", "degree", "hub_url"):
            assert p.get(key), f"programme missing {key}: {p}"
        assert p["hub_url"].startswith("https://")
        assert "models" not in p and "study_models" not in p
    slugs = [p["slug"] for p in programmes]
    assert len(slugs) == len(set(slugs)), "duplicate slugs"


def test_models():
    """models.yaml maps agent names to model id strings, incl. the core four."""
    agents = load("models.yaml")["agents"]
    assert isinstance(agents, dict)
    for name in ("extractor", "writer", "reviser", "judge"):
        assert name in agents, f"missing agent: {name}"
    assert all(isinstance(v, str) and v for v in agents.values())


def test_judge_differs_from_writer():
    """The judge model must differ from the writer model (checker stronger)."""
    agents = load("models.yaml")["agents"]
    assert agents["judge"] != agents["writer"]


def test_sources():
    """sources.yaml blocks unknown domains and defines tiers."""
    s = load("sources.yaml")
    assert s["unknown_domain_policy"] == "blocked"
    assert isinstance(s["tiers"], dict)
    for tier in (1, 2, 3):
        assert tier in s["tiers"], f"missing tier {tier}"
    assert "blocked" in s

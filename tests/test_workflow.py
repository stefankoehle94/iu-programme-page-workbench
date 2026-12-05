"""app.workflow: steps, page progress, adding a programme to the YAML."""

import pytest
import yaml

from app.workflow import add_programme, load_steps  # noqa: E402

KEYS = ["define", "research", "facts", "seo", "write"]
SOURCES_CFG = {"tiers": {"1": {"domains": ["www.ok.test"]}}, "blocked": {"domains": []}}
def steps(built=()):
    return [{"id": i + 1, "key": k, "name": k, "phase": "1", "built": k in built}
            for i, k in enumerate(KEYS)]


# ---------- steps ----------

def test_load_steps_real_file():
    s = load_steps()
    assert [x["id"] for x in s] == list(range(1, 6))
    assert [x["key"] for x in s] == KEYS
    assert all(x["name"] and x["phase"] and isinstance(x["built"], bool) for x in s)


# ---------- progress ----------

# ---------- add_programme ----------

CONFIG = "# keep me\nprogrammes:\n  - slug: old\n    name: Old\n    degree: B.A.\n    hub_url: https://www.ok.test/old/\n"


@pytest.fixture
def cfg(tmp_path):
    """A tmp root with config/programmes.yaml (the tracked file that must never change)."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config/programmes.yaml").write_text(CONFIG, encoding="utf-8")
    return tmp_path


def add(root, slug="x", name="X-Kurs", url="https://www.ok.test/x/"):
    return add_programme(root, slug, name, "B.A.", url, SOURCES_CFG)


USER = "data/registry/programmes.yaml"


def test_add_goes_to_the_user_file_never_the_config(cfg):
    """Registry split 2026-12-05: a programme added here never edits config/programmes.yaml."""
    from pipeline import registry
    rec = add(cfg)
    assert rec["slug"] == "x"
    assert (cfg / "config/programmes.yaml").read_text(encoding="utf-8") == CONFIG
    assert [p["slug"] for p in yaml.safe_load((cfg / USER).read_text())["programmes"]] == ["x"]
    assert [p["slug"] for p in registry.programme_list(cfg)] == ["old", "x"]


def test_add_empty_hub_url_allowed(cfg):
    add(cfg, url="")
    assert "x" in (cfg / USER).read_text(encoding="utf-8")


@pytest.mark.parametrize("kwargs", [
    {"slug": "Bad Slug"},                       # PLANT: bad slug
    {"slug": "old"},                            # PLANT: duplicate slug (in the config)
    {"name": ""},                               # PLANT: empty name
    {"url": "https://evil.test/x/"},            # PLANT: host not allowed
    {"url": "http://www.ok.test/x/"},           # PLANT: not https
    {"slug": "x\n"},                           # PLANT: a newline must not pass the slug rule
])
def test_add_plant_rejected_nothing_written(cfg, kwargs):
    with pytest.raises(ValueError):
        add(cfg, **kwargs)
    assert (cfg / "config/programmes.yaml").read_text(encoding="utf-8") == CONFIG
    assert not (cfg / USER).exists()


def test_plant_duplicate_of_a_user_programme_refused(cfg):
    add(cfg)
    before = (cfg / USER).read_text()
    with pytest.raises(ValueError):
        add(cfg)
    assert (cfg / USER).read_text() == before


def test_plant_broken_user_file_is_refused_not_overwritten(cfg):
    (cfg / USER).parent.mkdir(parents=True)
    (cfg / USER).write_text("programmes: [broken", encoding="utf-8")
    with pytest.raises(ValueError):
        add(cfg)
    assert (cfg / USER).read_text() == "programmes: [broken"


def test_every_step_has_one_word_label_and_hover_text():
    """Overview table: one-word header per step, full explanation on hover (Stefan, 2026-12-02)."""
    from app.workflow import load_steps
    for s in load_steps():
        assert s.get("short") and " " not in s["short"].strip(), s
        assert len(s.get("hint", "")) > 20, s


# ---- progress strip (approved mockup 2026-12-02) ----

def test_reset_workflow_has_steps_1_to_5_only():
    """Reset 2026-12-02 (approved deletion list): Variants, Personalise and Track are gone."""
    assert [s["key"] for s in load_steps()] == ["define", "research", "facts", "seo", "write"]

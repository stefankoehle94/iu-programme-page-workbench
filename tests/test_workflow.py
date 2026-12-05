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
    p = tmp_path / "programmes.yaml"
    p.write_text(CONFIG, encoding="utf-8")
    return p


def add(cfg, slug="x", name="X-Kurs", url="https://www.ok.test/x/"):
    return add_programme(cfg, slug, name, "B.A.", url, SOURCES_CFG)


def test_add_ok_keeps_comment_and_lists_slug(cfg):
    rec = add(cfg)
    assert rec["slug"] == "x"
    assert "# keep me" in cfg.read_text(encoding="utf-8")
    slugs = [p["slug"] for p in yaml.safe_load(cfg.read_text(encoding="utf-8"))["programmes"]]
    assert slugs == ["old", "x"]


def test_add_empty_hub_url_allowed(cfg):
    add(cfg, url="")
    assert "x" in cfg.read_text(encoding="utf-8")


@pytest.mark.parametrize("kwargs", [
    {"slug": "Bad Slug"},                       # PLANT: bad slug
    {"slug": "old"},                            # PLANT: duplicate slug
    {"name": ""},                               # PLANT: empty name
    {"url": "https://evil.test/x/"},            # PLANT: host not allowed
    {"url": "http://www.ok.test/x/"},           # PLANT: not https
])
def test_add_plant_rejected_file_unchanged(cfg, kwargs):
    """PLANT: bad slug, duplicate slug, empty name, blocked host, http URL."""
    with pytest.raises(ValueError):
        add(cfg, **kwargs)
    assert cfg.read_text(encoding="utf-8") == CONFIG


def test_plant_slug_with_newline_rejected(cfg):
    """PLANT: 'x\\n' must not pass the slug rule."""
    with pytest.raises(ValueError):
        add(cfg, slug="x\n")
    assert cfg.read_text(encoding="utf-8") == CONFIG


def test_plant_programmes_not_last_block(tmp_path):
    """PLANT: if another block follows programmes:, refuse instead of corrupting the file."""
    p = tmp_path / "p.yaml"
    text = CONFIG + "other:\n  - a\n"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        add(p)
    assert p.read_text(encoding="utf-8") == text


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

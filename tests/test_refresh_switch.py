"""Daily source check switches (Stefan, 2026-12-02: "The page should not change every 24h by
default"). config/refresh.yaml is edited as text so comments survive; contract from IU · 7:
auto_refresh (global, default false) + programmes.<slug>.auto_refresh (wins over global)."""
import pytest
import yaml

from app.refresh_view import auto_refresh_state, set_auto_refresh

FILE = """# Refresh loop (IU · 7). Keep comments.
auto_refresh: false   # global default: off
pages_max_age_hours: 24
volumes_max_age_days: 30
volume_refresh:
  approved: false
  approve_usd: 0
programmes: {}
"""


@pytest.fixture
def cfg(tmp_path):
    p = tmp_path / "refresh.yaml"
    p.write_text(FILE, encoding="utf-8")
    return p


def test_missing_file_means_off_everywhere(tmp_path):
    st = auto_refresh_state(tmp_path / "nope.yaml", "x")
    assert st == {"global": False, "mode": "global", "effective": False}


def test_global_switch_keeps_comments_and_other_keys(cfg):
    set_auto_refresh(cfg, None, "on")
    text = cfg.read_text()
    assert "# Refresh loop (IU · 7). Keep comments." in text and "# global default: off" in text
    data = yaml.safe_load(text)
    assert data["auto_refresh"] is True and data["volumes_max_age_days"] == 30
    assert data["volume_refresh"] == {"approved": False, "approve_usd": 0}


def test_programme_override_on_off_and_back_to_global(cfg):
    set_auto_refresh(cfg, "soziale-arbeit", "on")
    set_auto_refresh(cfg, "psychologie", "off")
    data = yaml.safe_load(cfg.read_text())
    assert data["programmes"] == {"soziale-arbeit": {"auto_refresh": True},
                                  "psychologie": {"auto_refresh": False}}
    assert auto_refresh_state(cfg, "soziale-arbeit") == {"global": False, "mode": "on",
                                                         "effective": True}
    set_auto_refresh(cfg, "soziale-arbeit", "global")
    data = yaml.safe_load(cfg.read_text())
    assert data["programmes"] == {"psychologie": {"auto_refresh": False}}
    set_auto_refresh(cfg, "soziale-arbeit", "off")
    set_auto_refresh(cfg, "soziale-arbeit", "on")         # change an existing override
    assert yaml.safe_load(cfg.read_text())["programmes"]["soziale-arbeit"] == {"auto_refresh": True}
    assert "# global default: off" in cfg.read_text()


def test_per_programme_wins_over_global(cfg):
    set_auto_refresh(cfg, None, "on")
    set_auto_refresh(cfg, "x", "off")
    assert auto_refresh_state(cfg, "x")["effective"] is False
    assert auto_refresh_state(cfg, "y")["effective"] is True


def test_first_switch_creates_the_file_off_by_default(tmp_path):
    p = tmp_path / "refresh.yaml"
    set_auto_refresh(p, "x", "on")
    data = yaml.safe_load(p.read_text())
    assert data["auto_refresh"] is False and data["programmes"] == {"x": {"auto_refresh": True}}
    assert p.read_text().startswith("#")


@pytest.mark.parametrize("bad", ["x y", "", "../x"])
def test_plant_bad_slug_is_refused(cfg, bad):
    with pytest.raises(ValueError):
        set_auto_refresh(cfg, bad, "on")
    assert cfg.read_text() == FILE


def test_plant_unknown_mode_is_refused(cfg):
    with pytest.raises(ValueError):
        set_auto_refresh(cfg, "x", "sometimes")


def test_plant_unexpected_layout_is_refused_not_mangled(cfg):
    weird = FILE.replace("programmes: {}", "programmes: [a, b]")
    cfg.write_text(weird)
    with pytest.raises(ValueError, match="edit the file"):
        set_auto_refresh(cfg, "x", "on")
    assert cfg.read_text() == weird


def test_real_config_file_keeps_every_comment_and_blank_line(tmp_path):
    """The file IU · 7 ships: switching a programme on and back changes nothing else."""
    from pathlib import Path
    real = (Path(__file__).parent.parent / "config" / "refresh.yaml").read_text(encoding="utf-8")
    p = tmp_path / "refresh.yaml"
    p.write_text(real, encoding="utf-8")
    set_auto_refresh(p, "soziale-arbeit", "on")
    assert yaml.safe_load(p.read_text())["programmes"] == {"soziale-arbeit": {"auto_refresh": True}}
    set_auto_refresh(p, "soziale-arbeit", "global")
    set_auto_refresh(p, None, "on")
    set_auto_refresh(p, None, "off")
    assert p.read_text(encoding="utf-8") == real


# ---- review 2026-12-02 ----

def test_plant_broken_yaml_is_a_plain_error_not_a_crash(cfg):
    cfg.write_text("auto_refresh: [unclosed\n")
    with pytest.raises(ValueError, match="can't be read"):
        set_auto_refresh(cfg, None, "on")


def test_bare_programmes_key_counts_as_empty(cfg):
    cfg.write_text(FILE.replace("programmes: {}", "programmes:"))
    set_auto_refresh(cfg, "x", "on")
    assert yaml.safe_load(cfg.read_text())["programmes"] == {"x": {"auto_refresh": True}}


def test_crlf_file_stays_crlf(cfg):
    cfg.write_bytes(FILE.replace("\n", "\r\n").encode())
    set_auto_refresh(cfg, None, "on")
    raw = cfg.read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")


def test_entry_with_extra_keys_is_refused_with_a_clear_reason(cfg):
    cfg.write_text(FILE.replace("programmes: {}", "programmes:\n  a: {auto_refresh: true, other: 1}"))
    before = cfg.read_text()
    with pytest.raises(ValueError, match="only"):
        set_auto_refresh(cfg, "b", "on")
    assert cfg.read_text() == before

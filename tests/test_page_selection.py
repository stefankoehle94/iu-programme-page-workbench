"""Per-page build/skip switches (the user, 2026-12-02: "Yes, add switches"). User state lives in
data/page_selection/<slug>.json; pages that existed when switches came in start on; a page found
later waits for the user's switch; every toggle is logged who=user."""
import json

import pytest

from pipeline.decisions import load_decisions
from pipeline.page_selection import load, seed, set_switch, state

LAYERS = [{"layer": "programme", "scope": ""},
          {"layer": "study_model", "scope": "duales-studium"},
          {"layer": "variant", "scope": "duales-studium/dms"}]


def test_seed_turns_on_every_page_that_exists_today(tmp_path):
    seed("x", LAYERS, tmp_path)
    sel = load("x", tmp_path)
    assert state(sel, "study_model", "duales-studium") == "on"
    assert state(sel, "variant", "duales-studium/dms") == "on"
    assert sel["pages"]["variant:duales-studium/dms"]["who"] == "pipeline"


def test_seed_never_overwrites_the_users_choice(tmp_path):
    seed("x", LAYERS, tmp_path)
    set_switch("x", "variant", "duales-studium/dms", False, "", tmp_path, tmp_path / "dec")
    seed("x", LAYERS + [{"layer": "variant", "scope": "duales-studium/ds"}], tmp_path)
    sel = load("x", tmp_path)
    assert state(sel, "variant", "duales-studium/dms") == "off"


def test_plant_page_found_later_waits_for_the_switch(tmp_path):
    """PLANT: a page discovered after the seed must not be built by default."""
    seed("x", LAYERS, tmp_path)
    seed("x", LAYERS + [{"layer": "variant", "scope": "duales-studium/ds"}], tmp_path)
    assert state(load("x", tmp_path), "variant", "duales-studium/ds") == "waits"


def test_overview_is_always_on(tmp_path):
    assert state(load("x", tmp_path), "overview", "") == "on"


def test_no_file_means_nothing_known_yet(tmp_path):
    assert state(load("x", tmp_path), "study_model", "a") == "waits"


def test_switch_is_written_and_logged_as_the_users_decision(tmp_path):
    seed("x", LAYERS, tmp_path)
    set_switch("x", "study_model", "duales-studium", False, "not needed", tmp_path, tmp_path / "dec")
    assert state(load("x", tmp_path), "study_model", "duales-studium") == "off"
    log = load_decisions(tmp_path / "dec", "x")
    assert log[-1]["who"] == "user" and log[-1]["action"] == "skip"
    assert log[-1]["subject"] == "page:study_model:duales-studium"
    assert log[-1]["reason"] == "not needed"


def test_switch_without_reason_gets_a_plain_default(tmp_path):
    set_switch("x", "variant", "a/b", True, "  ", tmp_path, tmp_path / "dec")
    assert load_decisions(tmp_path / "dec", "x")[-1]["reason"].startswith("switched on by the user")


def test_overview_has_no_switch(tmp_path):
    with pytest.raises(ValueError):
        set_switch("x", "overview", "", False, "", tmp_path, tmp_path / "dec")


@pytest.mark.parametrize("bad", ["not json", "[]", '{"pages": 5}', '{"pages": {"k": "x"}}'])
def test_broken_file_never_crashes_and_builds_nothing_new(tmp_path, bad):
    p = tmp_path / "data" / "page_selection"
    p.mkdir(parents=True)
    (p / "x.json").write_text(bad)
    assert state(load("x", tmp_path), "variant", "a/b") == "waits"


@pytest.mark.parametrize("layers", [None, "junk", [5, {"scope": 3}], [],
                                    [{"layer": "programme", "scope": ""}]])
def test_plant_seed_with_no_switchable_page_writes_nothing(tmp_path, layers):
    """PLANT: an empty seed froze the file, so today's pages found later all waited forever."""
    seed("x", layers, tmp_path)
    assert not (tmp_path / "data/page_selection/x.json").exists()
    seed("x", LAYERS, tmp_path)                                  # the next view still seeds
    assert state(load("x", tmp_path), "study_model", "duales-studium") == "on"


def test_file_is_plain_readable_json(tmp_path):
    seed("x", LAYERS, tmp_path)
    data = json.loads((tmp_path / "data/page_selection/x.json").read_text())
    assert set(data["pages"]) == {"study_model:duales-studium", "variant:duales-studium/dms"}


# ---- review 2026-12-02 ----

def test_plant_seed_never_replaces_a_file_written_meanwhile(tmp_path, monkeypatch):
    """PLANT: check-then-write let seed overwrite a toggle made between the two steps."""
    import pipeline.page_selection as ps
    real_exists = ps.Path.exists
    fired = []

    def racing_exists(self):
        if self.name == "x.json" and not fired and not real_exists(self):
            fired.append(1)                    # the other writer acts once, then the check lies
            set_switch("x", "variant", "duales-studium/dms", False, "", tmp_path, tmp_path / "dec")
            return False
        return real_exists(self)
    monkeypatch.setattr(ps.Path, "exists", racing_exists)
    seed("x", LAYERS, tmp_path)
    monkeypatch.undo()
    assert state(load("x", tmp_path), "variant", "duales-studium/dms") == "off"


def test_plant_switch_refuses_to_overwrite_an_unreadable_file(tmp_path):
    """PLANT: a broken file read as empty, so the next toggle erased every earlier choice."""
    p = tmp_path / "data" / "page_selection"
    p.mkdir(parents=True)
    (p / "x.json").write_text("{broken")
    with pytest.raises(ValueError, match="unreadable"):
        set_switch("x", "variant", "a/b", True, "", tmp_path, tmp_path / "dec")
    assert (p / "x.json").read_text() == "{broken"
    assert load_decisions(tmp_path / "dec", "x") == []            # nothing logged either


def test_failed_write_logs_nothing_and_leaves_no_temp_file(tmp_path, monkeypatch):
    import pipeline.page_selection as ps
    seed("x", LAYERS, tmp_path)

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(ps.json, "dump", boom)
    with pytest.raises(OSError):
        set_switch("x", "variant", "duales-studium/dms", False, "", tmp_path, tmp_path / "dec")
    assert load_decisions(tmp_path / "dec", "x") == []
    assert not list((tmp_path / "data/page_selection").glob("*.tmp"))

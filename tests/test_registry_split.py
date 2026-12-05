"""Registry split (Control 2026-12-05, the user's live checkout broke 5 tests): programmes added
in the Workbench live in data/registry/programmes.yaml, never in the tracked
config/programmes.yaml. pipeline/registry.programme_list reads both; the data file wins on a
slug. Every reader goes through it (tests/test_hygiene.py rule 10)."""
from pathlib import Path

import pytest
import yaml

from pipeline import registry

CONFIG = "programmes:\n  - {slug: alt, name: Alt, degree: B.A., hub_url: 'https://www.iu.de/a/'}\n"


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/programmes.yaml").write_text(CONFIG)
    return tmp_path


def _user(root, rows):
    p = root / registry.USER_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump({"programmes": rows}))


def test_both_files_are_read_in_order(root):
    _user(root, [{"slug": "neu", "name": "Neu"}])
    assert [p["slug"] for p in registry.programme_list(root)] == ["alt", "neu"]
    assert registry.programme("neu", root)["name"] == "Neu"
    assert registry.programme("nope", root) is None


def test_the_data_file_wins_on_a_slug_key_by_key(root):
    """A short user entry overrides only what it names: hub_url and degree stay."""
    _user(root, [{"slug": "alt", "name": "Alt (edited here)"}])
    assert registry.programme_list(root) == [{"slug": "alt", "name": "Alt (edited here)",
                                              "degree": "B.A.", "hub_url": "https://www.iu.de/a/"}]


@pytest.mark.parametrize("broken", ["programmes: [broken", "programmes: 5", "\xff\xfe"])
def test_plant_broken_user_file_is_a_problem_never_a_crash(root, broken):
    p = root / registry.USER_FILE
    p.parent.mkdir(parents=True)
    p.write_bytes(broken.encode("latin-1"))
    assert [x["slug"] for x in registry.programme_list(root)] == ["alt"]
    assert registry.problems(root) and "programmes.yaml" in registry.problems(root)[0]


def test_plant_bad_entries_are_skipped_and_said(root):
    _user(root, [{"slug": "../etc"}, {"name": "no slug"}, "text", {"slug": "ok"}, {"slug": "ok"}])
    assert [p["slug"] for p in registry.programme_list(root)] == ["alt", "ok"]
    msg = registry.problems(root)[0]
    assert "3 entries without a valid slug left out" in msg and "slug listed twice: ok" in msg


@pytest.mark.parametrize("broken", ["programmes: [broken", "programmes: 5"])
def test_plant_broken_config_is_loud(root, broken):
    """A broken shipped config raises (as before the split): every reader stops with a reason."""
    (root / "config/programmes.yaml").write_text(broken)
    with pytest.raises(ValueError, match="programmes.yaml"):
        registry.programme_list(root)


def test_discover_checks_the_source_rules_against_the_config_only(root, monkeypatch):
    """A programme the user adds may share a word with the source rules: discovery still runs."""
    import shutil
    from pipeline import discover
    shutil.copy(Path(__file__).resolve().parents[1] / "config/fact_fields.yaml", root / "config")
    _user(root, [{"slug": "regel", "name": "Regel"}])
    rules = root / "rules.yaml"
    rules.write_text("rules: []\n# Regel: a word that names the user's programme\n")
    monkeypatch.setattr(discover, "ROOT", root)
    assert discover.load_rules(rules) == []


def test_add_user_programme_errors_write_nothing(root):
    with pytest.raises(ValueError, match="valid slug"):
        registry.add_user_programme(root, {"slug": "Bad Slug"})
    with pytest.raises(ValueError, match="already exists"):
        registry.add_user_programme(root, {"slug": "alt"})
    assert not (root / registry.USER_FILE).exists()


def test_plant_a_failed_write_leaves_no_tmp_file(root, monkeypatch):
    def boom(tmp, rows):
        tmp.write_text("half")
        raise OSError("disk full")
    monkeypatch.setattr(registry, "_write_tmp", boom)
    with pytest.raises(OSError):
        registry.add_user_programme(root, {"slug": "neu", "name": "Neu"})
    folder = (root / registry.USER_FILE).parent
    assert not (root / registry.USER_FILE).exists() and list(folder.iterdir()) == []


def test_no_files_no_programmes(tmp_path):
    assert registry.programme_list(tmp_path) == [] and registry.problems(tmp_path) == []


def test_copy_to_user_moves_a_config_entry(root):
    (root / "config/programmes.yaml").write_text(CONFIG + "  - {slug: chat, name: Chat, degree: B.Sc., hub_url: ''}\n")
    registry.copy_to_user(root, "chat")
    assert yaml.safe_load((root / registry.USER_FILE).read_text())["programmes"] == [
        {"slug": "chat", "name": "Chat", "degree": "B.Sc.", "hub_url": ""}]
    with pytest.raises(ValueError, match="already"):
        registry.copy_to_user(root, "chat")              # PLANT: twice
    with pytest.raises(ValueError, match="not in"):
        registry.copy_to_user(root, "nope")              # PLANT: unknown


def test_cli_programmes_lists_and_copies(root, monkeypatch, capsys):
    from pipeline import run
    monkeypatch.setattr(run, "ROOT", root)
    (root / "config/programmes.yaml").write_text(CONFIG + "  - {slug: chat, name: Chat}\n")
    assert run.main(["programmes", "--to-user", "chat"]) == 0
    assert run.main(["programmes", "--to-user", "chat"]) == 2
    assert run.main(["programmes"]) == 0
    out = capsys.readouterr().out
    assert "git checkout config/programmes.yaml" in out and "Not copied" in out and "chat: Chat" in out


def test_a_chat_programme_reaches_every_reader(root, monkeypatch):
    """The readers that once opened the config see a Workbench programme too."""
    from pipeline import create, run
    from pipeline.images import select
    from pipeline.serve import leads
    _user(root, [{"slug": "neu", "name": "Neu", "degree": "B.Sc."}])
    monkeypatch.setattr(create, "ROOT", root)
    monkeypatch.setattr(run, "ROOT", root)
    assert "neu" in create.programme_slugs()
    assert "neu" in [p["slug"] for p in run._programmes()]
    assert select.programme_names(root)["neu"] == "Neu"
    assert "neu" in leads._slugs(root)


def test_overview_says_when_the_user_file_is_broken(tmp_path, monkeypatch):
    from tests.test_sixth_programme import _run
    import shutil
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1]
    shutil.copytree(repo / "config", tmp_path / "config")
    shutil.copytree(repo / "docs", tmp_path / "docs", ignore=shutil.ignore_patterns("mockups", "screenshots", "*.png"))
    for d in ("sources", "facts", "keywords", "runs", "pages", "decisions"):
        (tmp_path / "data" / d).mkdir(parents=True, exist_ok=True)
    (tmp_path / registry.USER_FILE).parent.mkdir(parents=True)
    (tmp_path / registry.USER_FILE).write_text("programmes: [broken")
    monkeypatch.setenv("WORKBENCH_ROOT", str(tmp_path))
    at = _run(screen="overview")
    assert any("Programmes not shown" in w.value for w in at.warning)


# ---------- no restart needed: caches follow the programme files ----------

def test_plant_a_chat_programme_is_seen_without_a_restart(root, monkeypatch):
    """questions.py cached the programme names per process: a programme added in the chat was
    unseen until the Workbench restarted (a small stuck state, Control 2026-12-05)."""
    from pipeline import questions
    monkeypatch.setattr(questions, "ROOT", root)
    assert questions._programme_names() == ["Alt"]
    registry.add_user_programme(root, {"slug": "neu", "name": "Neu"})
    assert questions._programme_names() == ["Alt", "Neu"]           # the very next call
    (root / "config/programmes.yaml").write_text(CONFIG.replace("Alt", "Alt Neu-Name"))
    assert questions._programme_names() == ["Alt Neu-Name", "Neu"]  # a config edit too


def test_files_version_changes_with_either_file(root):
    v0 = registry.files_version(root)
    registry.add_user_programme(root, {"slug": "neu", "name": "Neu"})
    v1 = registry.files_version(root)
    assert v1 != v0 and registry.files_version(root) == v1

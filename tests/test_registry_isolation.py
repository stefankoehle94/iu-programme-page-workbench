"""The suite never reads or writes the checkout's own data/registry/programmes.yaml (the
Workbench's live list, git-ignored). With that file present, 27 tests failed in the main
checkout (2026-12-06). tests/conftest.py redirects it once for the whole run."""
from pipeline import registry

LIVE = registry.ROOT / registry.USER_FILE


def _reads(monkeypatch, root):
    seen = []
    real = registry._read
    monkeypatch.setattr(registry, "_read", lambda p: (seen.append(p), real(p))[1])
    registry.programme_list(root)
    registry.problems(root)
    return seen


def test_plant_the_repo_root_never_reaches_the_live_registry(monkeypatch):
    assert registry.user_path(registry.ROOT) != LIVE
    assert LIVE not in _reads(monkeypatch, registry.ROOT)


def test_a_tmp_root_still_reads_its_own_registry(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/programmes.yaml").write_text("programmes: []\n", encoding="utf-8")
    registry.add_user_programme(tmp_path, {"slug": "neufach", "name": "Neufach"})
    assert (tmp_path / registry.USER_FILE).is_file()
    assert [p["slug"] for p in registry.programme_list(tmp_path)] == ["neufach"]
    assert tmp_path / registry.USER_FILE in _reads(monkeypatch, tmp_path)

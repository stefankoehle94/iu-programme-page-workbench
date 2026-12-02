"""Workbench side of the 24h freshness loop (IU · 7 builds pipeline/refresh.py; contract
2026-12-02): 'last checked' per programme and publishing a refreshed version. Read only; the
loop itself is not built here."""
from app.exception_view import when
from app.refresh_view import last_checked_text, publish_version, refreshed_versions


def test_last_checked_shows_the_time():
    assert last_checked_text("x", ".", lambda slug, root: "2026-12-02T08:00:00Z") == \
        f"Last checked {when('2026-12-02T08:00:00Z')}"


def test_never_checked_is_said_not_blank():
    assert last_checked_text("x", ".", lambda slug, root: None) == "Never checked"


def test_plant_refresh_module_missing_is_said():
    """The loop isn't on main yet: say so, never show a made-up time."""
    assert last_checked_text("x", ".", None) == "Never checked (source check not available yet)"


def test_plant_broken_refresh_answer_is_never_checked():
    def boom(slug, root):
        raise ValueError("bad json")
    assert last_checked_text("x", ".", boom).startswith("Never checked")


def test_only_refresh_versions_are_listed():
    exc = [{"id": "d_1", "subject": "refresh:x", "exception_kind": "ready_to_publish",
            "evidence": {"version": "2026-12-02T08-00-00Z"}},
           {"id": "d_2", "subject": "run:write", "exception_kind": "ready_to_publish",
            "evidence": {}},
           {"id": "d_3", "subject": "refresh:x", "exception_kind": "stale_data", "evidence": {}}]
    assert [e["id"] for e in refreshed_versions(exc)] == ["d_1"]


def test_publish_calls_promote_with_the_version(tmp_path):
    (tmp_path / "data" / "pages" / "x" / "versions" / "v1").mkdir(parents=True)
    calls = []
    publish_version("x", "v1", tmp_path, lambda slug, version, root: calls.append(
        (slug, version, root)))
    assert calls == [("x", "v1", tmp_path)]


def test_plant_publish_without_the_module_refuses():
    import pytest
    with pytest.raises(RuntimeError, match="not available"):
        publish_version("x", "v1", "/root", None)


def test_plant_bad_or_missing_version_is_refused(tmp_path):
    import pytest
    calls = []
    fake = lambda slug, version, root: calls.append(version)
    for v in ("", "../x", "a/b"):
        with pytest.raises(RuntimeError):
            publish_version("x", v, tmp_path, fake)
    with pytest.raises(RuntimeError, match="no such version"):
        publish_version("x", "2026-12-02T08-00-00Z", tmp_path, fake)
    (tmp_path / "data" / "pages" / "x" / "versions" / "2026-12-02T08-00-00Z").mkdir(parents=True)
    publish_version("x", "2026-12-02T08-00-00Z", tmp_path, fake)
    assert calls == ["2026-12-02T08-00-00Z"]


def test_promote_errors_become_a_plain_message(tmp_path):
    import pytest
    (tmp_path / "data" / "pages" / "x" / "versions" / "v1").mkdir(parents=True)

    def boom(slug, version, root):
        raise OSError("disk full")
    with pytest.raises(RuntimeError, match="disk full"):
        publish_version("x", "v1", tmp_path, boom)


def test_short_form_for_the_pages_table():
    from app.refresh_view import last_checked_short
    assert last_checked_short("x", ".", lambda s, r: "2026-12-02T08:00:00Z") == when("2026-12-02T08:00:00Z")
    assert last_checked_short("x", ".", lambda s, r: None) == "never"
    assert last_checked_short("x", ".", None) == "not available yet"


def test_last_checked_dict_shape_from_the_refresh_module():
    """pipeline.refresh.last_checked returns {last_checked, last_rebuilt}."""
    from app.refresh_view import last_checked_short
    f = lambda s, r: {"last_checked": "2026-12-02T08:00:00Z", "last_rebuilt": None}
    assert last_checked_text("x", ".", f) == f"Last checked {when('2026-12-02T08:00:00Z')}"
    assert last_checked_short("x", ".", f) == when("2026-12-02T08:00:00Z")
    g = lambda s, r: {"last_checked": None, "last_rebuilt": None}
    assert last_checked_text("x", ".", g) == "Never checked"
    assert last_checked_short("x", ".", g) == "never"


def test_last_run_line_includes_cli_and_refresh_runs(tmp_path):
    import json
    from app.refresh_view import last_run_line
    (tmp_path / "create-x_latest.json").write_text(json.dumps(
        {"at": "2026-12-02T02:18:00Z", "output_tail": "Create page x: exception"}))
    (tmp_path / "refresh_20261202T121336Z.json").write_text(json.dumps(
        {"at": "2026-12-02T12:13:36Z", "mode": "manual:x", "rebuilt": ["x"],
         "new_versions": [{"slug": "x", "version": "20261202T121336Z"}]}))
    (tmp_path / "refresh_20261202T130000Z.json").write_text(json.dumps(
        {"at": "2026-12-02T13:00:00Z", "mode": "scheduled", "rebuilt": ["other"],
         "new_versions": []}))
    line = last_run_line(tmp_path, "x")
    assert line.startswith(f"Last run {when('2026-12-02T12:13:36Z')}") and "source check" in line
    assert last_run_line(tmp_path, "nobody") == ""

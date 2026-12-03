"""Tests for app/data.py (written before the code exists)."""
import json
from pathlib import Path

import pytest

from app import data
from pipeline.fetch import write_snapshot

REPO = Path(__file__).resolve().parents[1]
HTML = "<html><head><title>T</title></head><body><p>Hallo Welt</p></body></html>"


def snap(base, url, extra=None, html=HTML):
    return write_snapshot(base, url, html, "2026-12-01T10:00:00Z", 1, extra or {})


# ---- 1. list_sources ----------------------------------------------------------

def test_list_sources_row_keys_and_values(tmp_path):
    snap(tmp_path, "https://x.test/a/", {"programme": "x", "role": "model", "model": "m",
                                         "question": None})
    (tmp_path / "manifest.json").write_text("{}")
    rows = data.list_sources(tmp_path)
    assert len(rows) == 1
    r = rows[0]
    for key in ("id", "url", "programme", "role", "model", "question", "tier",
                "fetched_at", "hash_short", "status", "problems"):
        assert key in r
    assert r["status"] == "ok" and r["problems"] == []
    assert len(r["hash_short"]) == 12 and not r["hash_short"].startswith("sha256")
    meta = json.loads((tmp_path / r["id"] / "meta.json").read_text())
    assert meta["hash"] == "sha256:" + r["hash_short"] + meta["hash"][19:]


def test_list_sources_sorted_by_programme_role_id(tmp_path):
    snap(tmp_path, "https://x.test/b/", {"programme": "y", "role": "hub"})
    snap(tmp_path, "https://x.test/a/", {"programme": "x", "role": "model"})
    snap(tmp_path, "https://x.test/c/", {"role": "iu_wide"})
    snap(tmp_path, "https://x.test/d/", {"programme": "x", "role": "hub"})
    keys = [(r["programme"] or "", r["role"], r["id"]) for r in data.list_sources(tmp_path)]
    assert keys == sorted(keys)
    assert keys[0][0] == ""


def test_list_sources_edited_html_is_broken(tmp_path):
    """PLANT: snapshot.html edited after hashing."""
    d = snap(tmp_path, "https://x.test/a/", {"programme": "x", "role": "hub"})
    (d / "snapshot.html").write_text(HTML + "<!-- edit -->", encoding="utf-8")
    r = data.list_sources(tmp_path)[0]
    assert r["status"] == "broken" and r["problems"]


def test_list_sources_missing_meta_still_listed(tmp_path):
    """PLANT: meta.json deleted; must not crash."""
    d = snap(tmp_path, "https://x.test/a/", {"programme": "x", "role": "hub"})
    (d / "meta.json").unlink()
    rows = data.list_sources(tmp_path)
    assert len(rows) == 1
    assert rows[0]["status"] == "broken" and rows[0]["problems"]


def test_list_sources_empty_or_missing_dir(tmp_path):
    assert data.list_sources(tmp_path) == []
    assert data.list_sources(tmp_path / "nope") == []


# ---- 2. load_source -----------------------------------------------------------

def test_load_source_returns_meta_text_html(tmp_path):
    d = snap(tmp_path, "https://x.test/a/", {"programme": "x"})
    out = data.load_source(tmp_path, d.name)
    assert out["meta"]["url"] == "https://x.test/a/"
    assert "Hallo Welt" in out["text"]
    assert out["html"] == HTML


def test_load_source_unknown_id(tmp_path):
    with pytest.raises(KeyError):
        data.load_source(tmp_path, "src_nope")


def test_load_source_path_traversal_refused(tmp_path):
    """PLANT: '../' id pointing at a real snapshot-like dir outside sources_dir."""
    sources = tmp_path / "sources"
    sources.mkdir()
    outside = snap(tmp_path, "https://x.test/secret/")
    with pytest.raises((KeyError, ValueError)):
        data.load_source(sources, f"../{outside.name}")


# ---- 3. preview_html ----------------------------------------------------------

URL = "https://x.test/page/"


def test_preview_base_is_first_in_head():
    out = data.preview_html("<html><head><title>T</title></head><body>x</body></html>",
                            URL, [])
    head = out.split("<head>", 1)[1]
    assert head.lstrip().startswith(f'<base href="{URL}"')


def test_preview_creates_head_if_missing():
    out = data.preview_html("<html><body>x</body></html>", URL, [])
    assert f'<base href="{URL}"' in out
    assert out.index("<base") < out.index("<body")


def test_preview_removes_script_tags():
    """PLANT: script tag."""
    out = data.preview_html("<html><body><script>alert(1)</script><p>a</p></body></html>",
                            URL, [])
    assert "<script" not in out and "alert(1)" not in out


def test_preview_removes_inline_event_handlers():
    """PLANT: onclick attribute."""
    out = data.preview_html('<html><body><a href="/x" onclick="evil()">a</a></body></html>',
                            URL, [])
    assert "onclick" not in out and "evil()" not in out
    assert 'href="/x"' in out


def test_preview_marks_text_node():
    out = data.preview_html("<html><body><p>Wir beraten Sie gern</p></body></html>",
                            URL, ["Sie"])
    assert "<mark>Sie</mark>" in out


def test_preview_mark_is_case_sensitive():
    out = data.preview_html("<html><body><p>sie und Sie</p></body></html>", URL, ["Sie"])
    assert out.count("<mark>") == 1


def test_preview_no_highlights_no_mark():
    out = data.preview_html("<html><body><p>Wir beraten Sie gern</p></body></html>", URL, [])
    assert "<mark" not in out


def test_preview_never_marks_attributes():
    """PLANT: highlight word inside href and alt."""
    html = ('<html><body><a href="/Sie/page"><img alt="Sie hier" src="/a.png"></a>'
            "<p>Sie</p></body></html>")
    out = data.preview_html(html, URL, ["Sie"])
    assert 'href="/Sie/page"' in out and 'alt="Sie hier"' in out
    assert out.count("<mark>") == 1


def test_preview_never_marks_style_title_comment():
    """PLANT: highlight word in style, title and comment."""
    html = ("<html><head><title>Sie</title><style>.Sie{color:red}</style></head>"
            "<body><!-- Sie --><p>x</p></body></html>")
    out = data.preview_html(html, URL, ["Sie"])
    assert "<mark" not in out


# ---- 4. reviews ---------------------------------------------------------------

def test_review_constants():
    assert data.DECISIONS == ("approve", "reject")
    assert data.CLASSES == ("fact", "rule", "check", "page_specific")


def add(path, **kw):
    args = dict(target_type="source", target_id="src_a", decision="approve",
                classification="fact", comment="ok")
    args.update(kw)
    return data.add_decision(path, **args)


def test_add_decision_writes_line_and_returns_it(tmp_path):
    path = tmp_path / "deep" / "dir" / "reviews.jsonl"
    rec = add(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0]) == rec
    for key in ("at", "reviewer", "target_type", "target_id", "decision",
                "classification", "comment"):
        assert key in rec
    assert rec["reviewer"] == "user"
    assert rec["at"].endswith("Z") or "+00:00" in rec["at"]


def test_add_decision_appends(tmp_path):
    path = tmp_path / "r.jsonl"
    add(path)
    add(path, target_id="src_b")
    assert len(path.read_text().splitlines()) == 2


@pytest.mark.parametrize("kw", [
    {"decision": "maybe"},
    {"classification": "other"},
    {"target_id": ""},
    {"decision": "reject", "comment": ""},
    {"decision": "reject", "comment": "   "},
], ids=["bad_decision", "bad_class", "empty_target", "reject_no_comment",
        "reject_blank_comment"])
def test_add_decision_invalid_raises_and_writes_nothing(tmp_path, kw):
    """PLANT: invalid decision / class / target / reject without reason."""
    path = tmp_path / "r.jsonl"
    with pytest.raises(ValueError):
        add(path, **kw)
    assert not path.exists() or path.read_text() == ""


def test_approve_without_comment_is_ok(tmp_path):
    assert add(tmp_path / "r.jsonl", comment="")["decision"] == "approve"


def test_load_decisions_order_filter_missing(tmp_path):
    path = tmp_path / "r.jsonl"
    assert data.load_decisions(path) == []
    add(path, target_id="a")
    add(path, target_id="b")
    add(path, target_id="a", decision="reject", comment="no")
    allrows = data.load_decisions(path)
    assert [r["target_id"] for r in allrows] == ["a", "b", "a"]
    only_a = data.load_decisions(path, target_id="a")
    assert [r["decision"] for r in only_a] == ["approve", "reject"]


# ---- 5. runs ------------------------------------------------------------------

def test_save_and_last_run(tmp_path):
    out = "\n".join(f"line {i}" for i in range(100))
    rec = data.save_run(tmp_path, "pytest", 0, out)
    assert (tmp_path / "pytest_latest.json").exists()
    assert rec["kind"] == "pytest" and rec["ok"] is True and rec["exit_code"] == 0
    assert "at" in rec
    assert rec["output_tail"].splitlines() == [f"line {i}" for i in range(60, 100)]
    assert data.last_run(tmp_path, "pytest")["output_tail"] == rec["output_tail"]


def test_save_run_failure_not_ok(tmp_path):
    assert data.save_run(tmp_path, "pytest", 1, "boom")["ok"] is False


def test_last_run_missing_is_none(tmp_path):
    assert data.last_run(tmp_path, "pytest") is None


@pytest.mark.parametrize("kind", ["a/b", "../x"])
def test_save_run_bad_kind(tmp_path, kind):
    """PLANT: kind with a slash would write outside runs_dir."""
    with pytest.raises(ValueError):
        data.save_run(tmp_path / "runs", kind, 0, "x")
    assert not list(tmp_path.rglob("*.json"))


# ---- 6. phase_status ----------------------------------------------------------

TABLE = """# Sessions

| Date | Phase | File | Outcome |
|---|---|---|---|
| 2026-12-01 | 0 | [a.md](a.md) | Setup ready |
| 2026-12-02 | 1 | [b.md](b.md) | 28 snapshots |
"""


def test_phase_status_parses_fixture(tmp_path):
    p = tmp_path / "README.md"
    p.write_text(TABLE, encoding="utf-8")
    rows = data.phase_status(p)
    assert len(rows) == 2
    assert set(rows[0]) == {"date", "phase", "file", "outcome"}
    assert rows[0]["date"] == "2026-12-01" and rows[0]["phase"] == "0"
    assert rows[1]["outcome"] == "28 snapshots"


def test_phase_status_missing_file(tmp_path):
    assert data.phase_status(tmp_path / "none.md") == []


def test_phase_status_real_readme():
    rows = data.phase_status(REPO / "transcripts" / "README.md")
    assert len(rows) >= 2
    assert all(r["date"] != "Date" and not r["date"].startswith("-") for r in rows)


# ---- 7. gaps ------------------------------------------------------------------

def test_gaps_missing_or_empty_dir(tmp_path):
    assert data.gaps(tmp_path / "nope") == []
    assert data.gaps(tmp_path) == []


# ---- fixes from code review (written before the fix) -------------------------

@pytest.mark.parametrize("html,bad", [
    ('<a href="javascript:evil()">x</a>', "javascript:"),
    ('<a href=" JavaScript:evil()">x</a>', "avascript:"),
    ('<iframe src="https://e.test"></iframe>', "<iframe"),
    ('<object data="x.swf"></object>', "<object"),
    ('<embed src="x.swf">', "<embed"),
    ('<form action="https://e.test"><input></form>', "<form"),
    ('<meta http-equiv="refresh" content="0;url=https://e.test">', "refresh"),
], ids=["js_href", "js_href_spaced", "iframe", "object", "embed", "form", "meta_refresh"])
def test_preview_removes_active_content(html, bad):
    """PLANT: any way to run code or leave the page is removed from the preview."""
    out = data.preview_html(f"<html><head></head><body>{html}<p>ok</p></body></html>", URL, [])
    assert bad.lower() not in out.lower()
    assert "<p>ok</p>" in out


def test_decision_stores_source_hash(tmp_path):
    """A decision remembers which version of the snapshot it was about."""
    rec = add(tmp_path / "r.jsonl", source_hash="abc123def456")
    assert rec["source_hash"] == "abc123def456"


def test_list_sources_bad_meta_json_is_broken_not_crash(tmp_path):
    """PLANT: meta.json is not valid JSON -> row shown as broken, no crash."""
    d = snap(tmp_path, "https://x.test/a/", {"programme": "x", "role": "hub"})
    (d / "meta.json").write_text("{not json", encoding="utf-8")
    rows = data.list_sources(tmp_path)
    assert rows[0]["status"] == "broken" and rows[0]["problems"]


def test_load_decisions_skips_bad_line(tmp_path):
    """PLANT: one broken line in decisions.jsonl does not hide the others."""
    path = tmp_path / "r.jsonl"
    add(path, target_id="a")
    with path.open("a", encoding="utf-8") as f:
        f.write("{broken\n")
    add(path, target_id="b")
    assert [r["target_id"] for r in data.load_decisions(path)] == ["a", "b"]


def test_run_lock_blocks_second_run(tmp_path):
    """PLANT: a second run of the same kind is refused while the first holds the lock."""
    assert data.acquire_lock(tmp_path, "fetch") is True
    assert data.acquire_lock(tmp_path, "fetch") is False
    data.release_lock(tmp_path, "fetch")
    assert data.acquire_lock(tmp_path, "fetch") is True


def test_run_lock_stale_is_taken_over(tmp_path):
    """A lock left by a process that no longer runs does not block forever."""
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "fetch.lock").write_text("999999999", encoding="utf-8")
    assert data.acquire_lock(tmp_path, "fetch") is True


def test_lock_follows_the_child_run_not_the_app(tmp_path):
    """PLANT (review 2026-12-02): the app page reloads mid-run; the child keeps running.
    The lock holds the child's pid, so a second run of the same kind can't start."""
    import subprocess, sys
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert data.acquire_lock(tmp_path, "create-x") is True
        data.hold_lock(tmp_path, "create-x", child.pid)
        assert data.acquire_lock(tmp_path, "create-x") is False     # child alive
    finally:
        child.kill(); child.wait()
    assert data.acquire_lock(tmp_path, "create-x") is True          # child gone: lock is stale


def test_finished_unreaped_child_does_not_hold_the_lock(tmp_path):
    """PLANT (re-review): after a page reload nobody waits on the finished child; it is a
    zombie, which os.kill(pid, 0) still sees. The lock must count it as gone."""
    import subprocess, sys, time
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    data.hold_lock(tmp_path, "create-x", child.pid)
    time.sleep(0.5)                                   # exited, not reaped (no wait())
    assert data.acquire_lock(tmp_path, "create-x") is True


# ---- background runs (bug 2026-12-02: a live Create page run froze the app) ----

def _wait(tmp_path, kind, seconds=20):
    import time
    end = time.time() + seconds
    while time.time() < end:
        s = data.run_status(tmp_path, kind)
        if not s["running"]:
            return s
        time.sleep(0.1)
    raise AssertionError("run did not finish")


def test_background_run_returns_at_once_and_reports_when_done(tmp_path):
    import sys
    import time
    t0 = time.time()
    pid = data.start_run(tmp_path, "create-x",
                         [sys.executable, "-c", "import time; print('hello'); time.sleep(1)"])
    assert pid and time.time() - t0 < 1.0                     # the app does not wait
    assert data.run_status(tmp_path, "create-x")["running"] is True
    s = _wait(tmp_path, "create-x")
    assert s["exit_code"] == 0 and "hello" in s["log"]
    assert data.last_run(tmp_path, "create-x")["exit_code"] == 0
    assert data.acquire_lock(tmp_path, "create-x") is True     # lock freed after the run


def test_second_start_while_running_is_refused(tmp_path):
    import sys
    data.start_run(tmp_path, "create-x", [sys.executable, "-c", "import time; time.sleep(1)"])
    assert data.start_run(tmp_path, "create-x", [sys.executable, "-c", "pass"]) is None
    _wait(tmp_path, "create-x")


def test_failed_run_keeps_its_exit_code(tmp_path):
    """Robust under a busy full run (flaked once, Control 2026-12-03): wait for the runner's
    exit file itself, with room for a slow machine, then read the result the app reads."""
    import sys
    import time
    assert data.start_run(tmp_path, "create-x", [sys.executable, "-c", "import sys; sys.exit(3)"])
    end = time.time() + 120
    while not (tmp_path / "create-x.exit").exists() and time.time() < end:
        time.sleep(0.1)
    assert (tmp_path / "create-x.exit").exists(), "the runner never wrote its exit code"
    s = _wait(tmp_path, "create-x", seconds=60)
    assert s["exit_code"] == 3
    assert data.last_run(tmp_path, "create-x")["exit_code"] == 3


def test_plant_killed_run_is_reported_failed_not_polled_forever(tmp_path):
    """Runner killed (sleep, reboot): no exit file. Dead pid -> failed, lock freed."""
    import subprocess, sys
    child = subprocess.Popen([sys.executable, "-c", "pass"]); child.wait()
    (tmp_path / "create-x.log").write_text("half a log\n")
    data.hold_lock(tmp_path, "create-x", child.pid)
    s = data.run_status(tmp_path, "create-x")
    assert s["running"] is False and s["exit_code"] == -1
    assert data.last_run(tmp_path, "create-x")["exit_code"] == -1
    assert data.acquire_lock(tmp_path, "create-x") is True


def test_unread_result_is_saved_before_a_new_run_starts(tmp_path):
    """Nobody looked at run 1's result: starting run 2 must save it first, not lose it."""
    import sys
    data.start_run(tmp_path, "create-x", [sys.executable, "-c", "import sys; sys.exit(4)"])
    import time
    for _ in range(100):
        if (tmp_path / "create-x.exit").exists():
            break
        time.sleep(0.1)
    time.sleep(0.2)
    data.start_run(tmp_path, "create-x", [sys.executable, "-c", "pass"])
    runs = data.last_run(tmp_path, "create-x")
    assert runs["exit_code"] in (4, 0)            # run 1 saved (4) before run 2 may replace it
    assert (tmp_path / "create-x_history.jsonl").read_text().count('"exit_code": 4') == 1
    _wait(tmp_path, "create-x")


def test_plant_popen_failure_frees_the_lock(tmp_path):
    assert data.start_run(tmp_path, "create-x", ["true"], cwd=tmp_path / "missing") is None
    assert data.acquire_lock(tmp_path, "create-x") is True

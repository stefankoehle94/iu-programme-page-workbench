"""Never stuck in the Workbench and the create run (code audit, the user 2026-12-05: "fail-on-purpose tests so the user/agent never
gets permanently stuck"). Each test plants the failure: a killed build, a stale lock, a crashed
runner, a taken port, a broken data file, and every exception kind's card."""
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from app import data, leads_view, loop_view
from pipeline import create
from pipeline.decisions import EXCEPTION_KINDS, append_decision
from tests.test_sixth_programme import SLUG, _run, root  # noqa: F401

REPO = Path(__file__).resolve().parents[1]


def _dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


# ---------- a killed build ----------

def test_create_run_holds_the_page_lock_and_frees_it(tmp_path):
    seen = {}

    def fake(slug, **kw):
        lock = tmp_path / slug / create.BUILD_LOCK
        seen["pid"] = lock.read_text()
        return {"status": "exception", "stopped_at": None, "outputs": {}}
    real = create._create_page
    create._create_page = fake
    try:
        create.create_page("x", pages_dir=tmp_path)
    finally:
        create._create_page = real
    assert seen["pid"] == str(os.getpid())
    assert not (tmp_path / "x" / create.BUILD_LOCK).exists()


def test_plant_crashed_create_run_still_frees_the_lock(tmp_path):
    def boom(slug, **kw):
        raise RuntimeError("step crashed")
    real = create._create_page
    create._create_page = boom
    try:
        with pytest.raises(RuntimeError):
            create.create_page("x", pages_dir=tmp_path)
    finally:
        create._create_page = real
    assert not (tmp_path / "x" / create.BUILD_LOCK).exists()


def test_build_state():
    assert loop_view.build_state(None, False) is None
    assert loop_view.build_state({"done": True}, False) is None
    assert loop_view.build_state({"round": 2}, True) == "running"
    assert loop_view.build_state({"round": 2}, False) == "stopped"


def _progress(root, lock_pid=None):
    (root / "data/pages" / SLUG / "progress.json").write_text(
        json.dumps({"round": 2, "max_rounds": 6, "step": "revise", "at": "2026-12-05T10:00:00+00:00"}))
    if lock_pid is not None:
        (root / "data/pages" / SLUG / "build.lock").write_text(str(lock_pid))


def _text(at) -> str:
    return " ".join(str(e.value) for e in at.get("html")) + " " + " ".join(
        str(e.value) for e in at.caption) + " " + " ".join(str(e.value) for e in at.markdown)


def test_plant_killed_build_shows_stopped_with_rebuild(root):  # noqa: F811
    """PLANT: progress.json says round 2, but the build's process is gone."""
    _progress(root, lock_pid=_dead_pid())
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert loop_view.STOPPED_LINE in _text(at)
    assert "pd-rebuild" in [b.key for b in at.button]
    assert (root / "data/pages" / SLUG / "build.lock").exists()   # read only; the next run replaces it
    how = _run(screen="how")
    assert "No build is running." in _text(how)


def test_live_build_is_running_not_stopped(root):  # noqa: F811
    _progress(root, lock_pid=os.getpid())                 # this process lives
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert loop_view.STOPPED_LINE not in _text(at)
    assert "Running now:" in _text(_run(screen="how"))
    assert (root / "data/pages" / SLUG / "build.lock").exists()


def test_plant_progress_without_any_lock_is_stopped(root):  # noqa: F811
    _progress(root)
    assert loop_view.STOPPED_LINE in _text(_run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview"))


# ---------- stale lock files ----------

@pytest.mark.parametrize("content", ["dead", "garbage", "", "-5"])
def test_plant_stale_lock_is_removed(tmp_path, content):
    lock = tmp_path / "x.lock"
    lock.write_text(str(_dead_pid()) if content == "dead" else content)
    assert data.lock_alive(lock) is False and not lock.exists()


def test_live_lock_is_kept(tmp_path):
    lock = tmp_path / "x.lock"
    lock.write_text(str(os.getpid()))
    assert data.lock_alive(lock) is True and lock.exists()
    assert data.lock_alive(tmp_path / "missing.lock") is False


def test_plant_stale_run_lock_never_blocks_a_new_run(tmp_path):
    (tmp_path / "rebuild-x__overview.lock").write_text(str(_dead_pid()))
    s = data.run_status(tmp_path, "rebuild-x__overview")
    assert s["running"] is False and s["exit_code"] == -1
    assert not (tmp_path / "rebuild-x__overview.lock").exists()
    assert data.acquire_lock(tmp_path, "rebuild-x__overview") is True


# ---------- a runner crash ----------

@pytest.mark.parametrize("cmd, code", [
    ([sys.executable, "-c", "raise SystemExit(3)"], 3),
    ([sys.executable, "-c", "raise RuntimeError('boom')"], 1),
    (["/nonexistent/command-that-cannot-start"], 127),           # PLANT: can't even start
])
def test_plant_runner_crash_always_writes_an_exit_code(tmp_path, cmd, code):
    exit_file = tmp_path / "k.exit"
    subprocess.run([sys.executable, "-m", "app.runner", str(exit_file), *cmd], cwd=REPO,
                   capture_output=True, timeout=60)
    assert int(exit_file.read_text()) == code


# ---------- the local server's port is taken ----------

def _listener():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    return s


def test_plant_port_taken_by_another_program_is_never_linked():
    s = _listener()
    try:
        assert leads_view.server_state(s.getsockname()[1]) == "other"
        assert leads_view.server_up(s.getsockname()[1]) is False
    finally:
        s.close()


def test_our_server_is_ours_and_a_free_port_is_down():
    from pipeline.serve.server import make_server
    srv = make_server(port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert leads_view.server_state(srv.server_address[1]) == "ours"
    finally:
        srv.shutdown()
        srv.server_close()
    s = _listener()
    port = s.getsockname()[1]
    s.close()
    assert leads_view.server_state(port) == "down"


def test_plant_serve_on_a_taken_port_says_so_not_a_traceback(capsys):
    from pipeline import run
    s = _listener()
    try:
        code = run.cmd_serve(type("A", (), {"port": s.getsockname()[1]})())
    finally:
        s.close()
    err = capsys.readouterr().err
    assert code == 2 and "is taken" in err and "Traceback" not in err


# ---------- a broken data file never crashes a screen ----------

BROKEN = "{not json\n\x00\xff"


@pytest.mark.parametrize("rel", [
    f"data/pages/{SLUG}/report.json", f"data/pages/{SLUG}/progress.json",
    f"data/pages/{SLUG}/feedback.jsonl", f"data/pages/{SLUG}/tree.json",
    "data/sources/host_evals.json", f"data/decisions/{SLUG}.jsonl",
    f"data/pages/{SLUG}/build.lock",
])
def test_plant_broken_data_file_never_crashes_a_screen(root, rel):  # noqa: F811
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(BROKEN, encoding="utf-8", errors="surrogateescape")
    for qp in ({"screen": "overview"}, {"screen": "workspace", "page": SLUG, "pid": f"{SLUG}__overview"},
               {"screen": "rules"}, {"screen": "how"}, {"screen": "system"}):
        _run(**qp)                  # _run asserts no exception


# ---------- every exception kind's card has an action that works ----------

EVIDENCE = {"unresolved_conflict": {"fact_ids": ["f1", "f2"]},
            "top_fact_gap": {"field": "price"}, "missing_facts": {"fields": ["price"]},
            "spend_approval": {"request_id": "r1", "estimate_usd": 0.01, "keywords": ["x"]},
            "ready_to_publish": {"request_id": f"{SLUG}__overview"}}


@pytest.mark.parametrize("kind", EXCEPTION_KINDS)
def test_every_exception_kind_renders_a_working_action(root, kind, monkeypatch):  # noqa: F811
    started = []
    monkeypatch.setattr(data, "start_run", lambda runs, k, args, cwd=None: started.append(k) or 1)
    (root / "data/decisions" / f"{SLUG}.jsonl").unlink()     # only this card
    subject = "field:price" if kind in ("top_fact_gap", "missing_facts") else f"page:{SLUG}__overview"
    e = append_decision(root / "data/decisions", SLUG, step="write", subject=subject,
                        action="exception", exception_kind=kind, reason=f"planted {kind}",
                        evidence=EVIDENCE.get(kind, {}))
    for qp in ({"screen": "workspace", "page": SLUG, "pid": f"{SLUG}__overview"}, {"screen": "overview"}):
        at = _run(**qp)
        acts = [b for b in at.button if not b.disabled and e["id"] in (b.key or "")] + \
               [b for b in at.get("form_submit_button") if e["id"] in (b.proto.form_id or "")]
        if qp["screen"] == "workspace":
            assert acts, f"{kind}: no action on its card; buttons: {[b.key for b in at.button]}"
            acts[0].click().run()
            assert not at.exception, f"{kind}: clicking {acts[0].key} raised {at.exception}"


# ---------- lock rules from the audit review ----------

def test_plant_a_second_run_never_steals_a_live_lock(tmp_path):
    """The create run's build step (a child process) or a second run of the page leaves the
    live holder's lock alone, during and after its own run."""
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        lock = tmp_path / "x" / create.BUILD_LOCK
        lock.parent.mkdir(parents=True)
        lock.write_text(str(holder.pid))
        with create.page_lock(tmp_path, "x") as held:
            assert held is None and lock.read_text() == str(holder.pid)
        assert lock.read_text() == str(holder.pid)
    finally:
        holder.kill()
        holder.wait()


def test_plant_dead_holder_lock_is_taken_over(tmp_path):
    lock = tmp_path / "x" / create.BUILD_LOCK
    lock.parent.mkdir(parents=True)
    lock.write_text(str(_dead_pid()))
    with create.page_lock(tmp_path, "x") as held:
        assert held == lock and lock.read_text() == str(os.getpid())
    assert not lock.exists()


def test_plant_bad_slug_makes_no_folder(tmp_path):
    with create.page_lock(tmp_path, "../etc") as held:
        assert held is None
    assert list(tmp_path.iterdir()) == []


def test_terminal_build_holds_the_page_lock(tmp_path, monkeypatch):
    from pipeline import run
    from pipeline.build import command
    seen = {}

    def fake_build(slug, runner):
        seen["lock"] = (tmp_path / slug / create.BUILD_LOCK).read_text()
        return 1, "done"
    monkeypatch.setattr(create, "PAGES_DIR", tmp_path)
    monkeypatch.setattr(command, "build", fake_build)
    real_load = run._load
    monkeypatch.setattr(run, "_load", lambda name: {"programmes": [{"slug": "x"}]}
                        if name == "programmes.yaml" else real_load(name))
    args = type("A", (), {"page": None, "programme": "x", "no_lighthouse": True})()
    assert run.cmd_build(args) == 1
    assert seen["lock"] == str(os.getpid()) and not (tmp_path / "x" / create.BUILD_LOCK).exists()


def test_plant_unknown_slug_build_takes_no_lock(tmp_path, monkeypatch):
    """A build of a slug that isn't a programme makes no folder or lock (it fails in build)."""
    from pipeline import run
    from pipeline.build import command
    monkeypatch.setattr(create, "PAGES_DIR", tmp_path)
    monkeypatch.setattr(command, "build", lambda slug, runner: (1, "no such programme"))
    run.cmd_build(type("A", (), {"page": None, "programme": "zz-nope", "no_lighthouse": True})())
    assert list(tmp_path.iterdir()) == []


def test_plant_screens_never_consume_a_killed_runs_result(root):  # noqa: F811
    """The page's run panel saves a killed run's result itself; the live check on another
    screen (How it works) only reads the lock and leaves the result for that panel."""
    runs = root / "data/runs"
    (runs / f"rebuild-{SLUG}__overview.lock").write_text(str(_dead_pid()))
    _progress(root)
    _run(screen="how")
    assert (runs / f"rebuild-{SLUG}__overview.lock").exists()
    assert data.run_status(runs, f"rebuild-{SLUG}__overview")["exit_code"] == -1


@pytest.mark.parametrize("cmd, code", [
    ([sys.executable, "-c", "raise SystemExit(4)"], 4),
    (["/nonexistent/command-that-cannot-start"], 127),
    ([], 127),                                                   # PLANT: no command at all
])
def test_runner_in_process_writes_the_code(tmp_path, cmd, code):
    from app import runner
    assert runner.run(tmp_path / "k.exit", cmd) == code
    assert int((tmp_path / "k.exit").read_text()) == code and not (tmp_path / "k.tmp").exists()


# ---------- a build that died with an error: a card with where, why and Build again ----------

def test_error_line_names_step_round_and_reason():
    p = {"done": True, "status": "error", "step": "checks", "round": 2, "error": "RuntimeError: judge failed"}
    assert loop_view.error_line(p) == ("The last build stopped with an error at "
                                       f"{loop_view.loop_parts()[0]['checks']} in round 2: RuntimeError: judge failed")
    assert loop_view.error_line({"done": True, "status": "error"}) == (
        "The last build stopped with an error at a step that wasn't recorded: no reason recorded")
    for ok in (None, {"done": True, "status": "released"}, {"round": 1}):
        assert loop_view.error_line(ok) is None


def test_plant_a_build_that_died_shows_a_card_with_build_again(root, monkeypatch):  # noqa: F811
    started = []
    monkeypatch.setattr(data, "start_run", lambda runs, k, args, cwd=None: started.append(k) or 1)
    (root / "data/pages" / SLUG / "progress.json").write_text(json.dumps(
        {"done": True, "status": "error", "step": "revise", "round": 3, "error": "ValueError: <b>bad</b>"}))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    text = _text(at)
    assert "Build failed" in text and "round 3" in text and "&lt;b&gt;bad" in text
    assert loop_view.STOPPED_LINE not in text                      # died with an error, not killed
    at.button(key="pd-build-again").click().run()
    assert not at.exception and started == [f"rebuild-{SLUG}__overview"]


def test_build_marker_keeps_the_step_it_died_in(tmp_path):
    from pipeline.build import command
    f = tmp_path / "data/pages/x/progress.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"round": 2, "step": "checks", "agent": "writer"}))
    command._progress_failed("x", tmp_path, RuntimeError("boom"))
    p = json.loads(f.read_text())
    assert p["done"] and p["status"] == "error" and p["step"] == "checks" and p["round"] == 2
    assert "agent" not in p and p["error"] == "RuntimeError: boom"


def test_plant_two_runs_racing_for_the_lock_one_wins(tmp_path):
    """Exclusive create: a live lock is never overwritten, and no tmp file is left behind."""
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        lock = tmp_path / "x" / create.BUILD_LOCK
        lock.parent.mkdir(parents=True)
        lock.write_text(str(holder.pid))
        with create.page_lock(tmp_path, "x") as held:
            assert held is None
        assert lock.read_text() == str(holder.pid)
        assert [f.name for f in lock.parent.iterdir()] == [create.BUILD_LOCK]
    finally:
        holder.kill()
        holder.wait()


def test_plant_an_old_error_card_hides_while_a_new_build_runs(root):  # noqa: F811
    (root / "data/pages" / SLUG / "progress.json").write_text(json.dumps(
        {"done": True, "status": "error", "step": "revise", "error": "ValueError: old"}))
    (root / "data/pages" / SLUG / "build.lock").write_text(str(os.getpid()))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert "Build failed" not in _text(at)

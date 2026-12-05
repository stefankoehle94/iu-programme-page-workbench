"""Error paths of browser.py and reproduce.py (code audit 2026-12-05: coverage floors, never
stuck). No real browser and no real create run: fakes only."""
import sys
import types

import pytest

from pipeline import browser, reproduce


# ---------------- browser.py ----------------

def _fake_playwright(monkeypatch, *, exe_exists=True, goto_status=200, idle_raises=False,
                     start_raises=False):
    calls = {"aborted": [], "continued": [], "closed": 0}

    class Route:
        def __init__(self, url):
            self.request = types.SimpleNamespace(url=url)

        def continue_(self):
            calls["continued"].append(self.request.url)

        def abort(self):
            calls["aborted"].append(self.request.url)

    class Page:
        url = "https://web.arbeitsagentur.de/x"

        def route(self, pattern, handler):
            handler(Route("https://web.arbeitsagentur.de/data.json"))
            handler(Route("https://tracker.example/t.js"))

        def goto(self, url, **kw):
            return types.SimpleNamespace(status=goto_status) if goto_status else None

        def wait_for_load_state(self, *a, **k):
            if idle_raises:
                raise TimeoutError("still polling")

        def wait_for_timeout(self, ms):
            pass

        def content(self):
            return "<html><main><h1>ok</h1></main></html>"

    class Browser:
        def new_page(self, **kw):
            return Page()

        def close(self):
            calls["closed"] += 1

    class PW:
        chromium = types.SimpleNamespace(
            executable_path="/bin/sh" if exe_exists else "/no/such/browser",
            launch=lambda: Browser())

        def __enter__(self):
            if start_raises:
                raise RuntimeError("cannot start")
            return self

        def __exit__(self, *a):
            return False

    sync_api = types.ModuleType("playwright.sync_api")
    sync_api.sync_playwright = lambda: PW()
    pkg = types.ModuleType("playwright")
    monkeypatch.setitem(sys.modules, "playwright", pkg)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", sync_api)
    return calls


def test_no_playwright_means_no_renderer(monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright", None)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    assert browser.playwright_renderer() is None


def test_no_browser_binary_means_no_renderer(monkeypatch):
    _fake_playwright(monkeypatch, exe_exists=False)
    assert browser.playwright_renderer() is None


def test_browser_that_cannot_start_means_no_renderer(monkeypatch):
    _fake_playwright(monkeypatch, start_raises=True)
    assert browser.playwright_renderer() is None


def test_render_blocks_other_hosts_and_closes_the_browser(monkeypatch):
    calls = _fake_playwright(monkeypatch, idle_raises=True)
    render = browser.playwright_renderer(settle_ms=0)
    final, html, status = render("https://web.arbeitsagentur.de/x", "ua",
                                 lambda h: h == "web.arbeitsagentur.de")
    assert status == 200 and "<h1>ok</h1>" in html
    assert calls["aborted"] == ["https://tracker.example/t.js"] and calls["closed"] == 1


def test_render_without_a_response_reports_status_0(monkeypatch):
    _fake_playwright(monkeypatch, goto_status=None)
    render = browser.playwright_renderer(settle_ms=0)
    assert render("https://web.arbeitsagentur.de/x", "ua")[2] == 0


# ---------------- reproduce.py ----------------

def test_reproduce_crash_is_not_run(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(reproduce, "ROOT", tmp_path)
    monkeypatch.setattr(reproduce.subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=1))
    assert reproduce.main(["--here"]) == 2
    assert "NOT RUN" in capsys.readouterr().out


def test_reproduce_nothing_watched_is_not_a_pass(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(reproduce, "ROOT", tmp_path)
    monkeypatch.setattr(reproduce.subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=0))
    monkeypatch.setattr(reproduce, "state", lambda root, cfg: {})
    assert reproduce.main(["--here"]) == 2
    assert "not run" in capsys.readouterr().out.lower()


@pytest.mark.parametrize("second,code,word", [(("json", {"a": 1}), 0, "REPRODUCIBLE"),
                                              (("json", {"a": 2}), 1, "NOT REPRODUCIBLE")])
def test_reproduce_compares_two_runs(monkeypatch, tmp_path, capsys, second, code, word):
    monkeypatch.setattr(reproduce, "ROOT", tmp_path)
    monkeypatch.setattr(reproduce.subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=0))
    states = iter([{"f": ("json", {"a": 1})}, {"f": second}])
    monkeypatch.setattr(reproduce, "state", lambda root, cfg: next(states))
    assert reproduce.main(["--here"]) == code
    assert word in capsys.readouterr().out


def test_copy_repo_skips_the_listed_folders(monkeypatch, tmp_path):
    src = tmp_path / "src"
    (src / "keep").mkdir(parents=True)
    (src / "keep" / "a.txt").write_text("a")
    skip = next(iter(reproduce.COPY_SKIP))
    (src / skip).mkdir()
    monkeypatch.setattr(reproduce, "ROOT", src)
    out = reproduce._copy_repo(tmp_path / "dst")
    assert (out / "keep" / "a.txt").exists() and not (out / skip).exists()


def test_state_and_diff_name_each_kind_of_change(tmp_path):
    cfg = {"watch": ["d/*"], "ignore_keys": ["at"], "ignore_keys_in": {"d/b.json": ["x"]}}
    d = tmp_path / "d"
    d.mkdir()
    (d / "a.json").write_text('{"k": 1, "at": "t1", "l": [1, 2]}')
    (d / "b.json").write_text('{"x": 1, "y": 1}')
    (d / "c.jsonl").write_text('{"at": 1}\n')
    (d / "t.txt").write_text("hello world")
    (d / "bad.json").write_text("{not json")
    (d / "gone.txt").write_text("x")
    before = reproduce.state(tmp_path, cfg)
    (d / "a.json").write_text('{"k": 1, "at": "t2", "l": [1, 3], "new": 1}')
    (d / "b.json").write_text('{"x": 2, "y": 1}')                # ignored key only
    (d / "c.jsonl").write_text('{"at": 1}\n{"at": 2}\nnot json\n')
    (d / "t.txt").write_text("hello there")
    (d / "gone.txt").unlink()
    (d / "added.txt").write_text("y")
    diffs = " | ".join(reproduce.diff_states(before, reproduce.state(tmp_path, cfg)))
    assert "d/a.json: l[1]" in diffs and "d/b.json" not in diffs
    assert "1 → 3 lines" in diffs and "text differs at character 6" in diffs
    assert "removed by the second run" in diffs and "added by the second run" in diffs
    assert reproduce._first_diff({"l": [1, 2]}, {"l": [1, 3]}) == "l[1]"
    assert reproduce._first_diff([1], [1, 2]) == " (1 → 2 items)"
    assert reproduce._first_diff(1, "1") == "(whole file)"

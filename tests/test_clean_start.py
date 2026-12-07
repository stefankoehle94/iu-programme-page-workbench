"""RESET 2026-12-02 guard: with an empty data/, `Create page` for one programme runs
research -> facts -> images -> keywords -> write -> checks and ends with ONE overview page.
Offline: the network is blocked, models are faked. No fact is typed in: the brief is the only
input. And the repo itself ships no produced data (pages come only from a pipeline run)."""
import json
import socket
import subprocess

import pytest

from pipeline.create import STEP_ORDER, create_page
from pipeline.decisions import load_decisions, open_exceptions
from tests.fixtures import clean_start as cs

ALL_BUILT = {step: True for step in STEP_ORDER}
REPO = cs.REPO
# what the repo may ship under data/: paid keyword volumes + their spend ledger (never pay
# twice), the model-answer cache, the IU site's shared design assets, user-entered briefs
ALLOWED_DATA = ("data/cache/llm/", "data/keywords/volume_cache", "data/keywords/volume_spend.jsonl",
                "data/images/_site/", "data/briefs/",
                # Hand-in 2026-12-07 (the user: "Ship data, adjust rule"): the brief asks for the five
                # pages the pipeline produced, so the released pages ship with what made them.
                # Pages still come only from a pipeline run; this list only lets git carry them.
                "data/pages/", "data/facts/", "data/sources/", "data/decisions/", "data/evals/",
                "data/questions/", "data/images/", "data/keywords/", "data/requests/",
                "data/conflicts.jsonl")


@pytest.fixture
def offline(monkeypatch):
    def blocked(*a, **k):
        raise OSError("network blocked in this test")
    monkeypatch.setattr(socket.socket, "connect", blocked)


def _create(root, runner=None):
    return create_page(cs.SLUG, runner=runner or cs.in_process_runner(root), built=ALL_BUILT,
                       decisions_dir=root / "data/decisions", pages_dir=root / "data/pages")


@pytest.fixture
def run(tmp_path, offline):
    root = cs.make_root(tmp_path / "root")
    return root, _create(root)


def _tree(folder):
    return sorted((str(p.relative_to(folder)), p.stat().st_mtime_ns)
                  for p in folder.rglob("*") if p.is_file()) if folder.exists() else []


def test_the_start_root_holds_no_produced_data(tmp_path):
    root = cs.make_root(tmp_path / "root")
    for folder in ("pages", "facts", "sources", "keywords", "decisions", "registry"):
        assert not (root / "data" / folder).exists()


def test_a_run_writes_nothing_into_the_repo(tmp_path, offline):
    before = _tree(REPO / "data")
    root = cs.make_root(tmp_path / "root")
    _create(root)
    assert _tree(REPO / "data") == before


def test_create_page_runs_every_step_and_ends_with_one_overview_page(run):
    root, out = run
    assert list(out["outputs"]) == list(STEP_ORDER), out
    assert all(o["code"] == 0 for k, o in out["outputs"].items() if k != "write"), out
    assert out["outputs"]["write"]["code"] in (0, 1)     # 1 = built, not released
    assert [p.name for p in (root / "data/pages").iterdir()] == [cs.SLUG]
    folder = root / "data/pages" / cs.SLUG
    assert (folder / "default.html").is_file() and not (folder / "tree.json").exists()
    assert not [d for d in folder.iterdir() if d.is_dir()]          # no sub-pages
    rep = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    # the run's outcome is the page's own release decision, never a step failure
    assert out["status"] == {"auto_released": "ready_to_publish"}.get(rep["status"], "exception")
    assert out["stopped_at"] == (None if rep["status"] == "auto_released" else "write")
    assert rep["rounds"] and rep["rounds"][-1]["gates"]               # the checks ran


def test_the_release_decision_reaches_the_exception_inbox(run):
    root, out = run
    rep = json.loads((root / f"data/pages/{cs.SLUG}/report.json").read_text(encoding="utf-8"))
    kinds = {e.get("exception_kind") for e in
             open_exceptions(load_decisions(root / "data/decisions", cs.SLUG))}
    assert "step_failed" not in kinds and "not_built" not in kinds
    if rep["status"] == "auto_released":
        assert "ready_to_publish" in kinds
    else:                               # not released: the user sees why, as one card
        assert kinds & {"release_blocked", "hard_fail_3x"}


def test_every_fact_comes_from_the_brief(run):
    root, _ = run
    doc = json.loads((root / f"data/facts/{cs.SLUG}.json").read_text(encoding="utf-8"))
    brief = (root / f"data/sources/src_brief-{cs.SLUG}/text.txt").read_text(encoding="utf-8")
    assert doc["facts"]
    assert [f["id"] for f in doc["facts"] if f["quote"] not in brief
            or f["source_id"] != f"src_brief-{cs.SLUG}"] == []
    assert "trial_month" in {g["field"] for g in doc["gaps"]}       # not in the brief: a gap


def test_keywords_never_pay(run):
    root, _ = run
    kw = json.loads((root / f"data/keywords/{cs.SLUG}.json").read_text(encoding="utf-8"))
    assert kw["keywords"]
    assert not (root / "data/keywords/volume_spend.jsonl").exists()


def _page_files(root):
    """Page output other than progress.json (a stop writes only its "stopped at" line)."""
    return [f for f in (root / "data/pages").rglob("*") if f.is_file() and f.name != "progress.json"]


def test_plant_no_brief_goes_on_to_write_which_makes_no_page(tmp_path, offline):
    """2026-12-07 (was: stops at research): nothing stops before Write; with no facts at all
    Write itself ends with its one card and no page exists."""
    root = cs.make_root(tmp_path / "root")
    (root / f"data/briefs/{cs.SLUG}.yaml").unlink()
    out = _create(root)
    assert out["stopped_at"] == "write"
    names = {f.name for f in _page_files(root)}
    assert not names & {"default.html", "page.json"}                 # no page was made
    rep = json.loads(next(f for f in _page_files(root) if f.name == "report.json").read_text("utf-8"))
    assert rep["decision"]["status"] == "exception"                  # the report says why


def test_plant_a_crashing_step_stops_the_run_with_its_reason(tmp_path, offline):
    root = cs.make_root(tmp_path / "root")
    real = cs.in_process_runner(root)

    def broken(step, args):
        if step == "seo":
            return 9, "Traceback ...\nRuntimeError: planted keyword crash"
        return real(step, args)
    out = _create(root, broken)
    assert out["stopped_at"] == "write" and _page_files(root)   # 2026-12-07: Write still ran
    open_ = open_exceptions(load_decisions(root / "data/decisions", cs.SLUG))
    assert any(e.get("exception_kind") == "step_failed" and "planted keyword crash" in e["reason"]
               for e in open_)


# ---------- the repo ships no produced data ----------

def not_allowed(paths: list[str]) -> list[str]:
    return [p for p in paths if p.startswith("data/") and not p.startswith(ALLOWED_DATA)]


def test_the_repo_tracks_no_produced_data():
    files = subprocess.run(["git", "ls-files", "data"], cwd=REPO, capture_output=True,
                           text=True, check=True).stdout.split()
    assert not_allowed(files) == []


# Since the hand-in (2026-12-07) pages, facts and sources may ship; run logs, the registry,
# tracking and leads still may not.
@pytest.mark.parametrize("path", ["data/runs/create-all_x.json", "data/registry/pages.json",
                                  "data/tracking/events.jsonl", "data/leads/x.json",
                                  "data/refresh/state.json", "data/x.json"])
def test_plant_a_produced_file_in_the_repo_is_caught(path):
    assert not_allowed(["data/cache/llm/ab/c.json", path]) == [path]

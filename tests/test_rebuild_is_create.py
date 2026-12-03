"""Control (2026-12-03, first real Rebuild): "Rebuild this page" runs the same path as Create
page (sources reused, facts from the cache, research for top-fact gaps, keyword plan from the
volume cache: no spend), not the bare build with stale inputs. The command:
    python -m pipeline.run create --page <slug>__overview"""
import pytest

from pipeline import run as run_mod


def test_create_by_page_id_runs_the_create_path_and_logs_the_build(monkeypatch):
    seen, logged = {}, []
    import pipeline.create as create
    from pipeline.build import command

    def fake_create(slug, **kw):
        seen.update(slug=slug, **kw)
        return {"status": "exception", "stopped_at": "write", "outputs": {}}
    monkeypatch.setattr(create, "create_page", fake_create)
    monkeypatch.setattr(command, "_page_entry", lambda pid, root: ("prog-a", {"request": {"r": 1}}))
    monkeypatch.setattr(command, "_log_built",
                        lambda slug, req, pid, overview, root: logged.append((slug, pid)))
    assert run_mod.main(["create", "--page", "prog-a__overview"]) == 0
    assert seen["slug"] == "prog-a" and seen["research_fn"] is create.default_research
    assert seen.get("refresh", False) is False and seen.get("volume") in (None, "none")
    assert logged == [("prog-a", "prog-a__overview")]


def test_plant_unknown_page_id_exits_2(monkeypatch):
    from pipeline.build import command

    def boom(pid, root):
        raise ValueError("unknown page")
    monkeypatch.setattr(command, "_page_entry", boom)
    assert run_mod.main(["create", "--page", "nope__overview"]) == 2

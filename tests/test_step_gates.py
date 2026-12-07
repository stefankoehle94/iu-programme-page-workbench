"""A "good enough?" gate after every step before Write (the user 2026-12-04: "This needs to be
build in asap ... the loops need to be efficient no need to go through all when only one might
not have a satisfying result"). A failed gate re-runs only its own step, only for what is
missing; the other steps never run twice."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from pipeline import step_gates
from pipeline.decisions import append_decision, load_decisions, open_exceptions
from tests.test_create import ALL_BUILT, FakeRunner, go as _go, report
from pipeline.util import read_yaml

REPO = Path(__file__).resolve().parents[1]
ALL = {**ALL_BUILT, "images": True}


# ---------- the gates themselves ----------

@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    for f in ("settings.yaml", "fact_fields.yaml", "build.yaml"):
        shutil.copy(REPO / "config" / f, tmp_path / "config" / f)
    (tmp_path / "config/programmes.yaml").write_text(yaml.safe_dump(
        {"programmes": [{"slug": "zz", "name": "Z", "degree": "B.A.",
                         "hub_url": "https://www.iu.de/bachelor/zz/"}]}), "utf-8")
    return tmp_path


def _snapshot(root, sid, url=None, **meta):
    d = root / "data/sources" / sid
    d.mkdir(parents=True)
    (d / "snapshot.html").write_text("<html></html>", "utf-8")
    import hashlib
    (d / "text.txt").write_text("x", "utf-8")
    m = {"url": url or f"https://www.iu.de/{sid}/", "fetched_at": "2026-12-04T10:00:00Z",
         "hash": "sha256:" + hashlib.sha256(b"<html></html>").hexdigest(), "tier": 1, "fetch_method": "http", "status": 200, **meta}
    (d / "meta.json").write_text(json.dumps(m), "utf-8")
    from pipeline.fetch import verify_snapshot
    assert verify_snapshot(d) == [], verify_snapshot(d)          # the fixture itself is good
    return d


def test_research_gate_passes_with_the_programmes_own_pages(root):
    _snapshot(root, "hub", programme="zz", role="hub")
    _snapshot(root, "other", programme="else", role="hub")
    assert step_gates.research_gate("zz", root)["ok"] is True


def test_plant_research_gate_fails_on_a_broken_hub_page(root):
    (_snapshot(root, "hub", programme="zz", role="hub") / "text.txt").unlink()
    g = step_gates.research_gate("zz", root)
    assert g["ok"] is False and g["missing"] == ["hub"] and g["retry"] is False


def test_plant_research_gate_fails_without_a_hub_page(root):
    _snapshot(root, "model", programme="zz", role="model")
    g = step_gates.research_gate("zz", root)
    assert g["ok"] is False and "no iu.de page" in g["reason"]


def _facts(root, rows):
    (root / "data/facts").mkdir(parents=True, exist_ok=True)
    (root / "data/facts/zz.json").write_text(json.dumps(
        {"facts": [{"id": f"f{i}", "field": f, "status": s} for i, (f, s) in enumerate(rows)]}),
        "utf-8")


def _top(root):
    from pipeline.facts import load_fields, top_facts_for
    s = read_yaml(root / "config/settings.yaml")
    return top_facts_for(s["top_facts"], "B.A.", load_fields())


def test_facts_gate_passes_when_every_top_fact_is_usable(root):
    _facts(root, [(f, "approved") for f in _top(root)])
    assert step_gates.facts_gate("zz", root)["ok"] is True


def test_plant_facts_gate_names_the_missing_top_facts(root):
    top = _top(root)
    _facts(root, [(f, "approved") for f in top[1:]] + [(top[0], "rejected")])
    g = step_gates.facts_gate("zz", root)
    assert g["ok"] is False and g["missing"] == [top[0]] and g["retry"] is True


def test_facts_gate_counts_a_gap_the_user_accepted(root):
    top = _top(root)
    _facts(root, [(f, "approved") for f in top[1:]])
    dec = root / "data/decisions"
    e = append_decision(dec, "zz", step="facts", subject=f"field:{top[0]}", action="exception",
                        exception_kind="top_fact_gap", reason="gap", evidence={"field": top[0]})
    append_decision(dec, "zz", step="facts", subject=f"field:{top[0]}", action="resolve",
                    reason="publish without it", evidence={}, overrules=e["id"], who="user")
    assert step_gates.facts_gate("zz", root)["ok"] is True


def test_plant_facts_gate_without_a_fact_file_misses_every_top_fact(root):
    g = step_gates.facts_gate("zz", root)
    assert g["ok"] is False and g["missing"] == _top(root) and g["retry"] is True


def _keywords(root, doc):
    (root / "data/keywords").mkdir(parents=True, exist_ok=True)
    (root / "data/keywords/zz.json").write_text(json.dumps(doc), "utf-8")


def test_keywords_gate_needs_a_primary_keyword(root):
    _keywords(root, {"programme": "zz", "keywords": [{"keyword": "zz studieren", "priority": "primary"}]})
    assert step_gates.keywords_gate("zz", root)["ok"] is True


@pytest.mark.parametrize("doc", [None, [], {"keywords": []},
                                 {"keywords": [{"keyword": "a", "priority": "secondary"}]}])
def test_plant_keywords_gate_fails_without_a_usable_plan(root, doc):
    if doc is not None:
        _keywords(root, doc)
    g = step_gates.keywords_gate("zz", root)
    assert g["ok"] is False and g["retry"] is False          # the same inputs give the same plan


def test_images_gate_needs_the_manifest(root):
    assert step_gates.images_gate("zz", root)["ok"] is False
    d = root / "data/images/zz"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"images": []}), "utf-8")
    assert step_gates.images_gate("zz", root)["ok"] is True


def test_tries_come_from_settings():
    s = read_yaml(REPO / "config/settings.yaml")
    assert set(s["step_gates"]["tries"]) == {"research", "facts", "images", "seo"}
    gates = step_gates.gates_for(REPO)
    assert {k: v["tries"] for k, v in gates.items()} == s["step_gates"]["tries"]


# ---------- the create run: efficient retries ----------

def gate(results):
    """A fake gate that answers from a list, one per call; records the calls."""
    seq = list(results)
    calls = []

    def g(slug, root=None):
        calls.append(slug)
        return seq.pop(0) if len(seq) > 1 else seq[0]
    g.calls = calls
    return g


OK = {"ok": True, "missing": [], "reason": "", "retry": True}


def bad(missing=("x",), retry=True, reason="not good enough"):
    return {"ok": False, "missing": list(missing), "reason": reason, "retry": retry}


def run(tmp_path, runner, gates, research=None):
    report(tmp_path, "auto_released")

    def wrap(step, args):
        nxt = tmp_path / "next_report.json"
        if step == "write" and nxt.exists():
            d = tmp_path / "pages" / "x"
            d.mkdir(parents=True, exist_ok=True)
            (d / "report.json").write_text(nxt.read_text("utf-8"), "utf-8")
        return runner(step, args)
    from pipeline.create import create_page
    return create_page("x", runner=wrap, built=ALL, decisions_dir=tmp_path / "dec",
                       pages_dir=tmp_path / "pages", research_fn=research, gates=gates)


def all_ok(**over):
    g = {s: {"check": gate([OK]), "tries": 1} for s in ("research", "facts", "images", "seo")}
    g.update(over)
    return g


def test_plant_a_failed_gate_reruns_only_its_own_step(tmp_path):
    r = FakeRunner()
    out = run(tmp_path, r, all_ok(research={"check": gate([bad(["model"]), OK]), "tries": 2}))
    assert r.calls == ["research", "research", "facts", "images", "seo", "write"]
    assert out["status"] == "ready_to_publish"


def test_plant_facts_gate_researches_only_the_missing_fields_before_write(tmp_path):
    asked, order = [], []
    r = FakeRunner()

    def research(slug, fields):
        asked.append(fields)
        order.append(len(r.calls))
        return {f: {"status": "found"} for f in fields}
    run(tmp_path, r, all_ok(facts={"check": gate([bad(["price"]), OK]), "tries": 1}), research)
    assert asked == [["price"]]
    assert r.calls == ["research", "facts", "images", "seo", "write"]     # facts never re-run
    assert order == [2]                                                    # before images/write


def test_plant_gate_still_failing_is_an_issue_and_write_runs(tmp_path):
    """Was: stop before Write (2026-12-07: no gate stops the run). The gate is not re-run (the
    same input, the same result); its problem is an open issue next to the released page."""
    r = FakeRunner()
    out = run(tmp_path, r, all_ok(seo={"check": gate([bad(retry=False, reason="no primary keyword")]),
                                       "tries": 2}))
    assert r.calls == ["research", "facts", "images", "seo", "write"]      # no retry, Write runs
    assert out["stopped_at"] is None and out["held"]    # released by the checks, held by the issue
    ex = next(e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
              if e["exception_kind"] == "step_failed")
    assert "no primary keyword" in ex["reason"] and ex["evidence"]["gate"]["ok"] is False


def test_retries_stop_at_the_configured_tries(tmp_path):
    r = FakeRunner()
    out = run(tmp_path, r, all_ok(images={"check": gate([bad()]), "tries": 2}))
    assert r.calls == ["research", "facts", "images", "images", "images", "seo", "write"]
    assert out["stopped_at"] is None and out["held"]    # no stop before Write; the issue is listed


def test_gate_results_are_saved_for_the_workbench(tmp_path):
    run(tmp_path, FakeRunner(), all_ok(research={"check": gate([bad(["model"]), OK]), "tries": 2}))
    doc = json.loads((tmp_path / "pages/x/step_gates.json").read_text("utf-8"))
    assert [g["step"] for g in doc["gates"]] == ["research", "facts", "images", "seo"]
    assert doc["gates"][0]["tries_used"] == 1 and doc["gates"][0]["ok"] is True
    assert doc["gates"][0]["history"][0]["missing"] == ["model"]


def test_no_gates_keeps_the_old_flow(tmp_path):
    report(tmp_path, "auto_released")
    r = FakeRunner()
    _go(tmp_path, r, built=ALL)
    assert r.calls == ["research", "facts", "images", "seo", "write"]


def test_real_runs_use_the_gates(monkeypatch):
    """Create page, Rebuild (create --page) and create --all all pass the configured gates."""
    from pipeline import create, run as cli
    seen = []
    monkeypatch.setattr(create, "create_page",
                        lambda slug, **kw: seen.append(kw.get("gates")) or
                        {"status": "ready_to_publish", "stopped_at": None})
    monkeypatch.setattr(create, "create_all",
                        lambda slugs, **kw: seen.append(kw.get("gates")) or {"programmes": []})
    slug = read_yaml(REPO / "config/programmes.yaml")["programmes"][0]["slug"]
    cli.main(["create", "--programme", slug])
    create.main(slug)
    create.main_all()
    assert len(seen) == 3 and all(g and set(g) == {"research", "facts", "images", "seo"} for g in seen)


def _if_present(root, fields):
    f = root / "config/settings.yaml"
    s = read_yaml(f)
    s["top_facts_if_present"] = fields
    f.write_text(yaml.safe_dump(s), "utf-8")


def test_top_fact_if_present_is_not_needed_when_the_programme_has_no_such_fact(root):
    _if_present(root, ["professional_recognition"])
    _facts(root, [(f, "approved") for f in _top(root)])
    assert step_gates.facts_gate("zz", root)["ok"] is True


def test_plant_top_fact_if_present_is_needed_once_the_programme_has_it(root):
    _if_present(root, ["professional_recognition"])
    _facts(root, [(f, "approved") for f in _top(root)] + [("professional_recognition", "rejected")])
    g = step_gates.facts_gate("zz", root)
    assert g["ok"] is False and g["missing"] == ["professional_recognition"]


# ---------- review fixes ----------

def test_research_exit_failure_is_not_rerun_and_keeps_the_gate(tmp_path):
    r = FakeRunner({"research": 1})
    out = run(tmp_path, r, all_ok(research={"check": gate([OK]), "tries": 2}))
    assert r.calls.count("research") == 1 and "write" in r.calls          # no re-run, no stop
    ex = next(e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
              if e["exception_kind"] == "step_failed")
    assert ex["evidence"]["gate"]["step"] == "research"


def test_research_gate_finds_a_hub_by_its_url(root):
    _snapshot(root, "saved", url="https://www.iu.de/bachelor/zz/", fetch_method="hand-saved")
    assert step_gates.research_gate("zz", root)["ok"] is True


def test_broken_model_page_is_a_warning_not_a_stop(root):
    _snapshot(root, "hub", programme="zz", role="hub")
    (_snapshot(root, "model", programme="zz", role="model") / "text.txt").unlink()
    g = step_gates.research_gate("zz", root)
    assert g["ok"] is True and g["warnings"] == ["model"]


def test_stale_gate_file_is_removed_at_the_start(tmp_path):
    d = tmp_path / "pages/x"
    d.mkdir(parents=True)
    (d / "step_gates.json").write_text('{"gates": [{"step": "old"}]}', "utf-8")
    from pipeline.create import create_page
    create_page("x", runner=FakeRunner(), built={**ALL, "research": False},
                decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages", gates=all_ok())
    doc = json.loads((d / "step_gates.json").read_text("utf-8"))
    assert "old" not in [g["step"] for g in doc["gates"]]       # this run's results only



# ---------- 2026-12-04 (the user): no page needed; re-run only after a change; one card ----------

def _brief(root, fields=None):
    d = root / "data/briefs"
    d.mkdir(parents=True, exist_ok=True)
    (d / "zz.yaml").write_text(yaml.safe_dump({
        "programme": "zz", "name": "Z", "degree": "B.A.", "provided_by": "IU Produktmanagement",
        "provided_at": "2026-12-04", "fields": fields if fields is not None else
        {"price": [{"model": None, "text": "299 € im Monat"}]}, "images": {"mode": "none"}}), "utf-8")


def test_research_gate_passes_with_a_brief_and_no_page(root):
    _brief(root)
    g = step_gates.research_gate("zz", root)
    assert g["ok"] is True


def test_plant_research_gate_without_page_and_brief_never_stops_the_run(tmp_path):
    r = FakeRunner()
    out = run(tmp_path, r, all_ok(research={"check": gate([bad(retry=False, reason="no page")]),
                                           "tries": 0, "issue": False}))
    assert r.calls == ["research", "facts", "images", "seo", "write"]
    assert out["status"] == "ready_to_publish"


def test_plant_a_gate_without_a_change_is_not_re_run(tmp_path):
    """The same input gives the same result: no re-run, whatever tries says."""
    r = FakeRunner()
    run(tmp_path, r, all_ok(images={"check": gate([bad(retry=False)]), "tries": 3}))
    assert r.calls.count("images") == 1


def test_real_gates_re_run_only_facts():
    gates = step_gates.gates_for(REPO)
    assert gates["facts"]["tries"] >= 1
    assert all(gates[s]["tries"] == 0 for s in ("research", "images", "seo"))
    assert gates["research"]["issue"] is False and gates["facts"]["issue"] is True
    assert not any("blocking" in g for g in gates.values())      # no gate stops the run


def test_images_exit_1_is_not_re_run(tmp_path):
    r = FakeRunner({"images": 1})
    out = run(tmp_path, r, all_ok(images={"check": gate([OK]), "tries": 1}))
    assert r.calls.count("images") == 1 and "write" in r.calls and out["stopped_at"] is None and out["held"]


def test_plant_missing_top_facts_are_one_open_card_and_write_still_runs(tmp_path):
    """Was: stop before Write (2026-12-07): Write runs, the facts are gaps on the page and ONE
    missing-facts card stays open as an issue (next to the release verdict)."""
    asked = []
    r = FakeRunner()
    run(tmp_path, r, all_ok(facts={"check": gate([bad(["price", "duration"])]), "tries": 1}),
        research=lambda s, f: asked.append(f) or {k: {"status": "not_found"} for k in f})
    assert "write" in r.calls
    (ex,) = [e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
             if e["exception_kind"] == "missing_facts"]
    assert [f["key"] for f in ex["evidence"]["fields"]] == ["price", "duration"]
    assert asked == [["price", "duration"]]          # researched once, before the card



# ---------- end to end with the real gates (Control 2026-12-04) ----------

def _prog_root(tmp_path, brief):
    root = tmp_path / "root"
    (root / "config").mkdir(parents=True)
    for f in ("settings.yaml", "fact_fields.yaml", "build.yaml", "briefs.yaml"):
        shutil.copy(REPO / "config" / f, root / "config" / f)
    (root / "config/programmes.yaml").write_text(yaml.safe_dump(
        {"programmes": [{"slug": "x", "name": "X", "degree": "B.Sc.", "hub_url": ""}]}), "utf-8")
    if brief:
        (root / "data/briefs").mkdir(parents=True)
        (root / "data/briefs/x.yaml").write_text(yaml.safe_dump(
            {"programme": "x", "name": "X", "degree": "B.Sc.", "provided_by": "IU Produktmanagement",
             "provided_at": "2026-12-04", "fields": {"price": [{"model": None, "text": "299/m"}]},
             "images": {"mode": "none"}}), "utf-8")
    return root


def test_no_hub_with_a_brief_gets_past_research(tmp_path):
    root = _prog_root(tmp_path, brief=True)
    gates = step_gates.gates_for(root)
    gates.update({s: {"check": gate([OK]), "tries": 0} for s in ("facts", "images", "seo")})
    r = FakeRunner()
    run(tmp_path, r, gates)
    assert r.calls == ["research", "facts", "images", "seo", "write"]
    doc = json.loads((tmp_path / "pages/x/step_gates.json").read_text("utf-8"))
    assert doc["gates"][0]["step"] == "research" and doc["gates"][0]["ok"] is True


def test_plant_made_up_programme_gets_the_missing_facts_card_never_invented(tmp_path):
    root = _prog_root(tmp_path, brief=False)
    r = FakeRunner()
    run(tmp_path, r, step_gates.gates_for(root),
        research=lambda s, f: {k: {"status": "not_found"} for k in f})
    assert "write" in r.calls                                   # the run goes on (2026-12-07)
    (ex,) = [e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
             if e["exception_kind"] == "missing_facts"]
    keys = [f["key"] for f in ex["evidence"]["fields"]]
    from pipeline.facts import load_fields, top_facts_for
    s = read_yaml(root / "config/settings.yaml")
    assert keys == top_facts_for(s["top_facts"], "B.Sc.", load_fields())
    assert all(f["question"].endswith("?") for f in ex["evidence"]["fields"])
    assert not (root / "data/facts").exists() and not (root / "data/briefs").exists()



def test_only_outside_facts_missing_goes_on_to_write(tmp_path):
    """An outside-world fact can't be typed in: no card for it alone; Write runs, it stays a
    gap the agents keep researching."""
    r = FakeRunner()
    run(tmp_path, r, all_ok(facts={"check": gate([bad(["state_recognition"])]), "tries": 1}),
        research=lambda s, f: {k: {"status": "not_found"} for k in f})
    assert "write" in r.calls
    assert not [e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
                if e["exception_kind"] == "missing_facts"]

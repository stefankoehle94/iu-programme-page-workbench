"""Task F: gaps in the Workbench flows for pages with personalisation variants.
Fixtures and fakes only: no live data, no model calls."""
import json

import pytest

from pipeline.build import command
from tests.fixtures.demo_root import SLUG, build_demo_root
from tests.taskf_support import FakeChrome, HookRunner

PID = f"{SLUG}__overview"


@pytest.fixture
def env(tmp_path):
    runner = HookRunner()
    root = build_demo_root(tmp_path / "root", runner=runner)
    return root, runner, FakeChrome(), root / "data/pages" / SLUG


def _alts(d):
    page = json.loads((d / "page.json").read_text(encoding="utf-8"))
    return sorted(page["variants"]["slots"]["hero_hook"]["alternatives"])


# ---------- item 1: a Lighthouse fix never drops an interest's hook ----------

def test_lighthouse_fix_reviser_returning_only_default_keeps_alternatives(env):
    root, runner, chrome, d = env
    before = _alts(d)
    assert len(before) > 1                       # the fixture really has alternatives
    chrome.fixable, runner.reviser_mode = True, "default_only"
    out = command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
    assert "reviser" in runner.calls and out["revised"].startswith("kept")
    assert _alts(d) == before


def test_lighthouse_fix_that_loses_an_alternative_is_thrown_away(tmp_path):
    from tests.taskf_support import JudgeFailsHookAfterRevise
    runner = JudgeFailsHookAfterRevise()
    root = build_demo_root(tmp_path / "root", runner=runner)
    d, chrome = root / "data/pages" / SLUG, FakeChrome()
    before = _alts(d)
    page_before = (d / "page.json").read_bytes()
    chrome.fixable = True
    out = command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
    assert "reviser" in runner.calls
    assert out["revised"].startswith("thrown away") and "alternative" in out["revised"]
    assert _alts(d) == before and (d / "page.json").read_bytes() == page_before


# ---------- item 2: the create card for a layout-shift block is resolved by a passing recheck ----------

def _open_cards(root):
    from pipeline.decisions import load_decisions, open_exceptions
    return open_exceptions(load_decisions(root / "data/decisions", SLUG))


def test_create_card_for_layout_shift_is_resolved_by_a_passing_recheck(tmp_path):
    from pipeline import create
    runner, chrome = HookRunner(), FakeChrome()
    root = build_demo_root(tmp_path / "root", runner=runner, build=False)
    dd = root / "data/decisions"
    chrome.cls = {"cost-": 0.3}

    def step_runner(step, args):
        if step != "write":
            return 0, "ok"
        code, summary = command.build(SLUG, runner, root=root)
        if code == 0:
            lh = command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
            summary += f" · lighthouse {lh['status']}"
        return code, summary

    out = create._create_page(SLUG, runner=step_runner, built={s: True for s in create.STEP_ORDER},
                              decisions_dir=dd, pages_dir=root / "data/pages")
    assert out["status"] == "exception"
    cards = [e for e in _open_cards(root) if e["exception_kind"] == "release_blocked"]
    assert cards                                          # the shift blocks the release
    chrome.cls = {}
    command.recheck_page(PID, root=root, audit=chrome.audit)
    left = [e for e in _open_cards(root) if e["exception_kind"] == "release_blocked"]
    assert left == []                                     # RED before: an orphan card stayed
    rep = json.loads((root / "data/pages" / SLUG / "report.json").read_text(encoding="utf-8"))
    assert rep["status"] == "auto_released"


# ---------- item 4: refresh parks, restores and promotes the page's whole file set ----------

def _sha(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_refresh_keeps_live_lighthouse_and_views_matching_the_live_page(env):
    from pipeline import refresh
    from tests import taskf_support
    root, runner, chrome, d = env
    command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)
    live_lh = (d / "lighthouse.json").read_bytes()
    live_views = {p.name: p.read_bytes() for p in (d / ".views").glob("*.html")}
    assert live_views and live_lh
    live_rationale = (d / "rationale.json").read_bytes()
    taskf_support.HOOKS["default"] = "Finde in Ruhe heraus, ob das Studium zu Dir passt."
    try:
        def run():
            code, summary = command.build(SLUG, runner, root=root)
            command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)   # a rebuild audits too
            return code, summary
        code, guard = refresh._rebuild_keeping_release(root, SLUG, "20261207T000000Z", run)
    finally:
        taskf_support.HOOKS["default"] = "Finde heraus, ob Klangökologie zu Dir passt."
    assert guard["page"] == "new version waits"
    # the live folder is exactly what it was: page, audit, views, rationale all from one build
    assert json.loads((d / "lighthouse.json").read_text())["page_sha256"] == _sha(d / "default.html")
    assert (d / "lighthouse.json").read_bytes() == live_lh
    assert {p.name: p.read_bytes() for p in (d / ".views").glob("*.html")} == live_views
    assert (d / "rationale.json").read_bytes() == live_rationale
    # the waiting version carries its own
    v = d / "versions" / "20261207T000000Z"
    assert json.loads((v / "lighthouse.json").read_text())["page_sha256"] == _sha(v / "default.html")
    assert (v / "rationale.json").is_file() and list((v / ".views").glob("*.html"))
    # publishing it brings the version's files, and removes none of them from the live page
    refresh.promote_version(SLUG, "20261207T000000Z", root)
    assert json.loads((d / "lighthouse.json").read_text())["page_sha256"] == _sha(d / "default.html")
    assert (d / "default.html").read_bytes() == (v / "default.html").read_bytes()
    assert (d / "rationale.json").read_bytes() == (v / "rationale.json").read_bytes()
    assert {p.name for p in (d / ".views").glob("*.html")} == {p.name for p in (v / ".views").glob("*.html")}


def test_refresh_restore_removes_files_the_live_page_did_not_have(env):
    from pipeline import refresh
    root, runner, chrome, d = env
    assert not (d / "lighthouse.json").exists()          # never audited
    def run():
        command.lighthouse_fix(PID, runner, root=root, audit=chrome.audit)   # the rebuild left an audit
        return 0, ""
    refresh._rebuild_keeping_release(root, SLUG, "20261207T000001Z", run)
    assert not (d / "lighthouse.json").exists() and not (d / ".views").exists()


# ---------- item A: Mark live ----------

def _edit_page(d, fn):
    p = d / "page.json"
    page = json.loads(p.read_text(encoding="utf-8"))
    fn(page)
    p.write_text(json.dumps(page, ensure_ascii=False, indent=1), encoding="utf-8")


def _shift(root, d):
    from pipeline import lighthouse as L
    from pipeline.checks.lighthouse import check_no_layout_shift, load_result
    return check_no_layout_shift(load_result(d), L.load_lighthouse_config())


def test_lighthouse_stores_the_live_set_and_another_set_makes_it_stale(env):
    from pipeline import lighthouse as L
    from pipeline.personalise.live import set_live
    from pipeline.build.gates import status
    root, runner, chrome, d = env
    set_live(root, SLUG, "cost", True)
    chrome.audit(root, SLUG, "", L.load_lighthouse_config())
    assert json.loads((d / "lighthouse.json").read_text())["live"] == ["cost"]
    assert status(_shift(root, d)) == "pass"
    set_live(root, SLUG, "working_professional", True)          # a different live set now
    res = _shift(root, d)
    assert "live interests" in " ".join(res.issues)
    assert status(res) == "not_run"                             # RED before: it stayed a pass
    set_live(root, SLUG, "working_professional", False)         # back to the audited set
    assert status(_shift(root, d)) == "pass"


def test_an_older_audit_without_a_live_set_is_stale_only_when_something_is_live_now(env):
    from pipeline.personalise.live import set_live
    from pipeline.build.gates import status
    root, runner, chrome, d = env
    from pipeline import lighthouse as L
    chrome.audit(root, SLUG, "", L.load_lighthouse_config())
    doc = json.loads((d / "lighthouse.json").read_text())
    doc.pop("live")
    (d / "lighthouse.json").write_text(json.dumps(doc), encoding="utf-8")
    assert status(_shift(root, d)) == "pass"                    # no live file, no live key: same
    set_live(root, SLUG, "cost", True)
    assert status(_shift(root, d)) == "not_run"


def test_mark_live_and_unmark_start_the_recheck_and_log_it(env):
    from app import variants_view
    from pipeline.decisions import load_decisions
    root, runner, chrome, d = env
    started = []
    note = variants_view.apply_live(root, SLUG, "cost", True, recheck=lambda: started.append(1) or True)
    assert started == [1] and "background" in note
    note = variants_view.apply_live(root, SLUG, "cost", False, recheck=lambda: started.append(2) or True)
    assert started == [1, 2]
    # a refusal starts nothing
    note = variants_view.apply_live(root, SLUG, "default", True, recheck=lambda: started.append(3) or True)
    assert started == [1, 2] and note.startswith("not run")
    logged = [e for e in load_decisions(root / "data/decisions", SLUG)
              if e.get("action") in ("mark_live", "unmark_live")]
    assert [e["action"] for e in logged] == ["mark_live", "unmark_live"]
    assert all(e["evidence"]["recheck_requested"] for e in logged)
    assert logged[0]["evidence"]["approved_hash"]


def test_a_recheck_that_cannot_start_is_said_with_a_working_way_out(env):
    from app import variants_view
    root, runner, chrome, d = env
    note = variants_view.apply_live(root, SLUG, "cost", True, recheck=lambda: False)
    assert "could not be started" in note and "Re-run checks" in note
    def boom():
        raise OSError("no process")
    note = variants_view.apply_live(root, SLUG, "cost", False, recheck=boom)
    assert "could not be started" in note and "no process" in note


def test_mark_live_recheck_audits_the_views_of_the_new_live_set(env):
    """The recheck that Mark live starts (the same code as Re-run checks) audits the new set."""
    from pipeline.personalise.live import set_live
    root, runner, chrome, d = env
    set_live(root, SLUG, "cost", True)
    command.recheck_page(PID, root=root, audit=chrome.audit)
    assert json.loads((d / "lighthouse.json").read_text())["live"] == ["cost"]
    set_live(root, SLUG, "working_professional", True)
    command.recheck_page(PID, root=root, audit=chrome.audit)
    assert json.loads((d / "lighthouse.json").read_text())["live"] == ["cost", "working_professional"]


def test_approval_is_per_hook_text_a_changed_hook_is_not_live_any_more(env):
    from pipeline.personalise import live
    from pipeline.serve.server import effective_view
    root, runner, chrome, d = env
    live.set_live(root, SLUG, "cost", True)
    live.set_live(root, SLUG, "working_professional", True)
    assert live.live_segments(root, SLUG) == {"cost", "working_professional"}
    _edit_page(d, lambda p: p["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]
               .update(text="Ein neuer Satz für die Kosten."))
    assert live.live_segments(root, SLUG) == {"working_professional"}       # RED before: both
    assert live.changed_live(d) == {"cost"}
    page = json.loads((d / "page.json").read_text())
    placed = {"interest": "cost", "stage": "deciding"}
    assert effective_view(page, placed, live.live_segments(root, SLUG))[0] == "default"
    live.set_live(root, SLUG, "cost", True)                                 # marked again
    assert live.live_segments(root, SLUG) == {"cost", "working_professional"} and not live.changed_live(d)


def test_a_changed_move_rule_also_needs_a_new_approval(env):
    from pipeline.personalise import live
    root, runner, chrome, d = env
    live.set_live(root, SLUG, "cost", True)
    _edit_page(d, lambda p: p["variants"]["rules"]["cost"].update(move_up="admission"))
    assert live.live_segments(root, SLUG) == set() and live.changed_live(d) == {"cost"}


def test_old_live_files_without_hashes_stay_live(env):
    from pipeline.personalise import live
    root, runner, chrome, d = env
    (d / "live_variants.json").write_text(json.dumps({"interests": ["cost"]}), encoding="utf-8")
    assert live.live_segments(root, SLUG) == {"cost"} and not live.changed_live(d)
    live.set_live(root, SLUG, "working_professional", True)       # the old entry keeps its state
    assert live.live_segments(root, SLUG) == {"cost", "working_professional"}


def test_a_promoted_version_with_another_hook_unlives_that_interest(env):
    from pipeline import refresh
    from pipeline.personalise import live
    root, runner, chrome, d = env
    live.set_live(root, SLUG, "cost", True)
    def run():                                             # the rebuild comes out with another hook
        _edit_page(d, lambda p: p["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]
                   .update(text="Ganz anders gesagt."))
        return 0, ""
    refresh._rebuild_keeping_release(root, SLUG, "20261207T000002Z", run)
    assert live.live_segments(root, SLUG) == {"cost"}      # the live page is unchanged: still live
    refresh.promote_version(SLUG, "20261207T000002Z", root)
    assert live.live_segments(root, SLUG) == set() and live.changed_live(d) == {"cost"}


def test_the_map_says_changed_since_marked_live(env):
    from app import variants_view as VV
    from pipeline.build.request import load_page_types
    from pipeline.personalise import live
    from pipeline.personalise.spec import load_spec
    root, runner, chrome, d = env
    live.set_live(root, SLUG, "cost", True)
    _edit_page(d, lambda p: p["variants"]["slots"]["hero_hook"]["alternatives"]["cost"].update(text="Neu."))
    page = json.loads((d / "page.json").read_text())
    m = VV.journey_map(page, load_spec(), [], slug=SLUG, page_types=load_page_types(),
                       live=live.live_segments(root, SLUG), changed=live.changed_live(d))
    html = VV.map_html(m)
    assert html.count("Changed since marked live — mark live again") == 1
    rows = {r["interest"]: r for r in m["rows"]}
    assert rows["cost"]["live"] is False and rows["cost"]["changed"] and not rows["working_professional"]["changed"]


# ---------- item B: a layout gate that did not run opens a card, never a block ----------

def _cards(root, kind):
    return [e for e in _open_cards(root) if e["exception_kind"] == kind]


def _report(d):
    return json.loads((d / "report.json").read_text(encoding="utf-8"))


def _unaudited(root, slug, rel, cfg):
    """No Chrome: the audit runs and writes no result."""
    raise RuntimeError("no Chrome")


def test_unaudited_layout_opens_one_card_with_the_lighthouse_action_and_does_not_block(env):
    from app import refresh_view
    root, runner, chrome, d = env
    before = _report(d)["status"]
    command.recheck_page(PID, root=root, audit=_unaudited)
    command.recheck_page(PID, root=root, audit=_unaudited)           # twice: still one card
    rep = _report(d)
    assert rep["status"] == before == "auto_released" and "layout_shift_block" not in rep
    cards = _cards(root, "layout_not_checked")
    assert len(cards) == 1 and cards[0]["reason"].startswith("Layout not checked")
    item = cards[0]["evidence"]["open_checks"][0]
    assert item["user_action"] == {"label": "Run Lighthouse again", "button": "run_lighthouse"}
    assert [o["name"] for o in rep["open_checks"]].count("no_layout_shift") == 1
    assert _cards(root, "release_blocked") == []
    # publish is not refused: a waiting version is still ready with that card open
    vdir = d / "versions" / "20261207T000003Z"
    vdir.mkdir(parents=True)
    (vdir / "report.json").write_text(json.dumps({"status": "auto_released"}), encoding="utf-8")
    ready, why = refresh_view.version_ready(root, SLUG, "20261207T000003Z", _open_cards(root),
                                            {"id": "other"})
    assert ready, why


def test_a_later_audit_closes_the_not_checked_card_pass_or_fail(env):
    root, runner, chrome, d = env
    command.recheck_page(PID, root=root, audit=_unaudited)
    assert len(_cards(root, "layout_not_checked")) == 1
    command.recheck_page(PID, root=root, audit=chrome.audit)          # audited, no shift
    assert _cards(root, "layout_not_checked") == [] and "no_layout_shift" not in [
        o["name"] for o in _report(d).get("open_checks") or []]
    assert _report(d)["status"] == "auto_released"
    command.recheck_page(PID, root=root, audit=_unaudited)
    chrome.cls = {"cost-": 0.3}
    command.recheck_page(PID, root=root, audit=chrome.audit)          # audited, shifts: the gate blocks
    assert _cards(root, "layout_not_checked") == [] and len(_cards(root, "release_blocked")) == 1
    assert _report(d)["status"] == "exception"


def test_a_page_without_variations_never_gets_the_card(env):
    root, runner, chrome, d = env
    _edit_page(d, lambda p: p.pop("variants"))
    command.recheck_page(PID, root=root, audit=_unaudited)
    assert _cards(root, "layout_not_checked") == []
    assert "no_layout_shift" not in [o["name"] for o in _report(d).get("open_checks") or []]


def test_a_gate_already_blocking_keeps_its_block_when_a_later_audit_does_not_run(env):
    root, runner, chrome, d = env
    chrome.cls = {"cost-": 0.3}
    command.recheck_page(PID, root=root, audit=chrome.audit)
    assert _report(d)["status"] == "exception"
    command.recheck_page(PID, root=root, audit=_unaudited)            # not run: never a pass
    assert _report(d)["status"] == "exception" and len(_cards(root, "release_blocked")) == 1
    assert _cards(root, "layout_not_checked") == []


# ---------- review fixes ----------

def test_a_layout_pass_leaves_another_gates_release_card_open(env):
    """Review 1: a card blocked by top_facts that merely lists no_layout_shift among its open
    checks is not the layout gate's card."""
    from pipeline.decisions import append_decision
    root, runner, chrome, d = env
    append_decision(root / "data/decisions", SLUG, step="write", subject="run:write",
                    action="exception", exception_kind="release_blocked", reason="top facts missing",
                    evidence={"failed": ["top_facts"], "open_checks": [
                        {"name": "top_facts"}, {"name": "no_layout_shift"}]})
    chrome.cls = {"cost-": 0.3}
    command.recheck_page(PID, root=root, audit=chrome.audit)
    chrome.cls = {}
    command.recheck_page(PID, root=root, audit=chrome.audit)            # layout pass
    left = [e["reason"] for e in _cards(root, "release_blocked")]
    assert left == ["top facts missing"]


def test_the_map_ignores_a_recheck_made_on_another_page_version():
    from tests.test_app_variants_view import make_page
    page = make_page()
    from tests.test_app_variants_view import VV, ALL_LABELS, cells, jm
    rep = {"kept_round": 1, "rounds": [{"round": 1, "gates": [
        {"name": "du", "status": "pass", "issues": [], "view_labels": ALL_LABELS}]}],
        "lighthouse": {"at": "2026-12-07T08:00:00+00:00", "no_layout_shift": {"status": "pass", "issues": []}}}
    old_fail = {"checked_at": "2026-12-07T09:00:00+00:00", "page_sha256": "OLD", "checks": [{
        "name": "no_layout_shift", "status": "fail",
        "issues": ["view cost × deciding (mobile): layout shift 0.4 is above 0.1"]}]}
    res = VV.results_from_report(rep, old_fail, "NEW")
    assert {c["status"] for c in cells(jm(page, results=res))} == {"pass"}     # RED: a fail cell
    res = VV.results_from_report(rep, {**old_fail, "page_sha256": "NEW"}, "NEW")
    assert any(c["status"] == "fail" for c in cells(jm(page, results=res)))


def test_the_audit_uses_one_live_set_for_views_and_record(env):
    """Review 3: the live file changes while Lighthouse runs: the record names the set the views used."""
    from pipeline import lighthouse as L
    from pipeline.personalise.live import set_live
    root, runner, chrome, d = env
    set_live(root, SLUG, "cost", True)
    calls = []
    inner = chrome.run

    def run(args, timeout, chr_):
        if not calls:
            set_live(root, SLUG, "working_professional", True)       # changes mid-audit
        calls.append(args[0])
        return inner(args, timeout, chr_)
    L.audit_pages(root, L.load_lighthouse_config(), pages=[{"slug": SLUG, "rel": ""}],
                  base_url="http://fake", run=run, chrome=None, now="2026-12-07T00:00:00Z")
    doc = json.loads((d / "lighthouse.json").read_text())
    assert doc["live"] == ["cost"]
    assert not any("working_professional" in k for k in doc["views"])


def test_a_failed_log_restores_the_live_file_byte_for_byte(env, monkeypatch):
    """Review 4: an undo must not re-hash the page's current text."""
    from app import variants_view
    from pipeline.personalise import live
    import pipeline.decisions as dec
    root, runner, chrome, d = env
    live.set_live(root, SLUG, "cost", True)
    _edit_page(d, lambda p: p["variants"]["slots"]["hero_hook"]["alternatives"]["cost"].update(text="Neu."))
    before = (d / "live_variants.json").read_bytes()
    monkeypatch.setattr(dec, "append_decision", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    note = variants_view.apply_live(root, SLUG, "working_professional", True)
    assert "stays as it was" in note
    assert (d / "live_variants.json").read_bytes() == before
    (d / "live_variants.json").unlink()
    variants_view.apply_live(root, SLUG, "cost", True)
    assert not (d / "live_variants.json").exists()                # was absent: absent again


def test_a_lighthouse_that_raised_still_opens_the_not_checked_card(env, monkeypatch):
    """Review 5: run.py's build path, lighthouse_fix raises."""
    from types import SimpleNamespace as A
    from pipeline import create, run
    root, runner, chrome, d = env
    monkeypatch.setattr(create, "PAGES_DIR", root / "data/pages")
    monkeypatch.setattr(command, "rebuild_page", lambda pid, r: (0, "built"))
    monkeypatch.setattr(command, "lighthouse_fix", lambda *a, **k: (_ for _ in ()).throw(OSError("no chrome")))
    monkeypatch.setattr(command, "ROOT", root)
    monkeypatch.setattr(run, "_programmes", lambda: [{"slug": SLUG}])
    assert run.cmd_build(A(page=PID, programme=None, no_lighthouse=False)) == 0
    assert len(_cards(root, "layout_not_checked")) == 1
    assert _report(d)["status"] == "auto_released"


def test_lighthouse_switched_off_on_a_variants_page_opens_the_card_too(env, monkeypatch):
    from types import SimpleNamespace as A
    from pipeline import create, run
    root, runner, chrome, d = env
    monkeypatch.setattr(create, "PAGES_DIR", root / "data/pages")
    monkeypatch.setattr(command, "rebuild_page", lambda pid, r: (0, "built"))
    monkeypatch.setattr(command, "ROOT", root)
    monkeypatch.setattr(run, "_programmes", lambda: [{"slug": SLUG}])
    assert run.cmd_build(A(page=PID, programme=None, no_lighthouse=True)) == 0
    assert len(_cards(root, "layout_not_checked")) == 1

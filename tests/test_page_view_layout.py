"""Phase B part 4 (docs/workbench_design_system.md R1, R3, R7; the user's decisions 5 and 6):
the page view has an H1 title, ONE header sentence (tag + what needs you + score with target +
built when), details under "Read more about this page", exactly one primary button, and
Sources / Facts / Keywords inside one collapsed "Inputs" block."""
from app import page_checks as pc
from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: F401


def test_page_sentence_says_state_needs_score_and_when():
    h = pc.page_sentence("held back", open_items=1, needs=2, score=72.0, target=80,
                         built="2 h ago")
    assert "wb-tag-needs'>Held back<" in h          # a needs status keeps its own word
    assert "2 checks need you · score 72 (target 80) · built 2 h ago" in h


def test_page_sentence_without_needs_or_target():
    h = pc.page_sentence("released", open_items=0, needs=0, score=85.5, target=None, built=None)
    assert "Released<" in h and "nothing needs you" in h and "score 85.5 (target unknown)" in h


def test_plant_page_sentence_escapes():
    assert "<b>" not in pc.page_sentence("held back", 0, 1, None, 80, "<b>x</b>")


def _primaries(at):
    return [b for b in at.button if b.proto.type == "primary"] + \
           [b for b in at.get("link_button") if getattr(b.proto, "type", "") == "primary"]


def test_built_page_has_one_primary_and_title_and_sentence(root):  # noqa: F811
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert len(_primaries(at)) == 1                                      # R1
    assert any(t.proto.body.startswith("Musterfach Testkunde") for t in at.title)   # R7 H1
    t = _text(at)
    assert "Read more about this page" in t
    assert "Page heading:" not in "\n".join(c.proto.body for c in at.caption)


def test_open_item_gets_the_primary_not_rebuild(root):  # noqa: F811
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    prim = _primaries(at)
    assert prim and prim[0].key != "pd-rebuild"        # something waits: its button leads


def test_inputs_block_is_one_collapsed_expander_with_the_tabs(root):  # noqa: F811
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    inputs = [e for e in at.expander if e.proto.label == "Inputs"]
    assert len(inputs) == 1 and not inputs[0].proto.expanded
    assert [t.proto.label for t in inputs[0].tabs] == ["Sources", "Facts", "Keywords"]
    subs = [h.proto.body for h in at.subheader]
    assert "Sources, facts and keywords" not in subs


def test_nothing_waits_makes_rebuild_the_one_primary(root, monkeypatch):  # noqa: F811
    """R1: page built, every check passed, no open item → Rebuild this page is the primary."""
    import json
    from types import SimpleNamespace
    import pipeline.checks.lighthouse as lhmod
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["status"], rep["decision"] = "auto_released", {"status": "auto_released"}
    for r in rep["rounds"]:
        r["gates"] = [{"name": "du", "kind": "gate", "status": "pass", "passed": True,
                       "issues": [], "checked": "du"}]
        r["diagnosis"] = []
    (page / "report.json").write_text(json.dumps(rep))
    for f in (root / "data/decisions").glob("*.jsonl"):
        f.unlink()
    monkeypatch.setattr(lhmod, "check_lighthouse", lambda *a, **k: SimpleNamespace(
        status="pass", passed=True, kind="score", checked="mobile + desktop", issues=[]))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    prim = _primaries(at)
    assert [b.key for b in prim] == ["pd-rebuild"], [b.key for b in prim]


def test_plant_open_decision_without_failed_checks_is_never_nothing_needs_you():
    """PLANT (review): an open decision counts in the sentence, not only in the tag."""
    h = pc.page_sentence("held back", open_items=1, needs=0, score=None, target=80, built=None)
    assert "nothing needs you" not in h and "1 decision needs you" in h
    h2 = pc.page_sentence("held back", open_items=2, needs=1, score=None, target=80, built=None)
    assert "2 decisions and 1 check need you" in h2


def test_plant_disabled_first_button_does_not_take_the_primary(root, monkeypatch):  # noqa: F811
    """PLANT (review): a failed check whose button is disabled (accept_gap without any open gap)
    must not swallow the primary; the next real step leads, else Rebuild."""
    import json
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["open_checks"] = [{"name": "top_facts", "group": "Facts & trust", "status": "fail",
                           "owner": "facts", "why_not_fixed": "no source",
                           "user_action": {"label": "Accept as gap", "button": "accept_gap"}}]
    (page / "report.json").write_text(json.dumps(rep))
    for f in (root / "data/decisions").glob("*.jsonl"):
        f.unlink()
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    prim = _primaries(at)
    assert len(prim) == 1 and not prim[0].disabled and prim[0].key != "fc-top_facts"


def test_not_built_page_create_is_primary_and_inputs_collapsed(root):  # noqa: F811
    import shutil
    import yaml
    progs = yaml.safe_load((root / "config/programmes.yaml").read_text())
    progs["programmes"].append({"slug": "zz-neu", "name": "Neufach", "degree": "B.A."})
    (root / "config/programmes.yaml").write_text(yaml.safe_dump(progs, allow_unicode=True))
    at = _run(screen="workspace", page="zz-neu")
    prim = _primaries(at)
    assert [b.key for b in prim] == ["create_zz-neu"]
    inputs = [e for e in at.expander if e.proto.label == "Inputs"]
    assert inputs and not inputs[0].proto.expanded      # the user: the brief comes via the chat
    # the user (2026-12-03): no brief form or toggle on the page; the brief comes via the chat
    assert not any("brief" in t.proto.label.lower() for t in at.toggle)
    assert not any("brief" in b.proto.label.lower() for b in at.button)
    assert not any(e.proto.label in ("Add a programme brief", "Edit programme brief")
                   for e in at.expander)


def test_spend_request_renders_inside_inputs_without_a_second_primary(root):  # noqa: F811
    """PLANT (review): a paid-volume request shows in Inputs › Keywords; it must neither crash
    the page (nested expander) nor add a second primary."""
    from pipeline.decisions import append_decision
    append_decision(root / "data/decisions", SLUG, step="seo", subject="keywords:volume",
                    action="exception", exception_kind="spend_approval",
                    reason="Paid search volume needs approval",
                    evidence={"keywords": ["kw a", "kw b"], "estimate_usd": 0.01,
                              "request_id": f"{SLUG}__overview"})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert len(_primaries(at)) == 1
    assert "kw a" in _text(at)


def test_running_rebuild_shows_after_switching_screens(root):  # noqa: F811
    """The user (2026-12-03): "clicking rebuilding and then switching the screen stopped it i
    think". The run went on, but a fresh visit (no session state) showed nothing. A live run
    must show on the page view whether or not this browser session started it."""
    import os
    runs = root / "data" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"rebuild-{SLUG}__overview.lock").write_text(str(os.getpid()))   # alive process
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert "keeps going" in "\n".join(i.proto.body for i in at.info)

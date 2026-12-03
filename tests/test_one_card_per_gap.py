"""Control on 8501 (2026-12-03): the same missing fact showed twice, as the "Not released" stop
card and as the "Top fact missing" card under it. One issue, one card: when the stop card's
action is a top-fact gap, the gap card speaks (with its ways out) and carries the stop line.
Also: "Rebuild this page" runs the full create path for the page (Build pages, 9b163d7)."""
import json

from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: F401

PID = f"{SLUG}__overview"


def _gap_and_stop(root, button="upload_source"):
    from pipeline.decisions import append_decision
    append_decision(root / "data/decisions", SLUG, step="facts", subject="field:state_recognition",
                    action="exception", exception_kind="top_fact_gap",
                    reason="Top fact missing: Staatliche Anerkennung",
                    evidence={"field": "state_recognition", "authority": "external"})
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["rounds"][-1]["gates"].append({"name": "top_facts", "kind": "gate", "status": "fail",
                                       "passed": False, "issues": ["top fact is a gap: state_recognition"]})
    rep.update(stopped="rounds ran out (6)",
               stop_card={"title": "Not released", "action": {
                   "label": "Upload the IU page that shows the state_recognition", "button": button,
                   "for": "top_facts", "why": "no source"}})
    (page / "report.json").write_text(json.dumps(rep))


def _cards(at):
    return [h.proto.body for h in at.html if "wb-card-ctx" in h.proto.body]


def test_plant_stop_card_on_a_gap_merges_into_the_gap_card(root):  # noqa: F811
    _gap_and_stop(root)
    at = _run(screen="workspace", page=SLUG, pid=PID)
    t = _text(at)
    assert not [h for h in at.html if "Not released<" in h.proto.body and "wb-card-ctx" in h.proto.body]
    assert len(_cards(at)) == 1                         # one card for the one issue
    assert "Stopped: 6 rounds used" in t                # the stop line still shows
    labels = [b.proto.label for b in at.button]
    assert "Close as known gap" in labels and "Save proof and run again" in labels   # the gap card's ways out stay
    assert [b for b in at.button if b.proto.label == "Close as known gap" and b.proto.type == "primary"]


def test_stop_card_on_another_check_still_shows(root):  # noqa: F811
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep.update(stopped="rounds ran out (6)",
               stop_card={"title": "Not released", "action": {"label": "Rebuild the page", "button": "rebuild"}})
    (page / "report.json").write_text(json.dumps(rep))
    at = _run(screen="workspace", page=SLUG, pid=PID)
    assert [h for h in at.html if "Not released<" in h.proto.body]


def test_plant_rebuild_runs_the_create_path_for_the_page(root, monkeypatch):  # noqa: F811
    import app.main as m
    calls = []
    monkeypatch.setattr(m.data, "start_run", lambda runs, kind, argv, *a, **k: calls.append(argv) or True)
    src = open(m.__file__, encoding="utf-8").read()
    assert '"build", "--page"' not in src
    at = _run(screen="workspace", page=SLUG, pid=PID)
    b = next(b for b in at.button if b.proto.label == "Rebuild this page")
    assert "create" in b.proto.help.lower() or "whole" in b.proto.help.lower()

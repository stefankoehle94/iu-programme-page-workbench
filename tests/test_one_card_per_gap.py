"""Control on 8501 (2026-12-03): the same missing fact showed twice, as the "Not released" stop
card and as the "Top fact missing" card under it. One issue, one card: when the stop card's
action is a top-fact gap, the gap card speaks (with its ways out) and carries the stop line.
Also: "Rebuild this page" runs the full create path for the page (Build pages, 9b163d7)."""
import json

from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: F401

PID = f"{SLUG}__overview"


def _gap_and_stop(root, button="upload_source", tried=True):
    """tried: research already looked for it and found nothing (else the gap card leads with
    research, the user 2026-12-03)."""
    from pipeline.decisions import append_decision
    if tried:
        req = root / "data/requests"
        req.mkdir(parents=True, exist_ok=True)
        (req / f"{SLUG}__facts.result.json").write_text(json.dumps(
            {"at": "2026-12-03T10:00:00+00:00",
             "results": {"state_recognition": {"status": "not_found", "reason": "no page states it"}}}))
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


def test_plant_rebuild_runs_the_create_path_for_the_page(root):  # noqa: F811
    import app.main as m
    assert m._rebuild_argv(PID) == [m.PY, "-m", "pipeline.run", "create", "--page", PID]
    src = open(m.__file__, encoding="utf-8").read()
    assert '"build", "--page"' not in src
    at = _run(screen="workspace", page=SLUG, pid=PID)
    b = next(b for b in at.button if b.proto.label == "Rebuild this page")
    assert "create path" in b.proto.help


def test_plant_the_named_gap_leads_even_after_another_card(root):  # noqa: F811
    """Review: another open decision logged first must not take the primary or push the gap
    card into "Show more"; exactly one primary on the screen (R1)."""
    from pipeline.decisions import append_decision
    for i in range(3):
        append_decision(root / "data/decisions", SLUG, step="facts", subject=f"field:other{i}",
                        action="exception", exception_kind="unresolved_conflict",
                        reason=f"Conflict {i}", evidence={"field": f"other{i}"})
    _gap_and_stop(root)
    at = _run(screen="workspace", page=SLUG, pid=PID)
    prim = [b for b in at.button if b.proto.type == "primary"]
    assert len(prim) == 1 and prim[0].proto.label == "Close as known gap", [b.proto.label for b in prim]
    first = next(h.proto.body for h in at.html if "wb-card-ctx" in h.proto.body)
    assert "Staatliche Anerkennung" in first


def test_stop_line_reads_as_one_sentence(root):  # noqa: F811
    _gap_and_stop(root)
    t = _text(_run(screen="workspace", page=SLUG, pid=PID))
    assert "Stopped: 6 rounds used. The missing fact below holds it back." in t
    assert ": the missing fact" not in t

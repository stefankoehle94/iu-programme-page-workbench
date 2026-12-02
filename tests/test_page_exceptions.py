"""STEP 7: only EXCEPTION_KINDS reach the user. A tree page that ends as an exception opens ONE
exception decision of a known kind with evidence.request_id; the same outcome again opens
nothing new; a later release resolves it. Offline (demo root, EchoRunner)."""
import pytest

from pipeline.build import command
from pipeline.decisions import EXCEPTION_KINDS, load_decisions, open_exceptions
from tests.fixtures import demo_root as demo
from tests.test_phase5_offline import EchoRunner

FERN = f"{demo.SLUG}__study_model__fernstudium"
VOLL = f"{demo.SLUG}__variant__fernstudium--vollzeit"
DUAL = f"{demo.SLUG}__study_model__duales-studium"


@pytest.fixture
def droot(tmp_path):
    return demo.build_demo_root(tmp_path / "root")


def opened(root, rid=None):
    return [e for e in open_exceptions(load_decisions(root / "data/decisions", demo.SLUG))
            if rid is None or (e.get("evidence") or {}).get("request_id") == rid]


def test_every_page_exception_has_a_known_kind_and_its_request_id(droot):
    exc = opened(droot)
    assert exc, "the demo has exception pages"
    for e in exc:
        assert e["exception_kind"] in EXCEPTION_KINDS
        assert e["evidence"]["request_id"] and e["subject"] == f"page:{e['evidence']['request_id']}"


def test_the_kind_follows_what_blocked_the_page(droot):
    assert [e["exception_kind"] for e in opened(droot, FERN)] == ["top_fact_gap"]
    assert [e["exception_kind"] for e in opened(droot, VOLL)] == ["hard_fail_3x"]
    assert opened(droot, DUAL) == []                       # released: nothing for the user


def test_plant_a_second_build_with_the_same_outcome_opens_no_second_card(droot):
    command.rebuild_page(FERN, EchoRunner(), root=droot)
    assert len(opened(droot, FERN)) == 1


def test_a_released_rebuild_resolves_the_open_exception(droot):
    import json
    from pipeline import registry
    # give the study model its own price and duration: the top-fact gap is gone
    path = droot / f"data/facts/{demo.SLUG}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for f in doc["facts"]:
        if f["id"] in ("f_p_voll", "f_d_voll"):
            doc["facts"].append({**f, "id": f["id"] + "_sm", "scope": "fernstudium",
                                 "model": "Fernstudium"})
    path.write_text(json.dumps(doc), encoding="utf-8")
    code, summary = command.rebuild_page(FERN, EchoRunner(), root=droot)
    if registry.get(FERN, root=droot)["build"]["status"] == "auto_released":
        assert opened(droot, FERN) == []
    else:                                                  # still blocked: a different reason
        assert all(e["exception_kind"] != "top_fact_gap" for e in opened(droot, FERN)), summary


def test_skip_decisions_name_the_skipped_pages(droot):
    skips = [d for d in load_decisions(droot / "data/decisions", demo.SLUG)
             if d["action"] == "skip"]
    assert skips and set(skips[-1]["evidence"]["request_ids"]) == {
        f"{demo.SLUG}__variant__fernstudium--teilzeit", f"{demo.SLUG}__variant__fernstudium--kompakt"}


def test_every_write_decision_carries_a_request_id(droot):
    for d in load_decisions(droot / "data/decisions", demo.SLUG):
        if d["step"] == "write":
            ev = d.get("evidence") or {}
            assert ev.get("request_id") or ev.get("request_ids"), d


def test_plant_a_card_the_user_closed_is_not_reopened_for_the_same_outcome(droot):
    from pipeline.decisions import append_decision
    card = opened(droot, FERN)[0]
    append_decision(droot / "data/decisions", demo.SLUG, step="write", subject=card["subject"],
                    action="resolve", who="user", overrules=card["id"],
                    reason="accepted as a gap", evidence={"request_id": FERN})
    command.rebuild_page(FERN, EchoRunner(), root=droot)
    assert opened(droot, FERN) == []

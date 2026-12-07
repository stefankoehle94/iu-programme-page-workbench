"""The user approves a pasted link as proof (the user 2026-12-07, F24 → F25: "I just need to be
able to past the link thats it also dont care about the sentence"). The link alone settles the
top-fact gap (logged as the user's approval, not machine-checked); no fact is written, so the
page states nothing new. Withdraw undoes it. tmp dirs only, never live data/."""
import pytest

from pipeline import user_proof as up
from pipeline.build.loop import accepted_gaps
from pipeline.decisions import append_decision, load_decisions, open_exceptions

SLUG = "psychologie"
URL = "https://antrag.akkreditierungsrat.de/akkrstudiengaenge/?hochschule=1"


def _gap(tmp_path, field="state_recognition"):
    return append_decision(tmp_path, SLUG, step="facts", subject=f"field:{field}",
                           action="exception", exception_kind="top_fact_gap",
                           reason="no source", evidence={"field": field})


def test_link_alone_is_logged_with_the_user_link_date_and_note(tmp_path):
    a = up.approve(tmp_path, SLUG, field="state_recognition", url=URL, note="checked by hand")
    d = load_decisions(tmp_path, SLUG)[-1]
    assert d["id"] == a["id"] and d["who"] == "user" and d["action"] == up.APPROVE
    assert d["evidence"]["url"] == URL and d["evidence"]["note"] == "checked by hand" and d["at"]
    assert "statement" not in d["evidence"]                 # nothing typed, nothing derived


@pytest.mark.parametrize("kw", [{"url": "javascript:alert(1)"}, {"url": ""}, {"field": ""}])
def test_plant_incomplete_approval_writes_nothing(tmp_path, kw):
    with pytest.raises(ValueError):
        up.approve(tmp_path, SLUG, **{"field": "state_recognition", "url": URL, **kw})
    assert load_decisions(tmp_path, SLUG) == []


def test_link_closes_the_open_gap_and_the_build_accepts_the_field(tmp_path):
    g = _gap(tmp_path)
    up.approve(tmp_path, SLUG, field="state_recognition", url=URL)
    log = load_decisions(tmp_path, SLUG)
    assert g["id"] not in {e["id"] for e in open_exceptions(log)}
    acc = accepted_gaps(log, SLUG, ["state_recognition"])
    assert [a["field"] for a in acc] == ["state_recognition"] and acc[0]["who"] == "user"


def test_link_settles_the_field_even_without_an_open_gap_card(tmp_path):
    up.approve(tmp_path, SLUG, field="state_recognition", url=URL)
    acc = accepted_gaps(load_decisions(tmp_path, SLUG), SLUG, ["state_recognition"])
    assert "not machine-checked" in acc[0]["reason"]


def test_plant_withdrawn_approval_accepts_nothing(tmp_path):
    _gap(tmp_path)
    a = up.approve(tmp_path, SLUG, field="state_recognition", url=URL)
    up.withdraw(tmp_path, SLUG, a["id"])
    log = load_decisions(tmp_path, SLUG)
    assert accepted_gaps(log, SLUG, ["state_recognition"]) == []
    assert up.active(log) == []


def test_plant_approval_for_another_field_or_programme_does_not_count(tmp_path):
    up.approve(tmp_path, SLUG, field="accreditation", url=URL)
    log = load_decisions(tmp_path, SLUG)
    assert accepted_gaps(log, SLUG, ["state_recognition"]) == []
    assert accepted_gaps(log, "betriebswirtschaftslehre", ["accreditation"]) == []


def test_host_note_says_when_the_site_may_not_prove_the_field():
    assert up.host_note(URL, ["www.hochschulkompass.de"])
    assert up.host_note("https://www.hochschulkompass.de/x", ["www.hochschulkompass.de"]) is None


def test_plant_left_over_user_fact_source_builds_no_path(tmp_path):
    from pipeline.build.command import source_hash
    assert source_hash(tmp_path, up.PREFIX + "../../x:d_1") is None


def test_left_over_user_fact_is_dropped_by_the_next_facts_run(tmp_path):
    from pipeline.facts import merge_with_previous
    fields = [{"key": "state_recognition", "label": "Staatliche Anerkennung",
               "authority": "external", "question": "Ist die IU staatlich anerkannt?"}]
    old = {"facts": [{"id": "f_user_x", "source_id": up.PREFIX + "p:d_1", "field": "state_recognition",
                      "status": "approved", "decided_by": "user"}]}
    out = merge_with_previous({"facts": [], "rejected": []}, old, fields, [],
                              {"tiers": {}, "blocked": {"domains": []}}, tmp_path)
    assert out["facts"] == [] and out["rejected"] == []


def test_stop_card_never_asks_again_for_a_settled_gap(tmp_path, monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "DECISIONS", tmp_path)
    rep = {"decision": {"top_fact_gaps": ["state_recognition"]}}
    assert not m._gap_stop_settled(rep, SLUG, "upload_source")
    up.approve(tmp_path, SLUG, field="state_recognition", url=URL)
    assert m._gap_stop_settled(rep, SLUG, "upload_source")
    assert not m._gap_stop_settled(rep, SLUG, "rebuild")          # other stop cards stay
    assert not m._gap_stop_settled({"decision": {"top_fact_gaps": ["state_recognition", "price"]}},
                                   SLUG, "accept_gap")             # one still open

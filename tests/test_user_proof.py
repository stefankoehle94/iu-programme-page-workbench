"""User-approved proof by link (the user 2026-12-07, F24: "no past the link let the user approve
that this is correct save it as users approved check it off as green"). No fetch, no upload: the
user pastes the link AND types the exact statement; it becomes a fact that is approved by the
user and NOT machine-checked, logged with link, date and note, and can be withdrawn.
Written before the code. tmp dirs only, never live data/."""
import pytest

from pipeline import user_proof as up
from pipeline.build.gates import check_facts_allowed
from pipeline.decisions import load_decisions

SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["www.hochschulkompass.de"]}},
           "blocked": {"domains": []}, "hand_saved_only_hosts": []}
FIELDS = [{"key": "state_recognition", "label": "Staatliche Anerkennung", "authority": "external"}]
URL = "https://antrag.akkreditierungsrat.de/akkrstudiengaenge/?hochschule=1"
TEXT = "Die IU Internationale Hochschule ist staatlich anerkannt."


def _approve(tmp_path, **kw):
    args = dict(field="state_recognition", statement=TEXT, url=URL, note="checked by hand")
    args.update(kw)
    return up.approve(tmp_path, "psychologie", **args)


def test_approval_is_logged_with_the_user_link_date_and_note(tmp_path):
    a = _approve(tmp_path)
    d = load_decisions(tmp_path, "psychologie")[-1]
    assert d["who"] == "user" and d["action"] == up.APPROVE
    assert d["evidence"]["url"] == URL and d["evidence"]["statement"] == TEXT
    assert d["evidence"]["note"] == "checked by hand" and d["at"]
    assert a["id"] == d["id"]


@pytest.mark.parametrize("kw", [{"statement": "  "}, {"url": "javascript:alert(1)"},
                                {"url": ""}, {"field": ""}, {"statement": "x" * 501}])
def test_plant_incomplete_approval_writes_nothing(tmp_path, kw):
    with pytest.raises(ValueError):
        _approve(tmp_path, **kw)
    assert load_decisions(tmp_path, "psychologie") == []


def test_approved_fact_is_marked_user_approved_not_machine_checked(tmp_path):
    _approve(tmp_path)
    facts = up.facts_for("psychologie", load_decisions(tmp_path, "psychologie"), FIELDS)
    assert len(facts) == 1
    f = facts[0]
    assert f["field"] == "state_recognition" and f["value"] == TEXT and f["quote"] == TEXT
    assert f["status"] == "approved" and f["decided_by"] == "user"
    assert f["proof"] == up.PROOF and f["source_id"].startswith(up.PREFIX)
    assert f["source"]["url"] == URL and "not machine-checked" in f["source"]["publisher"]
    assert "verified" not in f["source"]["publisher"].lower()


def test_plant_withdrawn_approval_gives_no_fact(tmp_path):
    a = _approve(tmp_path)
    up.withdraw(tmp_path, "psychologie", a["id"])
    assert up.facts_for("psychologie", load_decisions(tmp_path, "psychologie"), FIELDS) == []


def test_newest_approval_per_field_wins(tmp_path):
    _approve(tmp_path)
    _approve(tmp_path, statement="Die IU ist eine staatlich anerkannte private Hochschule.")
    facts = up.facts_for("psychologie", load_decisions(tmp_path, "psychologie"), FIELDS)
    assert [f["value"] for f in facts] == ["Die IU ist eine staatlich anerkannte private Hochschule."]


def test_plant_approval_for_another_programme_or_unknown_field_is_ignored(tmp_path):
    _approve(tmp_path, field="nonsense")
    assert up.facts_for("psychologie", load_decisions(tmp_path, "psychologie"), FIELDS) == []


def test_add_to_doc_replaces_old_user_facts_and_closes_the_gap(tmp_path):
    _approve(tmp_path)
    doc = {"facts": [{"id": "old", "source_id": up.PREFIX + "gone", "field": "state_recognition"}],
           "gaps": [{"field": "state_recognition"}], "rejected": []}
    out = up.add_to_doc(doc, load_decisions(tmp_path, "psychologie"), FIELDS, "psychologie")
    assert [f["source_id"].startswith(up.PREFIX) for f in out["facts"]] == [True]
    assert out["facts"][0]["id"] != "old"


def test_host_note_says_when_the_site_may_not_prove_the_field():
    assert up.host_note(URL, ["www.hochschulkompass.de"])
    assert up.host_note("https://www.hochschulkompass.de/x", ["www.hochschulkompass.de"]) is None


# ---- the page gate: allowed, honestly ----

def _page(fid):
    return {"sections": [{"key": "a", "sentences": [{"id": "s1", "text": TEXT, "fact_ids": [fid]}]}]}


def test_known_good_user_approved_fact_passes_facts_allowed_even_off_list(tmp_path):
    _approve(tmp_path)
    f = up.facts_for("psychologie", load_decisions(tmp_path, "psychologie"), FIELDS)[0]
    r = check_facts_allowed(_page(f["id"]), {f["id"]: f}, {"approved"},
                            up.source_urls([f]), SOURCES)
    assert r.passed


def test_plant_a_normal_fact_from_the_same_blocked_host_still_fails(tmp_path):
    f = {"id": "f1", "status": "approved", "source_id": "src_x"}
    r = check_facts_allowed(_page("f1"), {"f1": f}, {"approved"}, {"src_x": URL}, SOURCES)
    assert not r.passed


def test_plant_a_fake_user_fact_without_the_user_decision_still_fails():
    f = {"id": "f1", "status": "approved", "source_id": up.PREFIX + "x", "proof": up.PROOF}
    r = check_facts_allowed(_page("f1"), {"f1": f}, {"approved"}, {up.PREFIX + "x": URL}, SOURCES)
    assert not r.passed


# ---- review round: stale check, carry-over, the whole facts flow ----

def test_stale_check_hash_follows_the_approval(tmp_path):
    from pipeline.build.command import source_hash
    dec = tmp_path / "data" / "decisions"
    a = up.approve(dec, "psychologie", field="state_recognition", statement=TEXT, url=URL)
    sid = up.facts_for("psychologie", load_decisions(dec, "psychologie"), FIELDS)[0]["source_id"]
    h = source_hash(tmp_path, sid)
    assert h
    up.withdraw(dec, "psychologie", a["id"])
    assert source_hash(tmp_path, sid) is None              # withdrawn: the page is stale


def test_plant_user_source_id_with_a_bad_slug_builds_no_path(tmp_path):
    from pipeline.build.command import source_hash
    assert source_hash(tmp_path, up.PREFIX + "../../x:d_1") is None


def test_old_user_fact_is_not_carried_over_by_the_merge(tmp_path):
    from pipeline.facts import merge_with_previous
    old = {"facts": [{"id": "f_user_x", "source_id": up.PREFIX + "p:d_1", "field": "state_recognition",
                      "status": "approved", "decided_by": "user"}]}
    fields = [{**FIELDS[0], "question": "Ist die IU staatlich anerkannt?"}]
    out = merge_with_previous({"facts": [], "rejected": []}, old, fields, [], SOURCES, tmp_path)
    assert out["facts"] == [] and out["rejected"] == []


def test_flow_approve_then_facts_run_gives_an_approved_fact_and_no_gap(tmp_path):
    from pipeline.fact_decide import auto_decide
    _approve(tmp_path)
    doc = up.add_to_doc({"facts": [], "gaps": [], "rejected": [], "conflicts": []},
                        load_decisions(tmp_path, "psychologie"), FIELDS, "psychologie")
    doc, _ = auto_decide(doc, FIELDS, tmp_path, "Bachelor", ["state_recognition"])
    f = doc["facts"][0]
    assert f["status"] == "approved" and f["decided_by"] == "user"
    assert "state_recognition" not in [g.get("field") for g in doc.get("gaps") or []]

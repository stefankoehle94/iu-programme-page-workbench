"""A forum (question-only host, e.g. www.fernstudi.net) is never a fact and never an FAQ answer
source, end to end (Workbench's missing guard, relayed by Control 2026-12-03). Written BEFORE
the code. Each planted case has a switch-off proof: without the question-only entry in the
sources config the same forum statement WOULD get through, so the guard is what blocks it.

Paths covered: the facts file (build_fact_file), a rerun that keeps old decided facts
(merge_with_previous), the FAQ answer list (build_questions fact_ids, also of the general
forms) and the research hook (research() "found"). Fixtures only.
"""
import json

from pipeline.facts import build_fact_file, load_fields, merge_with_previous
from pipeline.fetch import write_snapshot
from pipeline.questions import build_questions
from pipeline.research import research

NOW = "2026-12-03T10:00:00Z"
FORUM = "https://forum.example/frage/1"
QUOTE = "Mit Soziale Arbeit wirst du Sozialarbeiter im Jugendamt."
ON = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["forum.example"]}},
      "independent_fields": {"forum.example": ["career_fields"]},
      "question_only_hosts": ["forum.example"],
      "publishers": {"forum.example": {"publisher": "Forum", "licence": "x"}}}
OFF = {k: v for k, v in ON.items() if k != "question_only_hosts"}     # switch-off proof


def _forum_page(tmp_path):
    return write_snapshot(tmp_path, FORUM, f"<html><body><p>{QUOTE}</p></body></html>", NOW, 2,
                          {"role": "independent"}).name


def _raw(sid):
    return {"field": "career_fields", "value": "Sozialarbeiter im Jugendamt", "quote": QUOTE,
            "source_id": sid}


def _forum_fact(sid, status="approved"):
    """A live fact pointing at a forum, e.g. saved before the rule or edited by hand."""
    return {"id": "f-forum", "field": "career_fields", "value": "Sozialarbeiter im Jugendamt",
            "quote": QUOTE, "source_id": sid, "url": FORUM, "status": status,
            "decided_by": "workbench", "programme": "x"}


# ---------------- facts file ----------------

def test_planted_forum_statement_never_enters_the_fact_file(tmp_path):
    sid = _forum_page(tmp_path)
    doc = build_fact_file("x", [_raw(sid)], load_fields(), tmp_path, ON)
    assert doc["facts"] == []
    assert any("question-only" in p for r in doc["rejected"] for p in r["problems"])
    off = build_fact_file("x", [_raw(sid)], load_fields(), tmp_path, OFF)
    assert [f["field"] for f in off["facts"]] == ["career_fields"]           # switch-off proof


def test_planted_old_decided_forum_fact_is_dropped_on_rerun(tmp_path):
    sid = _forum_page(tmp_path)
    new = {"programme": "x", "facts": [{**_forum_fact(sid), "status": "auto_accepted"}],
           "rejected": []}
    old = {"programme": "x", "facts": [_forum_fact(sid)]}
    doc = merge_with_previous(new, old, load_fields(), sources_cfg=ON, sources_dir=tmp_path)
    assert not any(f["id"] == "f-forum" for f in doc["facts"])
    off = merge_with_previous(new, old, load_fields(), sources_cfg=OFF, sources_dir=tmp_path)
    assert any(f["id"] == "f-forum" for f in off["facts"])                   # switch-off proof


# ---------------- FAQ answers ----------------

def _faq(tmp_path, cfg):
    sid = _forum_page(tmp_path)
    write_snapshot(tmp_path, "https://www.iu.de/bachelor/x/",
                   "<html><body><h2>Welche Jobs kann ich nach dem Studium machen?</h2></body></html>",
                   NOW, 1, {"programme": "x", "role": "hub"})
    doc = build_questions("x", tmp_path, {"facts": [_forum_fact(sid)]}, research=None,
                          programme_name="X", now=NOW, sources_cfg=cfg)
    return [q for q in doc["questions"] if "career_fields" in q["fields"]]


def test_planted_forum_fact_is_never_an_faq_answer(tmp_path):
    qs = _faq(tmp_path, ON)
    assert qs and all("f-forum" not in q["fact_ids"] and q["status"] == "gap" for q in qs)
    assert all("f-forum" not in g["fact_ids"] for q in qs for g in q["general"])
    off = _faq(tmp_path / "off", OFF)
    assert any("f-forum" in q["fact_ids"] for q in off)                       # switch-off proof


def test_planted_forum_fact_is_never_found_by_research(tmp_path):
    sid = _forum_page(tmp_path / "data" / "sources")
    facts = tmp_path / "data" / "facts"
    facts.mkdir(parents=True)
    (facts / "x.json").write_text(json.dumps({"programme": "x", "facts": [_forum_fact(sid)]}),
                                  encoding="utf-8")
    res = research("x", ["career_fields"], root=tmp_path, run_facts=lambda s: 0,
                   sources_cfg=ON, rules=[])
    assert res["career_fields"]["status"] != "found"
    off = research("x", ["career_fields"], root=tmp_path, run_facts=lambda s: 0,
                   sources_cfg=OFF, rules=[])
    assert off["career_fields"] == {"status": "found", "fact_ids": ["f-forum"]}  # switch-off proof


def test_planted_forum_fact_without_url_is_caught_by_its_snapshot(tmp_path):
    """The stored url is gone (hand edit): the snapshot (role "questions") still blocks it."""
    from pipeline.facts import from_question_only_source
    sid = write_snapshot(tmp_path, FORUM, f"<html><body><p>{QUOTE}</p></body></html>", NOW,
                         "questions", {"role": "questions", "for_programme": None}).name
    fact = {k: v for k, v in _forum_fact(sid).items() if k != "url"}
    assert from_question_only_source(fact, tmp_path, ON)
    assert from_question_only_source(fact, tmp_path, OFF)       # role alone is enough
    iu = write_snapshot(tmp_path, "https://www.iu.de/bachelor/x/", "<html><body><p>x</p></body></html>",
                        NOW, 1, {"programme": "x", "role": "hub"}).name
    assert not from_question_only_source({**fact, "source_id": iu}, tmp_path, ON)   # known good


def test_planted_unreadable_snapshot_fails_closed(tmp_path):
    from pipeline.facts import from_question_only_source
    d = write_snapshot(tmp_path, "https://www.iu.de/bachelor/x/", "<html><body><p>x</p></body></html>",
                       NOW, 1, {"programme": "x", "role": "hub"})
    fact = {k: v for k, v in _forum_fact(d.name).items() if k != "url"}
    assert not from_question_only_source(fact, tmp_path, ON)
    (d / "meta.json").write_text("{broken", encoding="utf-8")
    assert from_question_only_source(fact, tmp_path, ON)        # never an answer, never a crash
    (d / "meta.json").unlink()
    assert from_question_only_source(fact, tmp_path, ON)

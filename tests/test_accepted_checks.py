"""The user's "accept" on an open check is honoured by the build (Control relaying IU · 1–3,
2026-12-03): an accepted check (keyword minimum, readability) doesn't block, get more rounds or
reopen for that page, until the page's content inputs (facts, keyword map) change.

The Workbench records {who: user, action: accept, subject: check:<name>, evidence: {check,
page}}. With evidence.inputs (the fingerprint open_checks offers as accept_evidence) it counts
while the fingerprint matches; without it, it counts when it was made after the last build and
that build had the same inputs."""
import json

import pytest

from pipeline.build.accepted import accepted_checks, inputs_fingerprint
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run
from tests.test_readability_rounds import hard_output, no_weak_sections  # noqa: F401 (fixture)

PID = "testprogramm__overview"
FP = "sha256:aaa"


def accept(check, at="2026-12-03T10:00:00Z", page=PID, inputs=None, who="user", action="accept"):
    ev = {"check": check, "page": page, **({"inputs": inputs} if inputs else {})}
    return {"id": f"d_{check}_{at}", "at": at, "who": who, "action": action,
            "subject": f"check:{check}", "evidence": ev, "reason": "accepted"}


def names(decisions, **kw):
    return {a["name"] for a in accepted_checks(decisions, PID, FP, **kw)}


# ---------- which accepts count ----------

def test_an_accept_with_the_current_inputs_counts():
    assert names([accept("readability", inputs=FP)]) == {"readability"}


def test_plant_an_accept_for_other_inputs_does_not_count():
    assert names([accept("readability", inputs="sha256:old")]) == set()


def test_an_accept_without_inputs_counts_after_the_last_build_with_the_same_inputs():
    d = [accept("keyword_minimum", at="2026-12-03T10:00:00Z")]
    assert names(d, prev_inputs=FP, prev_built_at="2026-12-03T09:00:00+00:00") == {"keyword_minimum"}


def test_plant_an_accept_without_inputs_after_inputs_changed_does_not_count():
    d = [accept("keyword_minimum", at="2026-12-03T10:00:00Z")]
    assert names(d, prev_inputs="sha256:old", prev_built_at="2026-12-03T09:00:00+00:00") == set()
    assert names(d) == set()                                  # no earlier build known


def test_plant_an_accept_made_before_the_last_build_does_not_count_without_inputs():
    d = [accept("keyword_minimum", at="2026-12-03T08:00:00Z")]
    assert names(d, prev_inputs=FP, prev_built_at="2026-12-03T09:00:00+00:00") == set()


@pytest.mark.parametrize("bad", [dict(page="other__overview"), dict(who="pipeline"),
                                 dict(action="exception")])
def test_plant_other_pages_pipeline_rows_and_other_actions_do_not_count(bad):
    assert names([accept("readability", inputs=FP, **bad)]) == set()


def test_a_later_decision_on_the_same_check_replaces_the_accept():
    d = [accept("readability", inputs=FP, at="2026-12-03T10:00:00Z"),
         accept("readability", inputs=FP, at="2026-12-03T11:00:00Z", action="reopen")]
    assert names(d) == set()


def test_every_check_but_a_fact_error_can_be_accepted():
    """2026-12-07 (was: only accept_* checks): a gate like claims_cited can never be accepted
    away; any other check can, with the user's reason."""
    cfg = fx.real_build_cfg()
    assert names([accept("claims_cited", inputs=FP)], build_cfg=cfg) == set()
    assert names([accept("tone_voice", inputs=FP)], build_cfg=cfg) == {"tone_voice"}


def test_the_fingerprint_changes_with_facts_or_keywords(tmp_path):
    f, k = tmp_path / "f.json", tmp_path / "k.json"
    f.write_text("{}"), k.write_text("{}")
    a = inputs_fingerprint(f, k)
    k.write_text('{"x": 1}')
    assert inputs_fingerprint(f, k) != a
    assert inputs_fingerprint(f, tmp_path / "missing.json").startswith("sha256:")


# ---------- the build honours them ----------

def _acc(name):
    return [{"name": name, "decision_id": "d1", "reason": "accepted"}]


def test_accepted_readability_gets_no_extra_round_and_does_not_reopen(tmp_path):
    runner = FakeRunner(writer_outputs=[hard_output()])
    result = run(runner, tmp_path=tmp_path, accepted=_acc("readability"))
    assert runner.count("reviser") == 0 and result["status"] == "auto_released"
    rep = result["report"]
    assert "readability_unmet" not in rep
    assert "readability" not in {c["name"] for c in rep["open_checks"]}
    assert [a["name"] for a in rep["accepted_checks"]] == ["readability"]


def _missing_keywords_map():
    return fx.keyword_map_primary(extra=[fx.keyword_entry(w, "admission") for w in (
        "zebra quantenflug", "orbit kosmonaut", "lava tiefsee", "nebel planet", "eis vulkan",
        "komet staub")])


def test_plant_without_the_accept_the_keyword_minimum_blocks(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path, keyword_map=_missing_keywords_map())
    assert result["status"] == "exception"
    assert "keyword_minimum" in {c["name"] for c in result["report"]["open_checks"]}


def test_an_accepted_keyword_minimum_does_not_block_or_reopen(tmp_path):
    runner = FakeRunner()
    result = run(runner, tmp_path=tmp_path, keyword_map=_missing_keywords_map(),
                 accepted=_acc("keyword_minimum"))
    assert result["status"] == "auto_released" and runner.count("reviser") == 0
    rnd = result["report"]["rounds"][0]
    gate = next(g for g in rnd["gates"] if g["name"] == "keyword_minimum")
    assert gate["status"] == "fail" and gate["accepted"] is True     # still shown as it is
    assert "keyword_minimum" not in {c["name"] for c in result["report"]["open_checks"]}


def test_open_checks_offer_the_evidence_an_accept_should_record(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path, keyword_map=_missing_keywords_map(),
                 accept_inputs=FP)
    item = next(c for c in result["report"]["open_checks"] if c["name"] == "keyword_minimum")
    assert item["accept_evidence"] == {"check": "keyword_minimum", "inputs": FP}


# ---------- end to end through command.build ----------

def test_command_build_honours_an_accept_until_the_keyword_map_changes(tmp_path):
    from pipeline.build import command
    from pipeline.decisions import append_decision
    from tests.fixtures import demo_root as demo
    from tests.test_phase5_offline import EchoRunner
    root = demo.build_demo_root(tmp_path / "root", build=False)
    kw_path = root / f"data/keywords/{demo.SLUG}.json"
    km = json.loads(kw_path.read_text(encoding="utf-8"))
    km["keywords"] += [{**km["keywords"][-1], "keyword": w, "must_appear": True, "section": "cost",
                        "target": "section", "priority": "secondary"}
                       for w in ("zebra quantenflug", "orbit kosmonaut", "lava tiefsee",
                                 "nebel planet", "eis vulkan")]
    kw_path.write_text(json.dumps(km), encoding="utf-8")
    command.build(demo.SLUG, EchoRunner(), root=root)
    rep = json.loads((root / f"data/pages/{demo.SLUG}/report.json").read_text(encoding="utf-8"))
    assert rep["status"] == "exception"
    item = next(c for c in rep["open_checks"] if c["name"] == "keyword_minimum")
    append_decision(root / "data/decisions", demo.SLUG, step="seo",
                    subject="check:keyword_minimum", action="accept", who="user",
                    reason="Accept the missing keywords as skipped (the user, page view)",
                    evidence={**item["accept_evidence"], "page": f"{demo.SLUG}__overview"})
    command.build(demo.SLUG, EchoRunner(), root=root)
    rep = json.loads((root / f"data/pages/{demo.SLUG}/report.json").read_text(encoding="utf-8"))
    assert "keyword_minimum" in [a["name"] for a in rep["accepted_checks"]]
    assert "keyword_minimum" not in {c["name"] for c in rep["open_checks"]}
    km["keywords"] += [{**km["keywords"][-1], "keyword": "neues stichwort"}]   # inputs change
    kw_path.write_text(json.dumps(km), encoding="utf-8")
    command.build(demo.SLUG, EchoRunner(), root=root)
    rep = json.loads((root / f"data/pages/{demo.SLUG}/report.json").read_text(encoding="utf-8"))
    assert rep["accepted_checks"] == []
    assert "keyword_minimum" in {c["name"] for c in rep["open_checks"]}


# ---------- readability: release with a card; an accept holds until the page text changes ----------
# (the user, 2026-12-03, via Control: "Release with card")

def test_readability_below_target_after_all_rounds_is_released_with_a_card(tmp_path):
    runner = FakeRunner(writer_outputs=[hard_output()], reviser_outputs=[hard_output()])
    result = run(runner, tmp_path=tmp_path, max_rounds=2, accept_inputs=FP)
    assert result["status"] == "auto_released"
    item = next(c for c in result["report"]["open_checks"] if c["name"] == "readability")
    assert item["user_action"]["button"] == "accept_readability"
    # the card's accept is tied to this page's text, not to the facts or keywords
    assert item["accept_evidence"] == {"check": "readability",
                                       "inputs": result["report"]["page_text_fp"]}


def test_readability_accepts_are_scoped_to_the_page_text_in_config():
    assert fx.real_build_cfg()["check_fixes"]["readability"]["accept_scope"] == "page_text"


def test_a_readability_accept_for_the_previous_page_text_counts_before_the_build():
    d = [accept("readability", inputs="sha256:text1")]
    got = accepted_checks(d, PID, FP, prev_text="sha256:text1", build_cfg=fx.real_build_cfg())
    assert [(a["name"], a["scope"], a["fingerprint"]) for a in got] == \
        [("readability", "page_text", "sha256:text1")]
    assert accepted_checks(d, PID, FP, prev_text="sha256:text2",
                           build_cfg=fx.real_build_cfg()) == []


def _readability_acc(text_fp):
    return [{"name": "readability", "decision_id": "d1", "reason": "ok", "scope": "page_text",
             "fingerprint": text_fp}]


def test_an_accepted_readability_stays_closed_while_the_page_text_is_the_same(tmp_path):
    first = run(FakeRunner(writer_outputs=[hard_output()], reviser_outputs=[hard_output()]),
                tmp_path=tmp_path, max_rounds=2)
    text_fp = first["report"]["page_text_fp"]
    runner = FakeRunner(writer_outputs=[hard_output()])
    again = run(runner, tmp_path=tmp_path, max_rounds=2, accepted=_readability_acc(text_fp))
    assert runner.count("reviser") == 0                    # no rounds spent on it again
    assert again["report"]["page_text_fp"] == text_fp
    assert "readability" not in {c["name"] for c in again["report"]["open_checks"]}
    assert [a["name"] for a in again["report"]["accepted_checks"]] == ["readability"]


def test_plant_a_changed_page_text_reopens_the_readability_card(tmp_path):
    first = run(FakeRunner(writer_outputs=[hard_output()], reviser_outputs=[hard_output()]),
                tmp_path=tmp_path, max_rounds=2)
    other = hard_output()
    s = next(s for sec in other["sections"] for s in sec["sentences"] if s["type"] == "framing"
             and "Studienorganisation" not in s["text"])
    s["text"] = ("Die Rahmenbedingungen gewährleisten umfassende Flexibilität hinsichtlich "
                 "organisatorischer und inhaltlicher Studienplanungsentscheidungen.")
    again = run(FakeRunner(writer_outputs=[other]), tmp_path=tmp_path, max_rounds=2,
                accepted=_readability_acc(first["report"]["page_text_fp"]))
    assert again["report"]["page_text_fp"] != first["report"]["page_text_fp"]
    assert "readability" in {c["name"] for c in again["report"]["open_checks"]}
    assert again["report"]["accepted_checks"] == []

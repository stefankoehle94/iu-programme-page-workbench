"""Tone & voice: ONE style-guide-fit check (the user, 2026-12-02: "why is there a Du/Sie check ...
group them to like a tone etc"). Du/Sie, no pressure and plain words are rules inside it, run by
code (enforceable, as before); the judge adds a rubric (docs/style_guide.md) with evidence per
finding. A judge finding counts only with evidence that is on the page. The checks are grouped
into a few categories with plain names (config/build.yaml check_groups)."""
import json

import pytest
import yaml

from pipeline.build import agents
from pipeline.build.gates import check_tone_voice, run_gates
from pipeline.checks.text import load_rules, status
from tests.planted_errors.build import fixtures as fx

ROOT = fx.ROOT
RULES = load_rules()
GLOSSARY = {"preferred": [], "forbidden": [{"term": "Credit Points", "use_instead": "ECTS-Punkte"}]}


def html(*sentences):
    body = "".join(f"<p>{s}</p>" for s in sentences)
    return f"<html><head><title>Testprogramm studieren</title></head><body>{body}</body></html>"


GOOD = html("Du kannst jederzeit starten.", "Dein Studium passt zu Deinem Alltag.")


def judge(*findings):
    return {"sentences": [], "coverage": [], "tone": list(findings)}


def rule(result, name):
    return next(r for r in result.input["rules"] if r["rule"] == name)


def test_a_clean_page_passes_and_every_rule_ran():
    r = check_tone_voice(GOOD, RULES, GLOSSARY, judge())
    assert status(r) == "pass", r.issues
    assert [x["rule"] for x in r.input["rules"]] == ["du", "no_pressure", "plain_words", "style_fit"]
    assert all(x["status"] == "pass" for x in r.input["rules"])


@pytest.mark.parametrize("text,name", [
    ("Du kannst starten, wenn Sie Abitur haben.", "du"),
    ("Melde Dich nur heute an.", "no_pressure"),
    ("Hier siehst Du, wie viele Credit Points zählen.", "plain_words")])
def test_plant_each_code_rule_fails_tone_voice_with_evidence(text, name):
    r = check_tone_voice(html(text), RULES, GLOSSARY, judge())
    assert status(r) == "fail" and rule(r, name)["status"] == "fail"
    finding = next(f for f in r.input["findings"] if f["rule"] == name)
    assert finding["source"] == "code" and finding["evidence"]
    assert finding["evidence"] in text or finding["evidence"].lower() in text.lower()


def test_plant_a_judge_finding_with_evidence_fails():
    r = check_tone_voice(GOOD, RULES, GLOSSARY, judge(
        {"rule": "plain_words", "id": "s2", "evidence": "passt zu Deinem Alltag",
         "fix": "Sag konkret, wie."}))
    assert status(r) == "fail"
    f = next(f for f in r.input["findings"] if f["source"] == "judge")
    assert f["evidence"] == "passt zu Deinem Alltag" and f["fix"]


def test_a_judge_finding_whose_evidence_is_not_on_the_page_is_dropped():
    r = check_tone_voice(GOOD, RULES, GLOSSARY, judge(
        {"rule": "no_pressure", "id": "s1", "evidence": "Jetzt sofort bewerben!", "fix": "x"}))
    assert status(r) == "pass"
    assert r.input["dropped"] and "not on the page" in r.input["dropped"][0]["why"]


def test_a_judge_finding_with_an_unknown_rule_is_dropped():
    r = check_tone_voice(GOOD, RULES, GLOSSARY, judge(
        {"rule": "vibes", "id": "s1", "evidence": "Du kannst jederzeit starten.", "fix": "x"}))
    assert status(r) == "pass" and r.input["dropped"]


def test_no_judge_answer_means_the_style_rubric_did_not_run_but_code_rules_still_enforce():
    r = check_tone_voice(html("Du kannst starten, wenn Sie Abitur haben."), RULES, GLOSSARY, None)
    assert rule(r, "style_fit")["status"] == "not_run"
    assert status(r) == "fail"                        # the Sie still fails the page
    clean = check_tone_voice(GOOD, RULES, GLOSSARY, None)
    assert status(clean) == "not_run"                 # never a silent pass


def test_no_text_is_not_run():
    r = check_tone_voice("<html><body></body></html>", RULES, GLOSSARY, judge())
    assert status(r) == "not_run"


# ---------- wiring ----------

def _gate_names():
    from pipeline.build.render import render
    page = fx.good_page()
    return [g.name for g in run_gates(page, render(page, fx.facts_by_id(), {}), fx.facts_by_id(),
                                      fx.ALLOWED, {}, fx.SOURCES_CFG, judge=judge(),
                                      glossary=GLOSSARY, build_cfg=fx.real_build_cfg())]


def test_du_no_pressure_and_glossary_are_no_separate_checks_any_more():
    names = _gate_names()
    assert "tone_voice" in names
    assert not {"du", "no_pressure", "glossary"} & set(names)
    req = fx.real_build_cfg()["required_checks"]
    assert "tone_voice" in req and not {"du", "no_pressure", "glossary"} & set(req)


def test_the_judge_must_answer_the_tone_rubric():
    assert "tone" in agents.JUDGE_SCHEMA["required"]
    text = (ROOT / "prompts/judge.md").read_text(encoding="utf-8")
    assert "tone" in text and "evidence" in text and "style_guide" in text


def test_the_rubric_lives_in_config():
    tv = fx.real_build_cfg()["tone_voice"]
    assert set(tv["judge_rules"]) >= {"du", "no_pressure", "plain_words", "jargon"}


# ---------- groups ----------

def groups():
    return fx.real_build_cfg()["check_groups"]


def test_checks_are_grouped_into_a_few_plainly_named_categories():
    labels = [g["label"] for g in groups()]
    assert labels == ["Facts & trust", "Tone & voice", "Readability", "SEO & keywords",
                      "Structure & next step", "Performance"]


def test_every_check_belongs_to_exactly_one_group():
    """Groups list catalogue checks since 2026-12-03; each code check is a member of one."""
    cat = fx.real_build_cfg()["checks"]
    members = [m for g in groups() for c in g["checks"] for m in cat[c]["members"]]
    assert len(members) == len(set(members))
    must = set(_gate_names()) | {"top_facts", "keyword_fit", "readability", "seo", "lighthouse"}
    assert must <= set(members), must - set(members)


def test_plant_an_ungrouped_check_is_found():
    from pipeline.build.loop import group_checks
    out = group_checks([{"name": "brand_new_check", "status": "pass"}], groups())
    assert out[-1]["key"] == "ungrouped" and out[-1]["checks"][0]["name"] == "brand_new_check"


def test_group_status_is_the_worst_member():
    from pipeline.build.loop import group_checks
    rows = [{"name": "claims_cited", "status": "pass"}, {"name": "numbers_in_facts", "status": "fail"},
            {"name": "tone_voice", "status": "not_run"}, {"name": "one_primary_cta", "status": "pass"}]
    by = {g["key"]: g["status"] for g in group_checks(rows, groups())}
    assert by["facts_trust"] == "fail" and by["tone_voice"] == "not_run"
    assert by["structure"] == "pass"


def test_every_round_reports_its_groups(tmp_path):
    from tests.test_build_loop import FakeRunner, run
    rnd = run(FakeRunner(), tmp_path=tmp_path)["report"]["rounds"][0]
    assert [g["label"] for g in rnd["groups"]][:2] == ["Facts & trust", "Tone & voice"]
    tone = next(g for g in rnd["groups"] if g["key"] == "tone_voice")
    # hook_framing: overview basics; C5, C6, C7, C9: guideline update (2026-12-04)
    assert [c["name"] for c in tone["checks"]] == ["tone_voice", "hook_framing", "hard_fact_first",
                                                   "fact_density", "vague_filler", "tradeoff_numbers"]


# ---------- review fixes: evidence matching ----------

def test_plant_short_evidence_inside_a_longer_word_is_dropped():
    page = html("Du lernst in sieben Semestern.")
    r = check_tone_voice(page, RULES, GLOSSARY, judge(
        {"rule": "du", "id": "s1", "evidence": "Sie", "fix": "x"}))
    assert status(r) == "pass" and r.input["dropped"]


def test_curly_quotes_and_entities_still_match_the_evidence():
    page = html("Das ist &bdquo;praxisnah&ldquo; und ganzheitlich&hellip;")
    r = check_tone_voice(page, RULES, GLOSSARY, judge(
        {"rule": "jargon", "id": "s1", "evidence": '"praxisnah" und ganzheitlich...', "fix": "x"}))
    assert status(r) == "fail", r.input["dropped"]


def test_dropped_judge_findings_are_visible_as_warnings():
    r = check_tone_voice(GOOD, RULES, GLOSSARY, judge(
        {"rule": "jargon", "id": "s1", "evidence": "Synergien heben", "fix": "x"}))
    assert any("dropped" in w for w in r.warnings)


def test_code_evidence_is_the_phrase_named_in_its_issue():
    r = check_tone_voice(html("Melde Dich nur heute an, solange der Vorrat reicht."), RULES,
                         GLOSSARY, judge())
    for f in r.input["findings"]:
        assert f["evidence"].lower() in f["issue"].lower(), f

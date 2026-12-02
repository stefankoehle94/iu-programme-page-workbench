"""iu_framing gate: a career role is said as what IU's study focus describes, never as a promise
(the user chose "Allow, clearly framed" for career roles, 2026-12-02). Tests first; the gate,
the config block and the prompt text do not exist yet. Offline.

Pinned contracts (document for the coder):
 * gates.check_iu_framing(page, facts_by_id, cfg) -> CheckResult name "iu_framing", kind "gate".
   cfg = config/build.yaml `iu_framing`:
     fields: [career_roles]
     require_any: [laut Studienschwerpunkt, nennt die IU, beschreibt die IU, Typische Tätigkeiten laut]
     forbid: [Du wirst, garantiert, sicher, Jobgarantie]
 * not_run (issues[0] starts "not run:") when cfg is missing or no sentence cites a fact of a listed
   field. Any fact authority counts (iu or external). A fact sentence (type "fact") citing such a
   fact must contain one require_any phrase and no forbid phrase (case-insensitive, matched from a
   word start, like external_framing), else the gate fails with an issue naming the sentence id.
   Sentences that cite other fields are not checked.
 * run_gates(...) returns the gate (cfg from build_cfg["iu_framing"]); it is NOT in
   required_checks, a failure still blocks. tests/planted_errors/build/fixtures.py
   NOT_APPLICABLE_OK gains "iu_framing" (changed with this file).
 * prompts/writer.md and prompts/judge.md mention career_roles and "laut Studienschwerpunkt".
Plants: tests/planted_errors/iu_framing/*.py (first line '# PLANTS: ... Must ...').
"""
import copy
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build.gates import run_gates, status
from tests.planted_errors.build import fixtures as fx

ROOT = fx.ROOT
PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "iu_framing"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
ROLE_ID = "f_roles"
GOOD = "Typische Tätigkeiten laut Studienschwerpunkt: Psychologische Fachkraft in der Jugendhilfe."

IU_FRAMING_CFG = {
    "fields": ["career_roles"],
    "require_any": ["laut Studienschwerpunkt", "nennt die IU", "beschreibt die IU",
                    "Typische Tätigkeiten laut"],
    "forbid": ["Du wirst", "garantiert", "sicher", "Jobgarantie"],
}


def cfg(**override):
    c = copy.deepcopy(IU_FRAMING_CFG)
    c.update(override)
    return c


def role_fact(authority="iu", field="career_roles", fid=ROLE_ID):
    f = fx._fact(fid, field, "Psychologische Fachkraft in der Jugendhilfe",
                 "Der Studienschwerpunkt nennt die Rolle Psychologische Fachkraft in der Jugendhilfe.",
                 "approved")
    f["authority"] = authority
    return f


def facts(**kw):
    out = fx.facts_by_id()
    out[ROLE_ID] = role_fact(**kw)
    return out


def role_page(text, fact_ids=(ROLE_ID,)):
    return fx.edit_sentence(fx.good_page(), "s6", text=text, fact_ids=list(fact_ids), type="fact")


def gate(page, facts_=None, config="default"):
    from pipeline.build.gates import check_iu_framing
    return check_iu_framing(page, facts_ if facts_ is not None else facts(),
                            cfg() if config == "default" else config)


def load(path):
    return runpy.run_path(str(path))


# ---------- plants ----------

def test_plant_files_exist_and_say_what_they_plant():
    assert len(PLANTS) >= 5
    for p in PLANTS:
        lines = p.read_text(encoding="utf-8").splitlines()
        assert lines[0].startswith("# PLANTS:") and "Must" in " ".join(lines[:2]), p.name


@pytest.mark.parametrize("plant", PLANTS, ids=lambda p: p.stem)
@pytest.mark.parametrize("authority", ["iu", "external", None])
def test_planted_career_role_errors_fail_the_gate(plant, authority):
    r = gate(role_page(load(plant)["TEXT"]), facts(authority=authority))
    assert r.name == "iu_framing" and r.kind == "gate"
    assert status(r) == "fail" and r.passed is False
    assert r.issues and any("s6" in i for i in r.issues), r.issues


# ---------- known good ----------

def test_known_good_framed_sentence_passes():
    r = gate(role_page(GOOD))
    assert r.name == "iu_framing" and r.kind == "gate"
    assert status(r) == "pass" and r.passed is True and not r.issues


@pytest.mark.parametrize("text", [
    "Die IU nennt die Rolle Psychologische Fachkraft in der Jugendhilfe.",
    "Die IU beschreibt die Rolle Psychologische Fachkraft in der Jugendhilfe.",
    "Laut Studienschwerpunkt sind Rollen wie Psychologische Fachkraft in der Jugendhilfe möglich.",
    "TYPISCHE TÄTIGKEITEN LAUT Studienschwerpunkt: Psychologische Fachkraft in der Jugendhilfe.",
])
def test_each_require_phrase_alone_passes_case_insensitive(text):
    assert status(gate(role_page(text))) == "pass"


@pytest.mark.parametrize("authority", ["iu", "external", None])
def test_any_authority_is_checked_and_passes_when_framed(authority):
    assert status(gate(role_page(GOOD), facts(authority=authority))) == "pass"


def test_one_bad_sentence_next_to_a_good_one_fails_and_names_only_the_bad_one():
    page = role_page(GOOD)
    page = fx.edit_sentence(page, "s7", text="Du arbeitest als Beraterin.", type="fact",
                            fact_ids=[ROLE_ID])
    r = gate(page)
    assert status(r) == "fail"
    assert any("s7" in i for i in r.issues) and not any("s6" in i for i in r.issues)


# ---------- not run, never a pass ----------

def test_good_page_without_a_career_roles_sentence_is_not_run():
    r = gate(fx.good_page())
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run:")


def test_no_config_is_not_run():
    r = gate(role_page(GOOD), config=None)
    assert status(r) == "not_run" and r.issues[0].startswith("not run:")


def test_other_fields_are_not_checked():
    # f_career is career_fields (external_framing's field, not this gate's)
    page = fx.edit_sentence(fx.good_page(), "s6", text="Du arbeitest in sozialen Einrichtungen.")
    assert status(gate(page)) == "not_run"


def test_a_career_roles_fact_cited_by_a_framing_sentence_is_not_checked():
    page = role_page("Du arbeitest als Beraterin.")
    page = fx.edit_sentence(page, "s6", type="framing", fact_ids=[])
    assert status(gate(page)) == "not_run"


def test_the_listed_fields_come_from_the_config():
    # s7 of the fixture page cites f_career (career_fields): made framing here so only the
    # career_roles sentence s6 is left, which a career_fields config must not check
    page = fx.edit_sentence(role_page("Du arbeitest als Beraterin."), "s7", type="framing", fact_ids=[])
    r = gate(page, config=cfg(fields=["career_fields"]))
    assert status(r) == "not_run"
    f = facts()
    f[ROLE_ID]["field"] = "career_fields"
    assert status(gate(role_page("Du arbeitest als Beraterin."), f, cfg(fields=["career_fields"]))
                  ) == "fail"


def test_matching_starts_at_a_word_start():
    # "Applaut Studienschwerpunkt" contains "laut Studienschwerpunkt" only mid-word
    r = gate(role_page("Applaut Studienschwerpunkt: Psychologische Fachkraft."))
    assert status(r) == "fail"


# ---------- run_gates and the real config ----------

def _gates(page, facts_, tmp_path, with_cfg=True):
    c = fx.gate_cfg()
    c["build_cfg"] = copy.deepcopy(c["build_cfg"])
    c["build_cfg"].pop("iu_framing", None)
    if with_cfg:
        c["build_cfg"]["iu_framing"] = cfg()
    html = __import__("pipeline.build.render", fromlist=["render"]).render(
        page, build_cfg=c["build_cfg"])
    res = run_gates(page, html, facts_, fx.ALLOWED, fx.make_sources(tmp_path), fx.SOURCES_CFG,
                    **c, judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                    keyword_map=fx.keyword_map_primary())
    return {g.name: g for g in res}


def test_run_gates_has_the_gate_good_passes_plant_fails(tmp_path):
    assert status(_gates(role_page(GOOD), facts(), tmp_path)["iu_framing"]) == "pass"
    bad = load(PLANTS[0])["TEXT"]
    assert status(_gates(role_page(bad), facts(), tmp_path)["iu_framing"]) == "fail"


def test_run_gates_without_a_career_roles_sentence_is_not_run(tmp_path):
    assert status(_gates(fx.good_page(), fx.facts_by_id(), tmp_path)["iu_framing"]) == "not_run"


def test_run_gates_without_config_is_not_run(tmp_path):
    res = _gates(role_page(GOOD), facts(), tmp_path, with_cfg=False)
    assert status(res["iu_framing"]) == "not_run"


def test_real_config_has_the_iu_framing_block():
    real = yaml.safe_load((ROOT / "config/build.yaml").read_text(encoding="utf-8"))
    assert real["iu_framing"] == IU_FRAMING_CFG


def test_iu_framing_is_not_required_but_not_run_is_ok_for_good_pages():
    real = yaml.safe_load((ROOT / "config/build.yaml").read_text(encoding="utf-8"))
    assert "iu_framing" not in real["required_checks"]
    assert "iu_framing" in fx.NOT_APPLICABLE_OK


# ---------- prompts ----------

@pytest.mark.parametrize("name", ["writer", "judge"])
def test_prompts_explain_career_roles_and_the_framing(name):
    text = (ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8")
    assert "career_roles" in text and "laut Studienschwerpunkt" in text

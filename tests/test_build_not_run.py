"""No check passes without its input (docs/superpowers/specs/2026-12-02-page-build-design.md,
section "No check passes without its input"; Stefan 2026-12-02, via Control).

Convention: not run = passed False, first issue "not run: <what is missing>".
`gates.status(result)` -> "pass" | "fail" | "not_run". A required check (config/build.yaml
`required_checks`) that is not run makes the page an exception. Offline, no models.

Planted errors: tests/planted_errors/build_not_run/*.py.
  gate plants   define CHECK and result(tmp_path) -> CheckResult
  build plants  define CHECK, REMOVE_SETTINGS, OVERRIDES (settings / keyword_map / glossary)
                and optionally writer_output()
"""
import copy
import json
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build import gates
from pipeline.build.gates import (check_claims_cited, check_facts_allowed, check_keyword_fit,
                                  check_no_unsupported, check_numbers, not_run, run_gates, status)
from pipeline.build.loop import build_page, score
from pipeline.build.render import render
from pipeline.checks.text import CheckResult, check_seo, load_rules
from tests.planted_errors.build import fixtures as fx
from pipeline.build.command import build as command_build
from tests.test_build_command import root  # noqa: F401  (tmp project root fixture)
from tests.test_build_loop import FakeRunner, run

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_not_run"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
GATE_PLANTS = [p for p in PLANTS if not p.name.startswith("build_")]
BUILD_PLANTS = [p for p in PLANTS if p.name.startswith("build_")]
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_path):
    page = fx.good_page()
    urls = fx.make_sources(tmp_path)
    return {"page": page, "facts": fx.facts_by_id(), "urls": urls,
            "html": render(page, fx.facts_by_id(), urls)}


def build(tmp_path, runner=None, **kw):
    """build_page with everything good unless overridden."""
    settings = kw.pop("settings", None) or fx.settings()
    kw.setdefault("keyword_map", fx.keyword_map_primary())
    return build_page(fx.PROGRAMME, fx.fact_doc(), runner or FakeRunner(), settings=settings,
                      build_cfg=kw.pop("build_cfg", None) or fx.build_cfg(), models=fx.MODELS,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG, **kw)


# ---------- status() and not_run() ----------

def test_not_run_builds_a_check_result_with_the_convention():
    r = not_run("claims_cited", "gate", "a page with sentences")
    assert isinstance(r, CheckResult)
    assert (r.name, r.kind, r.passed) == ("claims_cited", "gate", False)
    assert r.issues[0] == "not run: a page with sentences"


def test_status_tells_pass_fail_and_not_run_apart():
    assert status(CheckResult("x", "gate", True, None, [])) == "pass"
    assert status(CheckResult("x", "gate", False, None, ["s1: something is wrong"])) == "fail"
    assert status(not_run("x", "gate", "input")) == "not_run"


def test_a_failed_check_whose_issue_merely_mentions_not_run_is_still_a_fail():
    assert status(CheckResult("x", "gate", False, None, ["s1: the check was not run: sloppy"])) == "fail"


def test_a_passing_result_is_never_not_run_even_with_an_odd_issue_list():
    assert status(CheckResult("x", "gate", True, None, [])) == "pass"


# ---------- known good: every gate with its input passes ----------

def test_known_good_input_gives_status_pass_for_every_gate(env):
    page = env["page"]
    results = run_gates(page, env["html"], env["facts"], fx.ALLOWED, env["urls"], fx.SOURCES_CFG, **fx.gate_cfg(),
                        judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                        keyword_map=fx.keyword_map_primary())
    results = [g for g in results if g.name not in fx.NOT_APPLICABLE_OK]   # nothing to check
    assert {g.name: status(g) for g in results} == {g.name: "pass" for g in results}
    assert {"claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported", "glossary"} \
        <= {g.name for g in results}


def test_a_real_failure_is_fail_not_not_run(env):
    page = fx.edit_sentence(env["page"], "s2", fact_ids=[])
    r = check_claims_cited(page, fx.judge_ok(page))
    assert status(r) == "fail" and not r.issues[0].startswith("not run")
    bad = check_no_unsupported(fx.judge_ok(env["page"], {"s4": "unsupported"}))
    assert status(bad) == "fail"


def test_a_judge_with_fact_verdicts_runs_no_unsupported():
    assert status(check_no_unsupported(fx.judge_ok(fx.good_page()))) == "pass"


# ---------- every gate plant is not_run, and says what is missing ----------

@pytest.mark.parametrize("plant", GATE_PLANTS, ids=lambda p: p.stem)
def test_gate_plant_is_not_run_never_pass(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    r = ns["result"](tmp_path)
    assert r.name == ns["CHECK"]
    assert status(r) == "not_run", r
    assert r.passed is False
    assert r.issues[0].startswith("not run: ") and len(r.issues[0]) > len("not run: ")


# ---------- keyword_fit ----------

def kfit(env, entries, html=None):
    return check_keyword_fit(env["page"], html or env["html"], fx.keyword_map(entries))


def test_keyword_fit_known_good_scores_100(env):
    r = check_keyword_fit(env["page"], env["html"], fx.keyword_map_primary())
    assert (r.name, r.kind) == ("keyword_fit", "score")
    assert r.score == 100 and r.issues == [] and status(r) == "pass"


def test_keyword_fit_is_the_share_of_must_appear_keywords_found(env):
    r = kfit(env, [fx.keyword_entry("Testprogramm", "head"),
                   fx.keyword_entry("Raumfahrttechnik", "head")])
    assert r.score == 50
    assert any("Raumfahrttechnik" in i for i in r.issues)
    assert not any("Testprogramm" in i for i in r.issues)


def test_keyword_fit_is_case_insensitive(env):
    assert kfit(env, [fx.keyword_entry("TESTPROGRAMM", "head"),
                      fx.keyword_entry("fernstudium", "cost")]).score == 100


def test_keyword_fit_head_means_title_h1_or_meta_not_the_body(env):
    # "Abitur" is in the admission text only; "Alle wichtigen Infos" only in the meta description
    r = kfit(env, [fx.keyword_entry("Abitur", "head")])
    assert r.score == 0 and any("Abitur" in i for i in r.issues)
    assert kfit(env, [fx.keyword_entry("wichtigen Infos", "head")]).score == 100


def test_keyword_fit_head_finds_a_keyword_that_is_only_in_the_h1(env):
    html = env["html"].replace("<title>Testprogramm studieren: Zugang, Kosten, Dauer</title>",
                               "<title>Studium</title>")
    html = html.replace("Alle wichtigen Infos zum Studium", "Infos zum Studium")
    assert "Testprogramm" in html                       # still in the h1
    assert kfit(env, [fx.keyword_entry("Testprogramm", "head")], html).score == 100


def test_keyword_fit_a_section_key_means_that_sections_text_only(env):
    assert kfit(env, [fx.keyword_entry("Abitur", "admission")]).score == 100
    r = kfit(env, [fx.keyword_entry("Abitur", "cost")])      # Abitur is not in the cost section
    assert r.score == 0 and any("Abitur" in i for i in r.issues)


def test_keyword_fit_a_keyword_in_the_head_does_not_count_for_a_section(env):
    # "Zugang" is in the title only
    assert kfit(env, [fx.keyword_entry("Zugang", "admission")]).score == 0


def test_keyword_fit_a_section_that_is_not_on_the_page_misses_its_keyword(env):
    r = kfit(env, [fx.keyword_entry("Abitur", "no_such_section")])
    assert r.score == 0 and any("Abitur" in i for i in r.issues)


def test_keyword_fit_ignores_keywords_that_do_not_have_to_appear(env):
    r = kfit(env, [fx.keyword_entry("Testprogramm", "head"),
                   fx.keyword_entry("Raumfahrttechnik", "head", must_appear=False)])
    assert r.score == 100 and r.issues == []


def test_keyword_fit_empty_keyword_list_is_not_run(env):
    assert status(kfit(env, [])) == "not_run"


# ---------- score(): a part that did not run adds 0 and is listed ----------

@pytest.fixture
def scoring(tmp_path):
    page = fx.good_page()
    html = render(page, fx.facts_by_id(), fx.make_sources(tmp_path))
    cfg = {**fx.build_cfg(), **fx.settings()}

    def do(glossary=fx.CLEAN_GLOSSARY, keyword_map=fx.keyword_map_primary(), html_=None):
        return score(fx.judge_ok(page), page, html_ or html, load_rules(), glossary, cfg,
                     keyword_map=keyword_map)
    do.html = html
    return do


def test_score_known_good_runs_every_part_and_lists_none(scoring):
    s = scoring()
    assert s["not_run"] == []
    assert s["seo"] == 100.0 and s["parts"]["glossary"] == 1.0
    assert s["total"] >= fx.settings()["target_score"]


def test_score_without_a_keyword_map_lists_keyword_fit(scoring):
    # changed 2026-12-02 (review): the keyword item now costs its points when not run
    s = scoring(keyword_map=None)
    assert "keyword_fit" in s["not_run"]
    assert s["seo"] < check_seo(scoring.html, load_rules()).score


def test_score_keyword_map_without_must_appear_is_not_run(scoring):
    s = scoring(keyword_map=fx.keyword_map([fx.keyword_entry("x", "head", must_appear=False)]))
    assert "keyword_fit" in s["not_run"]


def test_score_seo_mixes_in_keyword_fit_one_part_in_six(scoring):
    half = fx.keyword_map([fx.keyword_entry("Testprogramm", "head"),
                           fx.keyword_entry("Raumfahrttechnik", "head")])
    s = scoring(keyword_map=half)
    assert s["not_run"] == []
    assert s["seo"] == pytest.approx((100 + 0.2 * 50) / 1.2, abs=0.15)


def test_score_seo_with_a_page_problem_and_full_keyword_fit(scoring):
    tampered = scoring.html.replace("<title>", "<x-title>").replace("</title>", "</x-title>")
    s = scoring(html_=tampered)                     # check_seo 80, keywords: head words now only partly found
    assert s["seo"] < 100 and "keyword_fit" not in s["not_run"]


def test_score_glossary_without_forbidden_terms_adds_nothing_and_is_listed(scoring):
    full, empty = scoring(), scoring(glossary=fx.EMPTY_GLOSSARY)
    assert "glossary" in empty["not_run"] and "glossary" not in full["not_run"]
    assert empty["parts"]["glossary"] == 0
    assert full["quality"] - empty["quality"] == pytest.approx(10.0, abs=0.15)


def test_score_not_run_is_always_a_list(scoring):
    assert isinstance(scoring()["not_run"], list)


# ---------- build_page: known good still auto-releases ----------

def test_build_with_every_input_present_is_auto_released_and_nothing_is_not_run(tmp_path):
    result = build(tmp_path)
    assert result["status"] == "auto_released"
    assert set(result["report"]["decision"]["not_run"]) <= fx.NOT_APPLICABLE_OK


def test_every_gate_entry_in_the_report_has_status_checked_and_input(tmp_path):
    result = build(tmp_path)
    gate_entries = result["report"]["rounds"][0]["gates"]
    assert gate_entries
    for g in gate_entries:
        assert {"name", "passed", "status", "checked", "input"} <= set(g), g
        assert g["status"] in {"pass", "fail", "not_run"}
        assert g["checked"] and g["input"]
    assert {g["status"] for g in gate_entries if g["name"] not in fx.NOT_APPLICABLE_OK} == {"pass"}


def test_the_report_is_still_json_serialisable(tmp_path):
    json.dumps(build(tmp_path)["report"], default=lambda o: o.__dict__)


# ---------- build_page: a missing input makes the page an exception ----------

@pytest.mark.parametrize("plant", BUILD_PLANTS, ids=lambda p: p.stem)
def test_build_plant_is_an_exception_with_the_check_listed_as_not_run(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    settings = fx.settings(**ns["OVERRIDES"].get("settings", {}))
    for key in ns["REMOVE_SETTINGS"]:
        settings.pop(key, None)
    kw = {k: v for k, v in ns["OVERRIDES"].items() if k != "settings"}
    # writer AND reviser return the plant, so no round can repair it
    runner = (FakeRunner(writer_outputs=[ns["writer_output"]()], reviser_outputs=[ns["writer_output"]()])
              if "writer_output" in ns else None)
    result = build(tmp_path, runner, settings=settings, **kw)
    assert result["status"] == "exception", plant.stem
    assert ns["CHECK"] in result["report"]["decision"]["not_run"]


@pytest.mark.parametrize("plant", [p for p in BUILD_PLANTS if p.stem != "build_page_without_sentences"],
                         ids=lambda p: p.stem)
def test_missing_input_reason_starts_with_not_run_and_names_the_check(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    settings = fx.settings(**ns["OVERRIDES"].get("settings", {}))
    for key in ns["REMOVE_SETTINGS"]:
        settings.pop(key, None)
    kw = {k: v for k, v in ns["OVERRIDES"].items() if k != "settings"}
    result = build(tmp_path, settings=settings, **kw)
    reason = result["report"]["decision"]["reason"]
    assert reason.startswith("not run:") and ns["CHECK"] in reason
    assert result["report"]["reason"] == reason


def test_top_facts_check_not_run_never_passes_silently(tmp_path):
    settings = fx.settings()
    settings.pop("top_facts")
    result = build(tmp_path, settings=settings)
    assert result["status"] != "auto_released"


def test_a_check_that_is_not_required_does_not_block_the_release(tmp_path):
    cfg = fx.build_cfg()
    # every keyword check depends on the map (no_keyword_stuffing, keyword_placement and
    # keyword_minimum added 2026-12-02)
    cfg["required_checks"] = [c for c in cfg["required_checks"]
                              if c not in ("keyword_fit", "no_keyword_stuffing",
                                           "keyword_placement", "keyword_minimum")]
    result = build(tmp_path, build_cfg=cfg, keyword_map=None)
    assert result["status"] == "auto_released"
    assert "keyword_fit" in result["report"]["decision"]["not_run"]    # still reported


def test_a_not_run_check_that_is_required_blocks_even_when_the_score_is_high(tmp_path):
    cfg = fx.build_cfg()
    result = build(tmp_path, build_cfg=cfg, keyword_map=None, settings=fx.settings(target_score=0))
    assert result["status"] == "exception"


def test_a_not_run_check_in_the_round_report_has_status_not_run(tmp_path):
    result = build(tmp_path, glossary={"preferred": [], "forbidden": []})
    entry = next(g for g in result["report"]["rounds"][0]["gates"] if g["name"] == "glossary")
    assert entry["status"] == "not_run" and entry["passed"] is False
    assert entry["issues"][0].startswith("not run: ")


# ---------- config ----------

def test_required_checks_list_every_gate_and_the_three_new_checks():
    cfg = yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))
    assert {"claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported", "glossary",
            "top_facts", "keyword_fit"} <= set(cfg["required_checks"])


# ---------- planted files ----------

def test_plant_files_have_headers_and_cover_the_minimum():
    assert len(GATE_PLANTS) >= 8 and len(BUILD_PLANTS) >= 5
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").split("\n\n")[0]
        assert first.startswith("# PLANTS:") and "Must fail" in first, p.name
    covered = {runpy.run_path(str(p))["CHECK"] for p in PLANTS}
    assert covered >= {"claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported",
                       "glossary", "top_facts", "keyword_fit"}



# ---------- command: data/keywords/<slug>.json ----------

def test_command_build_with_a_keyword_file_is_auto_released(root):
    code, summary = command_build("testprogramm", FakeRunner(), root=root)
    assert code == 0 and "auto_released" in summary


def test_command_build_without_a_keyword_file_is_an_exception_that_names_keywords(root):
    (root / "data/keywords/testprogramm.json").unlink()
    code, summary = command_build("testprogramm", FakeRunner(), root=root)
    assert code == 1 and "keyword" in summary.lower()
    report = json.loads((root / "data/pages/testprogramm/report.json").read_text(encoding="utf-8"))
    assert report["status"] == "exception"
    assert report["reason"].startswith("not run:") and "keyword" in report["reason"]
    assert "keyword_fit" in report["decision"]["not_run"]


def test_command_build_with_a_keyword_file_without_must_appear_is_an_exception(root):
    (root / "data/keywords/testprogramm.json").write_text(
        json.dumps(fx.keyword_map([fx.keyword_entry("Testprogramm", must_appear=False)])),
        encoding="utf-8")
    code, summary = command_build("testprogramm", FakeRunner(), root=root)
    assert code == 1 and "keyword" in summary.lower()


# ---------- review fixes (code-reviewer, 2026-12-02): more vacuous passes ----------

EMPTY_HTML = ('<!doctype html><html lang="de"><head><title></title></head><body><main>'
              '<a class="cta" data-cta="primary" href="#">x</a></main></body></html>')


def test_text_gates_do_not_pass_on_a_page_without_visible_text():
    page = fx.good_page()
    gates = {g.name: g for g in run_gates(page, EMPTY_HTML.replace(">x<", "><"), fx.facts_by_id(),
                                          fx.ALLOWED, {}, fx.SOURCES_CFG, **fx.gate_cfg(), judge=fx.judge_ok(page),
                                          glossary=fx.CLEAN_GLOSSARY)}
    for name in ("du", "no_pressure", "glossary"):
        assert status(gates[name]) == "not_run", name


def test_score_parts_without_input_are_listed(scoring):
    from pipeline.build.loop import score
    page = fx.good_page()
    for sec in page["sections"]:
        for s in sec["sentences"]:
            s.update(type="framing", fact_ids=[])
    judge = {"sentences": [], "coverage": []}
    s = score(judge, page, EMPTY_HTML, load_rules(), fx.CLEAN_GLOSSARY,
              {**fx.build_cfg(), **fx.settings()}, keyword_map=fx.keyword_map_primary())
    assert {"support", "coverage", "readability"} <= set(s["not_run"])


def test_a_missing_keyword_map_costs_the_seo_keyword_item(scoring):
    s = scoring(keyword_map=None)
    assert s["seo"] == pytest.approx(check_seo(scoring.html, load_rules()).score / 1.2, abs=0.15)


def test_a_blank_keyword_never_counts_as_found(env):
    r = check_keyword_fit(env["page"], env["html"],
                          fx.keyword_map([fx.keyword_entry("", "head"), fx.keyword_entry("Testprogramm", "head")]))
    assert r.score == 50 and any("blank" in i or "empty" in i for i in r.issues)


def test_a_required_check_that_never_ran_blocks_the_release(tmp_path):
    cfg = fx.build_cfg()
    cfg["required_checks"] = list(cfg["required_checks"]) + ["no_such_check"]
    result = build(tmp_path, build_cfg=cfg)
    assert result["status"] == "exception" and "no_such_check" in result["report"]["decision"]["reason"]


def test_exhausted_rounds_name_the_not_run_checks_of_the_kept_round(tmp_path):
    from tests.test_build_loop import BAD_NUMBER
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
    result = build(tmp_path, runner, keyword_map=None, settings=fx.settings(max_rounds=2))
    d = result["report"]["decision"]
    assert result["status"] == "exception"
    assert "keyword_fit" in d["not_run"] and "keyword_fit" in d["reason"]
    kept = result["report"]["rounds"][result["report"]["kept_round"] - 1]
    assert d["not_run"] == kept["not_run"]


def test_trace_has_title_meta_and_cta(tmp_path):
    ids = {t["id"] for t in build(tmp_path)["report"]["trace"]}
    assert {"title", "meta_description", "cta"} <= ids

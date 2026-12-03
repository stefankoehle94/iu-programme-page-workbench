"""Keyword variants + keyword minimum (docs/superpowers/specs/2026-12-02-page-build-design.md,
last section). Offline, no models. Tests first: the code is written after these.

Contracts assumed where the spec leaves room (see the report that came with these tests):
  check_keyword_fit(page, html, keyword_map, skipped=())    exact targets, H1 either-or
  check_keyword_placement(page, html, keyword_map)          name "keyword_placement", kind "gate"
  check_keyword_minimum(fit: CheckResult, min_fit)          name "keyword_minimum", kind "gate"
  run_gates(...) result list holds both new gates by name
  config/build.yaml: keywords.min_fit = 75; required_checks has both; guidelines:
      {<check>: [{doc, contains}]}; pipeline/build/guidelines.py exists
  reviser payload (JSON in the runner's `user`): failures.keywords =
      {fit, min_fit, missing: [{keyword, target, section}], rules: [str, ...]}
Planted errors: tests/planted_errors/build_keyword_min/*.py
  gate plants define CHECK and result(tmp_path) -> CheckResult
  keyword_poor_* plants define CHECK and writer_output()
"""
import json
import re
import runpy
from pathlib import Path

import pytest

from pipeline.build.gates import check_keyword_fit, run_gates, status
from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, M

ROOT = fx.ROOT
PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_keyword_min"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
LOOP_PLANTS = [p for p in PLANTS if p.name.startswith("keyword_poor")]
GATE_PLANTS = [p for p in PLANTS if p not in LOOP_PLANTS]


def html():
    return fx.render_with_sources()


def kfit(entries, h=None, skipped=()):
    return check_keyword_fit(fx.good_page(), h or html(), fx.keyword_map(entries), skipped=set(skipped))


def found(entries, h=None):
    r = kfit(entries, h)
    return r.score == 100 and not r.issues


def placement(h=None, km=None):
    from pipeline.build.gates import check_keyword_placement
    return check_keyword_placement(fx.good_page(), h or html(),
                                   km if km is not None else fx.keyword_map_primary())


def minimum(fit, min_fit=75):
    from pipeline.build.gates import check_keyword_minimum
    return check_keyword_minimum(fit, min_fit)


# ---------- 1. keyword_fit: each target reads its own text ----------
# good page: title "Testprogramm studieren: Zugang, Kosten, Dauer", H1 "Testprogramm studieren",
# meta "Alle wichtigen Infos zum Studium: Zugang, Kosten und Dauer. Du siehst, was zu Dir passt."

def test_title_target_reads_only_the_title():
    assert found([fx.keyword_entry("Zugang Dauer", "title", section="head")])
    assert not found([fx.keyword_entry("Dir passt", "title", section="head")])          # meta only
    r = kfit([fx.keyword_entry("wichtigen Infos", "title", section="head")])
    assert status(r) == "fail" and any("wichtigen Infos" in i for i in r.issues)


def test_h1_target_reads_only_the_h1():
    assert found([fx.keyword_entry("Testprogramm studieren", "h1", section="head")])
    assert not found([fx.keyword_entry("Zugang", "h1", section="head")])                 # title only
    assert not found([fx.keyword_entry("Dir passt", "h1", section="head")])              # meta only


def test_meta_target_reads_only_the_meta_description():
    assert found([fx.keyword_entry("Dir passt", "meta", section="head")])
    assert not found([fx.keyword_entry("Testprogramm", "meta", section="head")])         # title and H1 only


def test_heading_target_reads_only_the_headings_of_its_section():
    assert found([fx.keyword_entry("Was kostet Studium", "heading", section="cost")])
    # "Fernstudium 359" is a sentence of the cost section, not a heading
    assert not found([fx.keyword_entry("Fernstudium kostet 359", "heading", section="cost")])
    assert not found([fx.keyword_entry("Was kostet Studium", "heading", section="admission")])


def test_section_target_reads_the_whole_section_text():
    assert found([fx.keyword_entry("Fernstudium kostet 359", "section", section="cost")])
    assert not found([fx.keyword_entry("Fernstudium kostet 359", "section", section="admission")])
    assert not found([fx.keyword_entry("Zugang", "section", section="cost")])            # title only


def test_faq_target_reads_only_the_faq_questions():
    page = fx.good_page_faq()
    h = fx.render_faq(page)
    km = fx.keyword_map(fx.faq_keyword_entries() + [
        fx.keyword_entry("Fachabitur starten", "faq", section="admission")])             # answer text
    r = check_keyword_fit(page, h, km)
    assert r.score == round(200 / 3, 1) and len(r.issues) == 1 and "Fachabitur starten" in r.issues[0]


def test_cta_target_reads_the_cta_label_and_the_next_step_section():
    assert found([fx.keyword_entry("Studienbroschüre anfordern", "cta", section="next_step")])  # label
    assert found([fx.keyword_entry("Lies Ruhe nach", "cta", section="next_step")])              # section
    assert not found([fx.keyword_entry("Studienbroschüre anfordern", "cta", section="admission")])  # no button there
    assert not found([fx.keyword_entry("Abitur Fachabitur", "cta", section="next_step")])        # admission text


def test_hero_has_no_h2_so_heading_and_section_targets_both_read_the_hero_text():
    # hero sentence: "Du schließt das Studium mit dem Abschluss B.A. ab."
    assert found([fx.keyword_entry("Studium Abschluss", "heading", section="hero")])
    assert found([fx.keyword_entry("Studium Abschluss", "section", section="hero")])
    assert not found([fx.keyword_entry("Fachabitur", "heading", section="hero")])


@pytest.mark.parametrize("words,where", [("Dauer", "title"), ("Dir passt", "meta"), ("studieren", "h1")])
def test_old_head_maps_still_read_title_h1_and_meta_together(words, where):
    assert found([fx.keyword_entry(words, "head")])                                       # target "head"
    assert found([fx.keyword_entry(words, "head", section="head")])
    assert not found([fx.keyword_entry("Fachabitur", "head")])                            # body only


def test_known_good_page_still_has_every_keyword_with_the_new_targets():
    r = check_keyword_fit(fx.good_page(), html(), fx.keyword_map_primary())
    assert r.score == 100 and r.issues == [] and status(r) == "pass"


# ---------- 2. H1 either-or ----------

def test_variant_counts_as_found_when_the_h1_holds_the_primary():
    # H1 "Testprogramm studieren" does not hold "Testprogramm Bachelor" but holds the primary
    r = check_keyword_fit(fx.good_page(), html(), fx.keyword_map_primary())
    assert r.score == 100 and not any("Bachelor" in i for i in r.issues)


def test_variant_counts_as_found_when_the_h1_holds_the_variant_itself():
    h = fx.set_head(html(), h1="Testprogramm Bachelor")
    r = check_keyword_fit(fx.good_page(), h, fx.keyword_map_primary())
    assert not any("Bachelor" in i for i in r.issues)


def test_variant_is_missing_when_the_h1_holds_neither_it_nor_the_primary():
    h = fx.set_head(html(), h1="Dein Überblick")
    r = check_keyword_fit(fx.good_page(), h, fx.keyword_map_primary())
    assert status(r) == "fail" and any("Testprogramm Bachelor" in i for i in r.issues)


def test_the_primary_in_the_h1_also_satisfies_any_h1_target_variant():
    km = fx.keyword_map([fx.primary_entry(), fx.variant_entry("Studium Fernstudium Rakete")])
    r = check_keyword_fit(fx.good_page(), html(), km)
    assert r.score == 100 and r.issues == []


def test_an_h1_target_keyword_that_is_not_the_variant_gets_no_either_or():
    km = fx.keyword_map([fx.primary_entry(),
                         fx.keyword_entry("Studium Bachelor", "h1", section="head", priority="secondary")])
    r = check_keyword_fit(fx.good_page(), html(), km)
    assert r.score == 50 and any("Studium Bachelor" in i for i in r.issues)


# ---------- 3. keyword_placement ----------

def test_placement_known_good_passes():
    r = placement()
    assert (r.name, r.kind) == ("keyword_placement", "gate")
    assert status(r) == "pass" and r.passed is True and r.issues == []


def test_placement_passes_when_the_h1_holds_variant_1_instead_of_the_primary():
    assert status(placement(fx.set_head(html(), h1="Testprogramm Bachelor"))) == "pass"


def test_placement_without_a_variant_in_the_map_needs_the_primary_in_the_h1():
    assert status(placement(km=fx.keyword_map_primary(variant=False))) == "pass"
    r = placement(fx.set_head(html(), h1="Dein Überblick"), km=fx.keyword_map_primary(variant=False))
    assert status(r) == "fail"


def test_placement_fails_when_the_primary_is_only_in_the_h1_not_the_title():
    h = fx.set_head(html(), title="Alle Infos zum Studium")
    r = placement(h)
    assert status(r) == "fail" and any(fx.KW_PRIMARY in i for i in r.issues)


def test_placement_fails_when_the_primary_is_only_in_the_meta_not_the_title():
    h = fx.set_head(html(), title="Alle Infos", meta="Testprogramm studieren: Infos für Dich.")
    assert status(placement(h)) == "fail"


def test_placement_fails_when_the_h1_has_neither_primary_nor_variant():
    r = placement(fx.set_head(html(), h1="Dein Überblick"))
    assert status(r) == "fail" and any("H1" in i for i in r.issues)


def test_placement_fails_when_the_h1_has_both():
    r = placement(fx.set_head(html(), h1="Testprogramm studieren: Bachelor"))
    assert status(r) == "fail" and any("H1" in i and "both" in i for i in r.issues)


def test_placement_with_both_failures_names_both():
    h = fx.set_head(html(), title="Alle Infos", h1="Dein Überblick")
    assert len(placement(h).issues) == 2


def test_placement_not_run_without_a_keyword_map():
    from pipeline.build.gates import check_keyword_placement
    r = check_keyword_placement(fx.good_page(), html(), None)
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run")


def test_placement_not_run_without_a_primary_entry_never_pass():
    r = placement(km=fx.keyword_map())                       # no priority "primary"
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run")
    assert status(r) != "pass"


def test_run_gates_returns_the_two_new_gates_by_name():
    page = fx.good_page()
    results = run_gates(page, html(), fx.facts_by_id(), fx.ALLOWED, {s: m["url"] for s, m in fx.SOURCE_META.items()}, fx.SOURCES_CFG,
                        judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                        keyword_map=fx.keyword_map_primary())
    by_name = {g.name: g for g in results}
    assert {"keyword_placement", "keyword_minimum"} <= set(by_name)
    assert status(by_name["keyword_placement"]) == "pass"
    assert by_name["keyword_placement"].kind == by_name["keyword_minimum"].kind == "gate"


# ---------- 4. keyword_minimum ----------

def fit_of(found_n, total=4):
    """keyword_fit result with `found_n` of `total` must_appear keywords found."""
    entries = [fx.keyword_entry("Abitur", "admission"), fx.keyword_entry("fernstudium", "cost"),
               fx.keyword_entry("Zugang", "title", section="head"),
               fx.keyword_entry("Testprogramm", "h1", section="head")]
    entries = entries[:found_n] + [fx.keyword_entry(f"Raumfahrt{i}", "section", section="cost")
                                   for i in range(total - found_n)]
    return kfit(entries)


def test_minimum_below_75_percent_fails():
    r = minimum(fit_of(2))                                   # 50 %
    assert (r.name, r.kind) == ("keyword_minimum", "gate")
    assert status(r) == "fail" and r.passed is False and r.issues
    assert not r.issues[0].startswith("not run")


def test_minimum_just_below_75_fails():
    fit = fit_of(2, total=3)                                 # 66.7 %
    assert status(minimum(fit)) == "fail"


def test_minimum_exactly_75_percent_passes():
    fit = fit_of(3)
    assert fit.score == 75
    r = minimum(fit)
    assert status(r) == "pass" and r.passed is True and r.issues == []


def test_minimum_100_percent_passes():
    assert status(minimum(fit_of(4))) == "pass"


def test_minimum_not_run_when_keyword_fit_is_not_run():
    fit = check_keyword_fit(fx.good_page(), html(), None)
    assert status(fit) == "not_run"
    r = minimum(fit)
    assert status(r) == "not_run" and r.passed is False and r.issues[0].startswith("not run")


def test_minimum_uses_the_value_it_is_given():
    fit = fit_of(3)                                          # 75 %
    assert status(minimum(fit, 75)) == "pass"
    assert status(minimum(fit, 80)) == "fail"                # planted stricter minimum
    assert status(minimum(fit_of(2), 50)) == "pass"          # planted looser minimum


def test_minimum_counts_skipped_keywords_out_like_keyword_fit_does():
    entries = [fx.keyword_entry("Abitur", "admission"), fx.keyword_entry("Mondlandung", "section", section="cost")]
    fit = kfit(entries, skipped={"Mondlandung"})
    assert status(minimum(fit)) == "pass"


# ---------- config ----------

def test_config_has_min_fit_75_and_requires_both_gates():
    cfg = fx.real_build_cfg()
    assert cfg["keywords"]["min_fit"] == 75
    assert {"keyword_placement", "keyword_minimum"} <= set(cfg["required_checks"])
    assert "keyword_fit" in cfg["required_checks"]            # still there


def test_config_guidelines_mapping_rows_all_exist_in_their_doc():
    g = fx.real_build_cfg()["guidelines"]
    assert isinstance(g, dict) and g
    for check, rows in g.items():
        assert rows, check
        for row in rows:
            assert set(row) >= {"doc", "contains"}, (check, row)
            text = (ROOT / row["doc"]).read_text(encoding="utf-8")
            assert row["contains"] in text, f"{check}: {row['contains']!r} not in {row['doc']}"


def test_config_guidelines_include_the_title_and_h1_rule_from_seo_rules():
    rows = [r for rows in fx.real_build_cfg()["guidelines"].values() for r in rows]
    assert any(r["doc"] == "docs/seo_rules.md" and fx.TITLE_RULE_START in r["contains"] for r in rows)


def test_guidelines_module_exists():
    import pipeline.build.guidelines  # noqa: F401


# ---------- 5. loop ----------

def kw_run(runner, tmp_path, cfg=None, km=None, **settings):
    return build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(**settings),
                      build_cfg=cfg or fx.kw_build_cfg(), models=M,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                      keyword_map=km or fx.keyword_loop_map())


def test_known_good_page_with_primary_map_releases(tmp_path):
    result = kw_run(FakeRunner(), tmp_path)
    assert result["status"] == "auto_released", result["report"]["decision"]
    assert result["report"]["rounds"][0]["failed"] == []


def test_keyword_poor_page_every_round_never_releases(tmp_path):
    runner = FakeRunner(writer_outputs=[fx.keyword_poor_writer_output()],
                        reviser_outputs=[fx.keyword_poor_writer_output()])
    result = kw_run(runner, tmp_path)
    assert result["status"] == "exception"
    assert re.match(r"keywords below minimum \(\d+(\.\d+)? ?% < 75 ?%\)", result["report"]["reason"])
    assert result["report"]["decision"]["reason"].startswith("keywords below minimum")
    rnd = result["report"]["rounds"][0]
    assert {"keyword_minimum", "keyword_placement"} <= set(rnd["failed"])
    # no progress: round 1, then 2 rounds without progress (the user 2026-12-03)
    assert len(result["report"]["rounds"]) == min(3, fx.settings()["max_rounds"])


def test_page_fixed_by_the_reviser_in_round_2_releases(tmp_path):
    runner = FakeRunner(writer_outputs=[fx.keyword_poor_writer_output()],
                        reviser_outputs=[fx.good_writer_output()])
    result = kw_run(runner, tmp_path)
    assert result["status"] == "auto_released", result["report"]["decision"]
    assert result["report"]["passed_round"] == 2
    assert runner.count("reviser") == 1
    assert "keyword_minimum" in result["report"]["rounds"][0]["failed"]
    assert "keyword_minimum" not in result["report"]["rounds"][1]["failed"]


def test_between_min_and_100_percent_is_unchanged_another_round_then_release(tmp_path):
    # title and meta lack only "Zugang" (an old "head" target reads title + H1 + meta):
    # 5 of 6 = 83.3 %, placement ok
    out = fx.good_writer_output(title="Testprogramm studieren: Kosten, Dauer")
    out["meta_description"] = "Alle wichtigen Infos zum Studium. Du siehst, was zu Dir passt."
    runner = FakeRunner(writer_outputs=[out], reviser_outputs=[out])
    result = kw_run(runner, tmp_path)
    assert result["status"] == "auto_released", result["report"]["decision"]
    assert runner.count("reviser") >= 1
    assert "keyword_minimum" not in result["report"]["rounds"][0]["failed"]


def test_min_fit_is_read_from_the_config(tmp_path):
    poor = fx.keyword_poor_writer_output()                   # 66.7 %
    r75 = kw_run(FakeRunner(writer_outputs=[poor], reviser_outputs=[poor]), tmp_path / "a",
                 cfg=fx.kw_build_cfg(75))
    r50 = kw_run(FakeRunner(writer_outputs=[poor], reviser_outputs=[poor]), tmp_path / "b",
                 cfg=fx.kw_build_cfg(50))
    assert "keyword_minimum" in r75["report"]["rounds"][0]["failed"]
    assert "keyword_minimum" not in r50["report"]["rounds"][0]["failed"]
    assert "keyword_placement" in r50["report"]["rounds"][0]["failed"]     # the title still fails
    assert "keywords below minimum" not in r50["report"]["reason"]


def test_a_required_new_gate_that_is_not_run_blocks_release(tmp_path):
    result = kw_run(FakeRunner(), tmp_path, km=fx.keyword_map())           # no primary entry
    assert result["status"] == "exception"
    assert "keyword_placement" in result["report"]["decision"]["reason"]
    assert "not run" in result["report"]["decision"]["reason"]


# ---------- 6. reviser input ----------

def reviser_failures(runner):
    calls = [c for c in runner.calls if c["role"] == "reviser"]
    assert calls, "the reviser was never called"
    return json.loads(calls[0]["user"])["failures"]


def poor_runner():
    return FakeRunner(writer_outputs=[fx.keyword_poor_writer_output()],
                      reviser_outputs=[fx.good_writer_output()])


def rule_text(rules):
    return "\n".join(r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in rules)


def test_reviser_gets_the_missing_keywords_with_targets(tmp_path):
    runner = poor_runner()
    kw_run(runner, tmp_path)
    k = reviser_failures(runner)["keywords"]
    # keyword_loop_map(): 6 must_appear keywords (Testprogramm, Zugang, Abitur, fernstudium,
    # primary, variant); the poor page misses the primary (title) and Zugang: 4 of 6
    assert k["min_fit"] == 75 and k["fit"] == round(100 * 4 / 6, 1)
    missing = {(m["keyword"], m["target"]) for m in k["missing"]}
    # "Zugang" comes from keyword_map() with the legacy target "head" (title/h1/meta together)
    assert {kw for kw, _ in missing} == {fx.KW_PRIMARY, "Zugang"}
    assert all("section" in m for m in k["missing"])
    assert not any(m["keyword"] in ("Abitur", "fernstudium", fx.KW_VARIANT) for m in k["missing"])


def test_reviser_gets_the_title_target_of_the_primary_exactly(tmp_path):
    runner = poor_runner()
    kw_run(runner, tmp_path)
    m = next(m for m in reviser_failures(runner)["keywords"]["missing"] if m["keyword"] == fx.KW_PRIMARY)
    assert m["target"] == "title"


def test_reviser_gets_guideline_rows_word_for_word_from_seo_rules(tmp_path):
    runner = poor_runner()
    kw_run(runner, tmp_path)
    rules = reviser_failures(runner)["keywords"]["rules"]
    assert rules, "rules must never be empty"
    seo = (ROOT / "docs" / "seo_rules.md").read_text(encoding="utf-8").splitlines()
    row = next(line for line in seo if fx.TITLE_RULE_START in line)
    rule_cell = row.split("|")[1].strip()                    # "Primary keyword in `<title>`. The H1 holds ..."
    assert rule_cell in rule_text(rules)                     # word for word, nothing paraphrased
    assert "not run" not in rule_text(rules)


def test_a_mapping_row_that_is_not_found_says_not_run_never_empty(tmp_path):
    cfg = fx.kw_build_cfg()
    for key in list(cfg["guidelines"]) + ["keywords", "keyword_fit", "keyword_placement", "keyword_minimum"]:
        cfg["guidelines"][key] = [{"doc": "docs/seo_rules.md", "contains": "No such rule xyz"}]
    runner = poor_runner()
    kw_run(runner, tmp_path, cfg=cfg)
    rules = reviser_failures(runner)["keywords"]["rules"]
    text = rule_text(rules)
    assert rules and "not run: rule" in text
    assert "No such rule xyz" in text and "not found in docs/seo_rules.md" in text


def test_a_mapping_to_a_missing_doc_says_not_run_too(tmp_path):
    cfg = fx.kw_build_cfg()
    for key in list(cfg["guidelines"]) + ["keywords", "keyword_fit", "keyword_placement", "keyword_minimum"]:
        cfg["guidelines"][key] = [{"doc": "docs/does_not_exist.md", "contains": "anything"}]
    runner = poor_runner()
    kw_run(runner, tmp_path, cfg=cfg)
    text = rule_text(reviser_failures(runner)["keywords"]["rules"])
    assert "not run: rule" in text and "not found in docs/does_not_exist.md" in text


def test_the_keyword_gates_also_show_up_in_failures_gates(tmp_path):
    runner = poor_runner()
    kw_run(runner, tmp_path)
    names = {g["name"] for g in reviser_failures(runner)["gates"]}
    assert {"keyword_placement", "keyword_minimum"} <= names


# ---------- 7. prompt ----------

def test_reviser_prompt_v5_mentions_failures_keywords_and_title_placement():
    text = (ROOT / "prompts" / "reviser.md").read_text(encoding="utf-8")
    assert re.search(r"^Version: (\d+)", text, re.M) and int(re.search(r"^Version: (\d+)", text, re.M).group(1)) >= 5   # 5 added keywords; later versions keep it
    assert "failures.keywords" in text
    assert re.search(r"title.{0,80}`title`|`title`.{0,80}title|keywords?.{0,60}title", text, re.I | re.S)
    assert "never add a claim" in text.lower()               # the old rule stays


# ---------- planted errors ----------

@pytest.mark.parametrize("plant", GATE_PLANTS, ids=lambda p: p.stem)
def test_gate_plant_fails_for_the_right_check(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    r = ns["result"](tmp_path)
    assert r.name == ns["CHECK"]
    assert status(r) == "fail", r
    assert r.issues and not r.issues[0].startswith("not run")


@pytest.mark.parametrize("plant", LOOP_PLANTS, ids=lambda p: p.stem)
def test_loop_plant_is_never_released(plant, tmp_path):
    ns = runpy.run_path(str(plant))
    out = ns["writer_output"]()
    result = kw_run(FakeRunner(writer_outputs=[out], reviser_outputs=[out]), tmp_path)
    assert result["status"] == "exception"
    assert ns["CHECK"] in result["report"]["rounds"][-1]["failed"]


def test_planted_files_have_headers_and_cover_the_required_errors():
    assert {p.stem for p in PLANTS} >= {
        "placement_primary_not_in_title", "placement_h1_neither", "placement_h1_both",
        "minimum_below_75", "fit_title_keyword_only_in_meta", "keyword_poor_writer_output"}
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").split("\n\n")[0]
        assert first.startswith("# PLANTS:") and "Must" in first, p.name


def test_the_known_good_inputs_the_plants_start_from_pass():
    assert status(placement()) == "pass"
    assert status(minimum(fit_of(4))) == "pass"
    assert found([fx.keyword_entry("wichtigen Infos", "meta", section="head")])


# ---------- code-reviewer findings (2026-12-02) ----------

def test_nested_primary_and_variant_do_not_fail_every_h1():
    # variant words are a subset of the primary's: words can't tell "both" apart
    km = fx.keyword_map([fx.primary_entry("Testprogramm studieren"), fx.variant_entry("Testprogramm")])
    assert status(placement(km=km)) == "pass"
    km = fx.keyword_map([fx.primary_entry("Testprogramm"), fx.variant_entry("Testprogramm studieren")])
    assert status(placement(km=km)) == "pass"
    assert status(placement(fx.set_head(html(), h1="Dein Überblick"), km=km)) == "fail"


def test_h1_target_primary_counts_when_the_h1_holds_variant_1():
    km = fx.keyword_map([fx.keyword_entry(fx.KW_PRIMARY, "h1", section="head", priority="primary"),
                         fx.variant_entry()])
    h = fx.set_head(html(), h1="Testprogramm Bachelor")
    r = check_keyword_fit(fx.good_page(), h, km)
    assert r.score == 100 and r.issues == []


@pytest.mark.parametrize("entry", [
    {"target": "section", "section": None}, {"target": "heading", "section": None},
    {"target": "foo", "section": None}, {"target": "section", "section": "nope"}])
def test_odd_targets_are_reported_as_no_target_not_a_wrong_section(entry):
    e = {**fx.keyword_entry("Abitur", "admission"), **entry}
    r = kfit([e])
    assert status(r) == "fail" and "has no target" in r.issues[0]


def test_old_section_key_targets_still_read_that_section():
    assert found([fx.keyword_entry("Abitur", "admission")])


def test_blank_keyword_counts_but_is_not_sent_to_the_reviser():
    from pipeline.build.gates import missing_keywords
    km = fx.keyword_map([fx.keyword_entry("  ", "title", section="head"),
                         fx.keyword_entry("Raumfahrt", "title", section="head")])
    assert kfit(km["keywords"]).score == 0
    assert [m["keyword"] for m in missing_keywords(html(), km)] == ["Raumfahrt"]


def test_reviser_gets_the_placement_issues(tmp_path):
    runner = poor_runner()
    kw_run(runner, tmp_path)
    k = reviser_failures(runner)["keywords"]
    assert any(fx.KW_PRIMARY in i and "<title>" in i for i in k["placement"])


def test_h1_placement_issue_says_the_h1_comes_from_config():
    r = placement(fx.set_head(html(), h1="Dein Überblick"))
    assert "config/build.yaml" in r.issues[0]


def test_missing_primary_is_named_in_the_exception_reason(tmp_path):
    result = kw_run(FakeRunner(), tmp_path, km=fx.keyword_map())
    assert "no primary keyword" in result["report"]["decision"]["reason"]


def test_run_gates_uses_a_given_fit_for_the_minimum():
    from pipeline.build.gates import CheckResult
    page = fx.good_page()
    low = CheckResult("keyword_fit", "score", False, 10.0, ["x"])
    results = run_gates(page, html(), fx.facts_by_id(), fx.ALLOWED,
                        {s: m["url"] for s, m in fx.SOURCE_META.items()}, fx.SOURCES_CFG,
                        judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                        keyword_map=fx.keyword_map_primary(), fit=low)
    assert status({g.name: g for g in results}["keyword_minimum"]) == "fail"

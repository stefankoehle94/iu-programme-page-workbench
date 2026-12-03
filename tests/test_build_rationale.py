"""'Why this page' rationale (pipeline/build/rationale.py).

Spec: docs/superpowers/specs/2026-12-02-page-build-design.md, section '"Why this page" rationale'.
Reader: app/rationale.py (load_rationale). Offline, no models (FakeRunner from test_build_loop).

API under test:
  build_rationale(slug, report, page, fact_doc, keyword_map, decisions, build_cfg, settings) -> dict
  write_rationale(out_dir, rationale)      -> rationale.json + rationale.md
  check_rationale(rationale, inputs_text)  -> CheckResult "rationale"
  command.build() writes both files and sets report["rationale_check"] (to_report shape).

Assumptions (the spec leaves them open; the tests pin them, tell Control if wrong):
  - a "not run" part is a list with ONE string row starting "not run:";
  - numbers the builder computes (counts, points lost, question index) are `derived` rows {value, what}; only `value` counts for the guard
    (the `what` text never whitelists a number);
  - no volume -> the text "no volume data", in the TL;DR line and in the keyword row;
  - the main keyword is the map entry with priority "primary";
  - the checks of the final round = report passed_round, else kept_round, else the last round;
  - the "rationale" check row itself is added to rationale["checks"] by command.build().
Planted errors: tests/planted_errors/build_rationale/*.py
  KIND = "mutate": plant(rationale, ctx) breaks a good rationale; check_rationale must fail
                   with ISSUE in its issues.
  KIND = "build":  setup(tmp_path) -> ctx with a missing input; expect(rationale, check, ctx).
"""
import copy
import json
import re
import runpy
from pathlib import Path

import pytest

from app.rationale import load_rationale
from pipeline.build.command import build as command_build
from pipeline.build.rationale import build_rationale, check_rationale, write_rationale
from pipeline.checks.text import status, to_report
from tests.planted_errors.build import fixtures as fx
from tests.test_build_command import root  # noqa: F401  (tmp project root fixture)
from tests.test_build_loop import FakeRunner

PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_rationale"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
MUTATE = [p for p in PLANTS if runpy.run_path(str(p))["KIND"] == "mutate"]
BUILD = [p for p in PLANTS if runpy.run_path(str(p))["KIND"] == "build"]
ROUTINE = ("pick", "accept", "merge")
SCORE_PARTS = ("support", "coverage", "readability", "glossary")


# ---------- helpers ----------

@pytest.fixture
def ctx(tmp_path):
    return fx.rationale_ctx(tmp_path)


@pytest.fixture
def good(ctx):
    return fx.rationale_for(ctx)


def flat(x) -> str:
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, default=str)


def has_num(text, x) -> bool:
    forms = {str(x), f"{x:g}"} if isinstance(x, float) else {str(x)}
    return any(re.search(rf"(?<![\d.]){re.escape(f)}(?!\d)", text) for f in forms)


def final_round(report) -> dict:
    n = report.get("passed_round") or report.get("kept_round") or len(report["rounds"])
    return report["rounds"][n - 1]


def used_fact_ids(report) -> set:
    return {f["fact_id"] for it in report["trace"] for f in it["facts"]}


def line_with(lines, pattern):
    hits = [l for l in lines if re.search(pattern, l, re.I)]
    assert hits, f"no TL;DR line matches {pattern!r}: {lines}"
    return hits[0]


def row_for(rows, **match):
    return next(r for r in rows if isinstance(r, dict)
                and all(r.get(k) == v for k, v in match.items()))


# ---------- the Workbench reader ----------

def test_shape_loads_in_the_workbench_with_no_missing_part(ctx, good, tmp_path):
    write_rationale(tmp_path / "pages" / "testprogramm", good)
    loaded = load_rationale("testprogramm", tmp_path / "pages")
    assert loaded["status"] == "ok", loaded
    assert loaded["missing_parts"] == []
    assert loaded["tldr"] == good["tldr"] and loaded["tldr_more"] == 0
    assert set(loaded["parts"]) == {"keywords", "sections", "facts", "decisions", "checks"}


@pytest.mark.parametrize("plant", BUILD, ids=lambda p: p.stem)
def test_every_input_variant_still_loads_in_the_workbench(plant, tmp_path):
    ctx = runpy.run_path(str(plant))["setup"](tmp_path)
    r = fx.rationale_for(ctx)
    write_rationale(tmp_path / "pages" / "testprogramm", r)
    loaded = load_rationale("testprogramm", tmp_path / "pages")
    assert loaded["status"] == "ok" and loaded["missing_parts"] == []


# ---------- TL;DR ----------

def test_tldr_has_at_most_five_lines_and_all_five_facts(ctx, good):
    tldr, report = good["tldr"], ctx["report"]
    assert isinstance(tldr, list) and len(tldr) == 5

    kw = line_with(tldr, "Testprogramm")                       # main keyword line
    assert has_num(kw, fx.MAIN_KEYWORD_VOLUME) or "1.900" in kw
    assert "Picked as primary" in kw                            # the reason from its decision

    qs = {s["key"] for s in ctx["build_cfg"]["sections"] if s.get("question")}
    first_q = next(s["heading"] for s in ctx["page"]["sections"] if s["key"] in qs)
    assert first_q.startswith("Was kostet") and first_q in "\n".join(tldr)   # cost first since 2026-12-03

    facts = line_with(tldr, "gap")
    for n in (len(used_fact_ids(report)), report["usable_facts"], len(report["gaps"])):
        assert has_num(facts, n), (n, facts)

    sc = final_round(report)["score"]
    score = line_with(tldr, "score")
    for n in (sc["total"], sc["quality"], sc["seo"], ctx["settings"]["target_score"]):
        assert has_num(score, float(n)), (n, score)
    assert "released" in score.lower()

    assert "none" in tldr[-1].lower()                           # no open exception


def test_tldr_says_no_volume_data_when_the_main_keyword_has_none(tmp_path):
    ctx = fx.rationale_ctx(tmp_path, keyword_map=fx.keyword_map_with_decisions(volume=None))
    kw = line_with(fx.rationale_for(ctx)["tldr"], "Testprogramm")
    assert "no volume data" in kw and "1900" not in kw


def test_tldr_names_the_open_exception(tmp_path):
    ctx = fx.rationale_ctx(tmp_path, keyword_map=None)          # keyword_fit not run -> exception
    assert ctx["report"]["status"] == "exception"
    r = fx.rationale_for(ctx)
    assert ctx["report"]["reason"][:40] in r["tldr"][-1] or "not run" in r["tldr"][-1]
    assert "none" not in r["tldr"][-1].lower()


# ---------- keywords ----------

def test_keyword_rows_have_the_decision_reason(ctx, good):
    rows = [r for r in good["keywords"] if r["where"] != "dropped"]
    assert [r["keyword"] for r in rows] == [k["keyword"] for k in ctx["keyword_map"]["keywords"]]
    log = {d["id"]: d for d in ctx["decisions"]}
    for row, entry in zip(rows, ctx["keyword_map"]["keywords"]):
        assert set(row) >= {"keyword", "where", "volume", "reason", "on_page"}
        assert row["reason"] == log[entry["decision_id"]]["reason"]
        assert str(row["where"]).strip()
        assert row["on_page"] == "found"
    assert has_num(flat(rows[0]["volume"]), fx.MAIN_KEYWORD_VOLUME)
    assert "no volume data" in flat(rows[1]["volume"])
    assert "admission" in str(row_for(rows, keyword="Abitur")["where"])


def test_dropped_keywords_appear_with_their_reason(ctx, good):
    drop = row_for(good["keywords"], keyword=fx.DROPPED_KEYWORD)
    assert drop["where"] == "dropped"
    assert drop["reason"] == next(d["reason"] for d in ctx["decisions"] if d["action"] == "drop")


def test_on_page_missing_and_skipped_come_from_the_report(ctx):
    report = copy.deepcopy(ctx["report"])
    gate = next(g for g in final_round(report)["gates"] if g["name"] == "keyword_fit")
    gate.update(status="fail", passed=False, issues=["keyword 'Zugang' missing at head"])
    report["keywords_skipped"] = [{"keyword": "Abitur", "target": "admission",
                                   "section": "admission", "reason": "no fact: section has none"}]
    r = fx.rationale_for({**ctx, "report": report})
    assert row_for(r["keywords"], keyword="Zugang")["on_page"] == "missing"
    assert row_for(r["keywords"], keyword="Abitur")["on_page"].startswith("skipped")
    assert row_for(r["keywords"], keyword="Testprogramm")["on_page"] == "found"


# ---------- sections ----------

def test_sections_follow_page_order_with_why_question_and_fact_ids(ctx, good):
    rows = [r for r in good["sections"] if r.get("section") not in ("fact_box", "h1")]
    assert good["sections"][0]["section"] == "h1"          # the H1 decision comes first
    assert [r["section"] for r in rows] == [s["key"] for s in ctx["page"]["sections"]]
    for row, sec in zip(rows, ctx["page"]["sections"]):
        assert set(row) >= {"section", "heading", "why", "question", "fact_ids"}
        assert str(row["why"]).strip()
        want = {i for s in sec["sentences"] for i in s["fact_ids"]} | {
            t["fact_id"] for t in sec.get("table") or []}
        assert set(row["fact_ids"]) == want, sec["key"]
    by = {r["section"]: r for r in rows}
    assert "opens" in by["hero"]["why"]
    assert "CTA" in by["next_step"]["why"]
    assert "deciding question" in by["admission"]["why"]
    assert by["admission"]["question"] == next(
        s["heading"] for s in ctx["page"]["sections"] if s["key"] == "admission")
    assert {"f_price_fern", "f_price_dual"} <= set(by["cost"]["fact_ids"])


# ---------- facts ----------

def test_facts_used_unused_not_usable_and_gaps(ctx):
    doc = fx.fact_doc()
    doc["facts"].append(fx._fact("f_extra", "study_start", "jederzeit",
                                 "Du startest jederzeit.", "approved"))
    r = fx.rationale_for({**ctx, "fact_doc": doc})
    rows = [x for x in r["facts"] if isinstance(x, dict)]
    by_value = lambda v: next(x for x in rows if x.get("value") == v)

    used = by_value("B.A.")                                   # f_deg, cited on the page
    assert set(used) >= {"field", "value", "source", "status", "used"} and used["used"]
    assert by_value("jederzeit")["used"] in (False, "no") or "not used" in flat(by_value("jederzeit"))
    assert "usable, not used by the writer" in flat(by_value("jederzeit"))

    rejected = by_value("180 ECTS")                           # f_rejected
    assert rejected["status"] == "rejected" and fx.REJECT_REASON in flat(rejected)
    assert by_value("ohne NC")["status"] == "needs_review"
    assert by_value("1 Monat")["status"] == "conflict"

    gaps = [x for x in rows if x.get("value") == "gap"]
    assert len(gaps) == len(ctx["report"]["gaps"])
    assert {g["field"] for g in gaps} == {g["field"] for g in ctx["report"]["gaps"]}


# ---------- decisions ----------

def test_decisions_skip_routine_kinds_but_count_them(ctx, good):
    rows = good["decisions"]
    routine_subjects = {d["subject"] for d in ctx["decisions"] if d["action"] in ROUTINE}
    assert not [r for r in rows if isinstance(r, dict) and r.get("subject") in routine_subjects]
    for action, n in (("pick", 4), ("accept", 2), ("merge", 1)):
        assert any(action in flat(r) and has_num(flat(r), n) for r in rows), (action, rows)


def test_decisions_list_every_other_logged_decision_with_its_reason(ctx, good):
    for d in ctx["decisions"]:
        if d["action"] in ROUTINE:
            continue
        row = row_for(good["decisions"], subject=d["subject"], action=d["action"])
        assert row["reason"] == d["reason"] and row["step"] == d["step"], d["action"]


def test_decisions_include_the_builds_own_release_decision(ctx, good):
    status_ = ctx["report"]["decision"]["status"]
    assert any(isinstance(r, dict) and r.get("action") == status_ for r in good["decisions"])


# ---------- checks ----------

def test_checks_hold_every_gate_of_the_final_round(ctx, good):
    gates = final_round(ctx["report"])["gates"]
    rows = {r["name"]: r for r in good["checks"] if isinstance(r, dict)}
    for g in gates:
        assert rows[g["name"]]["status"] == g["status"]
        assert rows[g["name"]]["why"] == (g["checked"] if g["status"] == "pass"
                                          else "; ".join(g["issues"]))


def test_checks_use_the_released_round_not_a_later_one(ctx):
    report = copy.deepcopy(ctx["report"])
    later = copy.deepcopy(final_round(report))
    later["round"] = 2
    next(g for g in later["gates"] if g["name"] == "tone_voice").update(status="fail", passed=False,
                                                                issues=["s1: Sie"])
    report["rounds"].append(later)                              # passed_round stays 1
    rows = {r["name"]: r for r in fx.rationale_for({**ctx, "report": report})["checks"]
            if isinstance(r, dict)}
    assert rows["tone_voice"]["status"] == "pass"


def test_checks_use_the_kept_round_for_an_exception(ctx):
    report = copy.deepcopy(ctx["report"])
    report.pop("passed_round")
    kept = copy.deepcopy(final_round(report))
    kept["round"] = 2
    next(g for g in kept["gates"] if g["name"] == "tone_voice").update(status="fail", passed=False,
                                                               issues=["s1: Sie statt Du"])
    report["rounds"].append(kept)
    report["kept_round"] = 2
    rows = {r["name"]: r for r in fx.rationale_for({**ctx, "report": report})["checks"]
            if isinstance(r, dict)}
    assert rows["tone_voice"]["status"] == "fail" and "s1: Sie statt Du" in rows["tone_voice"]["why"]


def test_score_rows_show_value_weight_points_and_loss(ctx, good):
    rows = {r["name"]: r for r in good["checks"] if isinstance(r, dict)}
    for part in SCORE_PARTS:
        assert f"score:{part}" in rows
    # Values come from the report, not hard-coded: the page template (owned by IU · Design
    # system) changes the visible text and so the readability score (0.65 → 0.565 on 2026-12-02).
    sc = final_round(ctx["report"])["score"]
    v, w = sc["parts"]["readability"], ctx["build_cfg"]["quality_weights"]["readability"]
    pts, lost = round(100 * v * w, 1), round(100 * w - 100 * v * w, 1)
    read = rows["score:readability"]["why"]                    # v × w = pts points, lost N
    assert has_num(read, v) and has_num(read, w) and has_num(read, pts)
    assert re.search(rf"lost {lost:g}\b", read), read
    assert re.search(r"lost 0(\.0)?\b", rows["score:support"]["why"])
    total = rows["score:total"]["why"]
    weights = ctx["settings"]["weights"]
    assert has_num(total, weights["quality"]) and has_num(total, weights["seo"])
    assert has_num(total, sc["total"])


# ---------- derived ----------

def test_derived_lists_the_numbers_the_builder_computed(ctx, good):
    assert good["derived"], "points lost and counts must be listed with how they were computed"
    text = flat(good["derived"])
    v = final_round(ctx["report"])["score"]["parts"]["readability"]
    assert "readability" in text and has_num(text, round(20 - 100 * v * 0.2, 1))
    assert has_num(text, 4)                                    # 4 routine picks counted


# ---------- guards ----------

def test_check_passes_for_the_known_good_rationale(ctx, good):
    result = check_rationale(good, fx.rationale_inputs_text(ctx))
    assert result.name == "rationale" and status(result) == "pass", result.issues


def test_a_number_listed_in_derived_is_not_invented(ctx, good):
    r = copy.deepcopy(good)
    r["tldr"][0] += " Search volume 77777 per month."
    r["derived"] = list(r["derived"]) + [{"value": 77777, "what": "search volume, computed in this test"}]
    assert status(check_rationale(r, fx.rationale_inputs_text(ctx))) == "pass"


def test_five_tldr_lines_are_fine(ctx, good):
    r = copy.deepcopy(good)
    r["tldr"] = (r["tldr"] + ["Plain line."] * 5)[:5]
    assert status(check_rationale(r, fx.rationale_inputs_text(ctx))) == "pass"


@pytest.mark.parametrize("plant", MUTATE, ids=lambda p: p.stem)
def test_planted_rationale_error_fails_the_check(plant, ctx, good):
    mod = runpy.run_path(str(plant))
    broken = mod["plant"](copy.deepcopy(good), ctx)
    result = check_rationale(broken, fx.rationale_inputs_text(ctx))
    assert result.name == "rationale"
    assert status(result) == "fail", f"{plant.name}: planted error not caught"
    assert any(mod["ISSUE"].lower() in i.lower() for i in result.issues), result.issues


@pytest.mark.parametrize("plant", BUILD, ids=lambda p: p.stem)
def test_planted_missing_input_is_not_run_not_invented(plant, tmp_path):
    mod = runpy.run_path(str(plant))
    ctx = mod["setup"](tmp_path)
    r = fx.rationale_for(ctx)
    mod["expect"](r, check_rationale(r, fx.rationale_inputs_text(ctx)), ctx)


def test_planted_files_have_a_plants_header():
    assert len(PLANTS) == 7
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("# PLANTS:") and "Must" in p.read_text(encoding="utf-8"), p.name


# ---------- deterministic + written files ----------

def test_same_inputs_give_the_same_rationale(ctx, tmp_path):
    (tmp_path / "again").mkdir()
    again = fx.rationale_ctx(tmp_path / "again")                # a second, separate build
    a, b = fx.rationale_for(ctx), fx.rationale_for(copy.deepcopy(ctx))
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert json.dumps(fx.rationale_for(again), sort_keys=True) == json.dumps(a, sort_keys=True)


def test_build_rationale_does_not_change_its_inputs(ctx):
    before = copy.deepcopy(ctx)
    fx.rationale_for(ctx)
    assert ctx == before


def test_write_rationale_writes_json_and_markdown(good, tmp_path):
    out = tmp_path / "out"
    write_rationale(out, good)
    assert json.loads((out / "rationale.json").read_text(encoding="utf-8")) == json.loads(
        json.dumps(good))
    md = (out / "rationale.md").read_text(encoding="utf-8")
    assert all(line in md for line in good["tldr"])
    write_rationale(out, good)                                   # twice: same files
    assert (out / "rationale.md").read_text(encoding="utf-8") == md


# ---------- command.build() ----------

def _write_inputs(root_):
    (root_ / "data/keywords/testprogramm.json").write_text(
        json.dumps(fx.keyword_map_with_decisions()), encoding="utf-8")
    log = root_ / "data/decisions" / "testprogramm.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in fx.decision_log()) + "\n",
                   encoding="utf-8")


def test_build_command_writes_rationale_and_reports_its_check(root):
    _write_inputs(root)
    code, _ = command_build("testprogramm", FakeRunner(), root=root)
    out = root / "data/pages/testprogramm"
    assert code == 0 and (out / "rationale.md").exists()
    loaded = load_rationale("testprogramm", root / "data/pages")
    assert loaded["status"] == "ok" and loaded["missing_parts"] == []
    data = json.loads((out / "rationale.json").read_text(encoding="utf-8"))
    d = json.loads((out / "report.json").read_text(encoding="utf-8"))["rationale_check"]
    assert d["name"] == "rationale" and d["status"] == "pass" and d["issues"] == []
    assert set(d) >= set(to_report(check_rationale(data, "")))   # same keys as every check
    assert any(isinstance(c, dict) and c.get("name") == "rationale" and c.get("status") == "pass"
               for c in data["checks"])
    reasons = {k["keyword"]: k["reason"] for k in data["keywords"] if k["where"] != "dropped"}
    assert reasons["Testprogramm"].startswith("Picked as primary")   # real log, not "not run"


def test_build_command_without_decision_log_says_not_run(root):
    code, _ = command_build("testprogramm", FakeRunner(), root=root)
    data = json.loads((root / "data/pages/testprogramm/rationale.json").read_text(encoding="utf-8"))
    assert all("not run: no decision log" in str(k["reason"]) for k in data["keywords"])


def test_build_command_writes_rationale_for_an_exception_and_replaces_an_old_one(root):
    out = root / "data/pages/testprogramm"
    out.mkdir(parents=True)
    (out / "rationale.json").write_text(json.dumps({"tldr": ["OLD"]}), encoding="utf-8")
    (root / "data/facts/testprogramm.json").write_text(json.dumps(fx.facts_all_unusable()),
                                                       encoding="utf-8")
    code, _ = command_build("testprogramm", FakeRunner(), root=root)
    assert code == 1
    data = json.loads((out / "rationale.json").read_text(encoding="utf-8"))
    assert "OLD" not in data["tldr"] and (out / "rationale.md").exists()
    assert str(data["sections"][0]).startswith("not run:")
    assert load_rationale("testprogramm", root / "data/pages")["status"] == "ok"
    assert json.loads((out / "report.json").read_text(encoding="utf-8"))["rationale_check"]["status"] == "pass"


def test_bad_input_writes_no_rationale(root):
    assert command_build("nope", FakeRunner(), root=root)[0] == 2
    assert not (root / "data/pages/nope").exists()


# ---------- code-reviewer findings (2026-12-02) ----------

def test_derived_text_does_not_whitelist_numbers(ctx, good):
    r = copy.deepcopy(good)
    r["tldr"][0] += " 4242 visits."
    r["derived"] = list(r["derived"]) + [{"value": 1, "what": "4242 is only in this text"}]
    assert status(check_rationale(r, fx.rationale_inputs_text(ctx))) == "fail"


def test_keyword_without_decision_id_gets_no_borrowed_reason(tmp_path):
    km = fx.keyword_map_with_decisions()
    km["keywords"][1].pop("decision_id")
    log = fx.decision_log() + [{**fx.decision_log()[-1], "id": None, "reason": "unrelated"}]
    ctx = fx.rationale_ctx(tmp_path, keyword_map=km, decisions=log)
    row = row_for(fx.rationale_for(ctx)["keywords"], keyword="Zugang")
    assert row["reason"].startswith("not run") and "unrelated" not in row["reason"]


def test_large_volume_is_written_in_full(tmp_path):
    ctx = fx.rationale_ctx(tmp_path, keyword_map=fx.keyword_map_with_decisions(volume=1234567))
    line = line_with(fx.rationale_for(ctx)["tldr"], "Testprogramm")
    assert "1234567" in line and "e+" not in line


def test_number_glued_to_a_unit_is_still_checked(ctx, good):
    r = copy.deepcopy(good)
    r["tldr"][0] += " 4242pts."
    assert status(check_rationale(r, fx.rationale_inputs_text(ctx))) == "fail"


def test_numbers_in_quoted_guideline_rows_are_not_flagged_but_others_are():
    from pipeline.build.rationale import check_rationale
    r = {"tldr": [], "keywords": [], "checks": [], "derived": [],
         "sections": [{"section": "cost", "why": "x",
                       "chosen": {"guidelines": ["none over 20 words"], "facts": []}}]}
    assert check_rationale(r, "").passed
    r["sections"][0]["why"] = "answers question 7"          # plant: a number from nowhere
    assert not check_rationale(r, "").passed

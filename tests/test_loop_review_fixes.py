"""Opus review of job 1 (6df6bc3): every fix has a planted case that failed before it.
M1 not-run is not a break; 1-8 and 13-15 of the review list; see transcripts/2026-12-06_job1_loop.md."""
import json

from pipeline.build import fix_loop as fl
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence
from tests.test_loop_conflicts import (ADMISSION, BAD_NUMBER_KW, GOOD_COST, GOOD_NO_KW, KEYWORDS,
                                       PRESSURE, DropsCoverage, conflicts, go, good,
                                       out_with, reviser_payloads)

CFG = fx.real_build_cfg()


# ---------- M1: a check that was not run in the base is not "broken" by running it ----------

def test_m1_a_hidden_unsupported_sentence_is_a_new_finding_not_a_break(tmp_path):
    """Round 1: a wrong price (hard gate, so the judge is not asked) and an unsupported
    admission sentence nobody has read yet. The price fix is kept; the sentence becomes a
    failure of the next round, flagged so the reviser can reach it."""
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)], reviser_outputs=[good()],
                        verdicts=[{4: "unsupported"}])           # s4 = the admission sentence
    res = go(runner, tmp_path, max_rounds=3)
    r2 = res["report"]["rounds"][1]
    assert r2["guard"]["keep"] is True and r2["guard"]["broke"] == []
    p = reviser_payloads(runner)[1]
    assert "rejected_attempt" not in p
    assert "admission" in p["flagged"]
    assert [v["id"] for v in p["failures"]["sentences"]] == ["s4"]
    assert "no_unsupported" in [g["name"] for g in p["failures"]["gates"]]


def test_m1_declared_cost_is_read_from_the_config():
    assert fl.cost("no_unsupported", CFG) == "llm" and fl.cost("numbers_in_facts", CFG) == "code"
    assert fl.cost("never_declared", CFG) == "code"


def test_m1_guard_skips_checks_the_base_could_not_run():
    g = fl.guard({"numbers_in_facts"}, {"no_unsupported"}, CFG, unknown={"no_unsupported"})
    assert g["keep"] and g["broke"] == [] and g["fixed"] == ["numbers_in_facts"]
    assert not fl.guard({"numbers_in_facts"}, {"no_unsupported"}, CFG)["keep"]     # known: a break


# ---------- 5: an unjudged round never passes judge checks from memory ----------

def test_5_an_unjudged_round_marks_the_judge_checks_not_run(tmp_path):
    res = go(FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)]), tmp_path, max_rounds=1)
    st = {g["name"]: g["status"] for g in res["report"]["rounds"][0]["gates"]}
    assert st["numbers_in_facts"] == "fail"
    for name in ("no_unsupported", "claims_cited", "tone_voice"):
        assert st[name] == "not_run", name


# ---------- 1: the other approach opens the head lines too ----------

def test_1_a_title_is_fixed_on_the_other_approach_round_and_it_is_released(tmp_path):
    new_title = {**good(), "title": "Testprogramm studieren: ein neuer Titel"}
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(PRESSURE), out_with(PRESSURE), new_title])
    res = go(runner, tmp_path)
    pays = reviser_payloads(runner)
    assert "try_other_approach" not in pays[1] and "try_other_approach" in pays[2]
    assert {"title", "meta_description"} <= set(pays[2]["flagged"])
    assert res["status"] == "auto_released" and "escalation" not in res["report"]
    assert res["page"]["title"] == "Testprogramm studieren: ein neuer Titel"


# ---------- 9: the waived path inside the loop ----------

def test_9_a_lower_check_is_dropped_on_the_other_approach_and_logged(tmp_path):
    log = tmp_path / "conflicts.jsonl"
    no_kw = with_sentence(out_with(BAD_NUMBER_KW), ADMISSION, text="Du kannst nach der Schule starten.")
    bad_patch = with_sentence(out_with(PRESSURE), ADMISSION, text="Du kannst mit Abitur starten.")
    runner = FakeRunner(writer_outputs=[no_kw], reviser_outputs=[bad_patch, bad_patch, good()])
    res = go(runner, tmp_path, conflicts_log=log)
    pays = reviser_payloads(runner)
    assert "keywords" in pays[1]["failures"] and "waived_checks" not in pays[1]["failures"]
    other = pays[2]["failures"]
    assert [w["check"] for w in other["waived_checks"]] and "keywords" not in other
    assert [g["name"] for g in other["gates"]] == ["numbers_in_facts"]
    dropped = [c for c in conflicts(log) if c.get("event") == "dropped_rule"]
    assert dropped and "keyword_fit" in dropped[0]["dropped"] and dropped[0]["because"] == ["tone_hard"]
    assert any(c.get("event") == "dropped_rule" for c in res["report"]["conflicts"])


# ---------- 2: waiving soft tone keeps the hard tone findings ----------

def test_2_waiving_tone_voice_keeps_the_du_and_pressure_findings():
    f = {"gates": [{"name": "tone_voice", "issues": ["Du: 'Sie'", "Plain words: 'x'"]},
                   {"name": "headings", "issues": ["h"]}], "readability": {"below_target": True},
         "sentences": [], "coverage": [], "diagnosis": []}
    split = {"hard": ["Du: 'Sie'"], "soft": ["Plain words: 'x'"]}
    got = fl.without_waived(f, ["tone_voice"], split)
    assert [g for g in got["gates"] if g["name"] == "tone_voice"][0]["issues"] == ["Du: 'Sie'"]
    got = fl.without_waived(f, ["tone_hard"], split)
    assert [g for g in got["gates"] if g["name"] == "tone_voice"][0]["issues"] == ["Plain words: 'x'"]
    got = fl.without_waived(f, ["tone_hard", "tone_voice"], split)
    assert "tone_voice" not in [g["name"] for g in got["gates"]]
    assert len(f["gates"]) == 2                                   # the input is never changed


# ---------- 3: the FAQ answers survive a patch ----------

def test_3_an_empty_faq_from_the_reviser_never_wipes_the_written_answers():
    base = {"title": "T", "meta_description": "M", "sections": [],
            "faq": [{"question": "Q", "sentences": [{"text": "A", "type": "fact", "fact_ids": ["f"]}]}]}
    for empty in ([], None):
        got = fl.merge(base, {"title": "T", "meta_description": "M", "sections": [], "faq": empty},
                       ["faq"])
        assert got["faq"] == base["faq"]


def test_3_the_reviser_gets_the_faq_questions_when_the_faq_is_flagged():
    page = {"title": "T", "meta_description": "M", "sections": [
        {"key": "faq", "sentences": [{"id": "s1", "text": "A"}]}, {"key": "why", "sentences": []}]}
    faq = [{"question": "Q", "sentences": [{"text": "A", "type": "fact", "fact_ids": ["f"]}]}]
    assert fl.partial_page(page, ["faq"], faq)["faq"] == faq
    assert "faq" not in fl.partial_page(page, ["why"], faq)
    assert "faq" not in fl.partial_page(page, ["faq"], None)


def test_3_a_faq_section_in_the_answer_is_not_added_as_a_page_section():
    base = {"title": "T", "meta_description": "M", "sections": [{"key": "why", "sentences": []}]}
    fix = {"title": "T", "meta_description": "M",
           "sections": [{"key": "faq", "sentences": [{"text": "x", "type": "fact", "fact_ids": []}]}],
           "faq": [{"question": "Q", "sentences": []}]}
    got = fl.merge(base, fix, ["faq"])
    assert [s["key"] for s in got["sections"]] == ["why"] and got["faq"] == fix["faq"]


# ---------- 6: improvement resets the oscillation count ----------

def _stub_steps(improved_rounds, trail):
    base = {"n": 1}

    def check(n, out, b):
        return {"n": n, "improved": n in improved_rounds}
    return fl.LoopSteps(
        write=lambda: {}, check=check, failing=lambda r: {"readability": {}},
        fresh=lambda r: {"agree": True}, finish=lambda r: {"status": "released"},
        revise=lambda n, b, f, h: trail.append((n, h["other"])) or {},
        guard=lambda n, b, r, f: (True, None),
        keep_best=lambda b, kind: {"status": "kept", "kind": kind, "n": b["n"]}), base


def test_6_a_slowly_improving_page_is_not_escalated_before_max_rounds():
    trail = []
    steps, _ = _stub_steps(set(range(2, 20)), trail)
    out = fl.run_loop(steps, 8)
    assert out["kind"] == "rounds" and not any(other for _, other in trail)


def test_6_the_same_failures_without_improvement_still_escalate():
    trail = []
    steps, _ = _stub_steps(set(), trail)
    out = fl.run_loop(steps, 8)
    assert out["kind"] == "oscillation" and [o for _, o in trail] == [False, True]


def test_6_standing_counts_failures_by_tier_then_the_score():
    a = fl.standing({"claims_cited"}, 90, CFG)
    b = fl.standing({"keyword_fit"}, 50, CFG)
    assert b < a                                                  # lower tier failing is better
    assert fl.standing({"keyword_fit"}, 60, CFG) < b              # same failures, higher score


# ---------- 7: the score never drops, also unjudged or with the fresh check open ----------

def test_7_worse_is_fewer_tiers_first_then_the_score():
    old = fl.standing({"readability"}, 80, CFG)
    assert fl.worse(fl.standing({"readability"}, 70, CFG), old)
    assert not fl.worse(fl.standing(set(), 70, CFG), old)         # fixes a check: score may drop
    assert fl.worse(fl.standing({"readability", "claims_cited"}, 99, CFG), old)


def test_7_with_the_fresh_check_open_a_lower_score_is_still_not_kept(tmp_path):
    reworded = with_sentence(good(), GOOD_COST, text="Regulär kostet das Fernstudium bei Dir 359 € monatlich.")
    runner = DropsCoverage(writer_outputs=[good()], reviser_outputs=[reworded],
                           verdicts=[{}, {3: "unsupported"}, {}, {}, {}])
    res = go(runner, tmp_path, max_rounds=2)
    r2 = res["report"]["rounds"][1]
    assert not res["report"]["fresh_checks"][0]["agree"]
    assert r2["score"]["total"] < res["report"]["rounds"][0]["score"]["total"]
    assert r2["guard"]["keep"] is False and "score" in r2["guard"]["reason"]


# ---------- 8: a reverted round leaves no side effects ----------

class ToneOnKeyword(FakeRunner):
    """The judge's second call finds a tone problem in the very words of a keyword."""

    def __call__(self, **kw):
        out = super().__call__(**kw)
        if out.get("sentences") is not None and self.count("judge") == 2:
            # a blocking kind: only a blocking finding can break a check and be reverted
            out["tone"] = [{"rule": "style", "kind": "unsupported_claim", "id": "s3",
                            "evidence": "359 € monatlich", "fix": "Sag es einfacher."}]
        return out


def test_8_a_reverted_round_leaves_no_skipped_keyword(tmp_path):
    km = fx.keyword_map_primary([fx.keyword_entry("monatlich", "section", section="cost")])
    runner = ToneOnKeyword(writer_outputs=[out_with(GOOD_NO_KW)], reviser_outputs=[good()])
    res = run(runner, tmp_path=tmp_path, keyword_map=km, max_rounds=2)
    r2 = res["report"]["rounds"][1]
    assert r2["guard"]["keep"] is False and "tone_hard" in r2["guard"]["broke"]
    assert res["report"]["keywords_skipped"] == []


# ---------- 13: what the stop says ----------

def test_13_a_code_owned_stop_is_not_no_progress_and_names_no_conflict(tmp_path):
    import copy
    from pipeline.build.loop import build_page
    cfg = copy.deepcopy(fx.build_cfg())
    cfg["diagnose"] = {"code_owned": ["numbers_in_facts"]}
    res = build_page(fx.PROGRAMME, fx.fact_doc(), FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)]),
                     settings=fx.settings(), build_cfg=cfg, models=fx.MODELS,
                     source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                     keyword_map=KEYWORDS)
    assert "no progress" not in res["report"]["stopped"] and "escalation" not in res["report"]


def test_13_a_conflict_whose_checks_are_no_longer_open_is_not_named(tmp_path):
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)], reviser_outputs=[out_with(GOOD_NO_KW)])
    res = go(runner, tmp_path)
    assert res["report"]["conflicts"], "round 2 kept a patch that broke the keyword"
    assert res["report"]["escalation"]["conflict"] is None        # numbers_in_facts is fixed now


# ---------- second Opus review (6461120) ----------

CAREER = "Du kannst in sozialen Einrichtungen beraten, betreuen und leiten."


class ToneFindings(FakeRunner):
    """The judge's k-th page call (not the fresh check) reports these tone findings."""

    def __init__(self, findings, on_call=1, **kw):
        super().__init__(**kw)
        self.findings, self.on_call = findings, on_call

    def __call__(self, **kw):
        out = super().__call__(**kw)
        if out.get("sentences") is not None and self.count("judge") == self.on_call:
            out["tone"] = [dict(f) for f in self.findings]
        return out


def test_mf1_an_unjudged_round_does_not_make_unread_sentences_unchanged(tmp_path):
    jargon = with_sentence(out_with(BAD_NUMBER_KW), CAREER, text="Ganzheitliche Kompetenzen und Synergien.")
    finding = {"rule": "no_pressure", "kind": "pressure", "id": "s5",     # sales words
               "evidence": "Ganzheitliche Kompetenzen", "fix": "Sag es einfacher."}
    runner = ToneFindings([finding], writer_outputs=[jargon], reviser_outputs=[good()])
    res = go(runner, tmp_path, max_rounds=2)
    r2 = res["report"]["rounds"][1]
    assert r2["judged"] is True
    st = {g["name"]: g["status"] for g in r2["gates"]}
    assert st["tone_voice"] == "fail", "the style finding on text the judge read first must stand"
    assert res["status"] == "exception"
    assert not r2["tone_sticky"]["sticky_dropped"]


def test_sf1_a_pressure_phrase_only_the_judge_finds_is_new_not_a_break(tmp_path):
    pressured = with_sentence(out_with(BAD_NUMBER_KW), CAREER, text="Unschlagbar günstig studieren.")
    finding = {"rule": "no_pressure", "id": "s5", "evidence": "Unschlagbar günstig",
               "fix": "Sag, was es kostet."}
    log = tmp_path / "c.jsonl"
    runner = ToneFindings([finding], writer_outputs=[pressured], reviser_outputs=[good()])
    res = go(runner, tmp_path, max_rounds=3, conflicts_log=log)
    r2 = res["report"]["rounds"][1]
    assert r2["guard"]["keep"] is True and r2["guard"]["broke"] == []
    assert res["report"]["conflicts"] == [] and not log.exists()
    p = reviser_payloads(runner)[1]
    tone = [g for g in p["failures"]["gates"] if g["name"] == "tone_voice"]
    assert tone and "Unschlagbar" in " ".join(tone[0]["issues"])
    assert "career" in p["flagged"]


def test_sf2_a_reverted_round_leaves_no_out_of_reach_note(tmp_path, monkeypatch):
    monkeypatch.setattr("pipeline.build.loop.readability_reach", lambda *a, **k: {"reachable": False})
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)], reviser_outputs=[out_with(PRESSURE)])
    res = go(runner, tmp_path, max_rounds=2)
    assert res["report"]["rounds"][1]["guard"]["keep"] is False
    assert "readability_out_of_reach" not in res["report"]


def test_sf3_a_reverted_faq_swap_and_tone_plain_cell_are_undone(tmp_path, monkeypatch):
    from pipeline.build import loop
    from tests.test_agent_fixes_tone import Q_ABI, _q, run_q
    seen_cells, real_route = [], loop.route_tone_cells

    def fake_swap(page, verdict, plan, pick, fails, unanswered, given, report, n, **_kw):
        report.setdefault("faq_swapped", []).append({"round": n})
        fails[f"q{n}"] = 1
        given["faq_facts"] = {f"Q{n}": []}

    def route(page, verdict, plain):
        seen_cells.append(dict(plain))
        plain[f"cell{len(seen_cells)}"] = "why"
        return real_route(page, verdict, plain)
    monkeypatch.setattr(loop, "_faq_swap", fake_swap)
    monkeypatch.setattr(loop, "route_tone_cells", route)
    qs = {"generated_at": "2026", "questions": [_q(1, Q_ABI, ["f_abitur"])]}
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(PRESSURE), good()])
    res = run_q(runner, tmp_path, qs, max_rounds=3)
    r = res["report"]["rounds"]
    assert r[1]["guard"]["keep"] is False
    assert [s["round"] for s in res["report"]["faq_swapped"]] == [1, 3]       # round 2 undone
    assert seen_cells[2] == {"cell1": "why"}                                  # round 3 saw no cell2
    assert "Q2" not in json.dumps(reviser_payloads(runner)[1])


def test_sf3_the_real_guard_sets_improved(tmp_path):
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(PRESSURE), good()])
    res = go(runner, tmp_path)
    g = [r["guard"] for r in res["report"]["rounds"][1:]]
    assert g[0]["keep"] is False and g[0]["improved"] is False       # reverted: not an improvement
    assert g[1]["keep"] is True and g[1]["improved"] is True         # fixed the hard gate
    same = out_with(BAD_NUMBER_KW)
    res = go(FakeRunner(writer_outputs=[same], reviser_outputs=[same]), tmp_path, max_rounds=2)
    assert res["report"]["rounds"][1]["guard"]["improved"] is False  # kept, nothing better


def _tone_gate(text):
    from pipeline.build.gates import check_tone_voice
    from pipeline.checks.text import load_glossary, load_rules
    html = f"<html lang='de'><body><main><p>{text}</p></main></body></html>"
    return check_tone_voice(html, load_rules(), load_glossary(), {"tone": []})


def test_sf3_tone_split_on_a_real_tone_gate():
    from pipeline.build.loop import _tone_split
    g = _tone_gate("Sie können Teilzeit 1 nutzen. Nur heute!")
    got = _tone_split(g, ("du", "no_pressure"))
    assert got["hard"] and all("Du" in i or "ressure" in i or "Sie" in i or "heute" in i
                               for i in got["hard"])
    assert got["soft"] and any("Teilzeit 1" in i for i in got["soft"])   # a code glossary rule
    assert len(got["hard"]) + len(got["soft"]) == len(g.issues)


def test_sf4_a_tone_split_that_cannot_be_matched_keeps_the_issues():
    from pipeline.build.loop import _tone_split

    class G:
        name, issues, input, status = "tone_voice", ["a", "b"], {"findings": [{"rule": "x"}]}, "fail"
        passed = False
    assert _tone_split(G(), ("du",)) == {"hard": ["a", "b"], "soft": []}

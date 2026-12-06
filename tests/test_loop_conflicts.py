"""The build loop with planted conflicts (job 1, the user 2026-12-06): one reviser call per round
that patches only the flagged sections, a regression guard after every patch, conflicts resolved
by priority (hard_gate > facts > style_guide > seo), oscillation, live progress, calls.
No real model: a FakeRunner (tests/test_build_loop.py). Every rule has a planted case."""
import json

from pipeline.util import read_yaml
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence

ROOT = fx.ROOT

PRICE = "Regulär kostet das Fernstudium 359 € im Monat."           # the fixture's price sentence
GOOD_COST = "Regulär kostet das Fernstudium 359 € monatlich."        # holds the keyword "monatlich"
BAD_NUMBER_KW = "Regulär kostet das Fernstudium 299 € monatlich."    # hard gate; keeps the keyword
GOOD_NO_KW = PRICE                                                    # no hard gate; no "monatlich"
PRESSURE = "Nur heute: Regulär kostet das Fernstudium 359 € monatlich."   # fixes the number, breaks no_pressure
ADMISSION = "Du kannst mit Abitur oder Fachabitur starten."
KEYWORDS = fx.keyword_map_primary([fx.keyword_entry("monatlich", "cost")])   # only in this sentence


def out_with(text):
    return with_sentence(fx.good_writer_output(), PRICE, text=text)


def good():
    """Passes every check under KEYWORDS."""
    return out_with(GOOD_COST)


def go(runner, tmp_path, **kw):
    return run(runner, tmp_path=tmp_path, keyword_map=KEYWORDS, **kw)


def reviser_payloads(runner):
    return [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"]


def judge_payloads(runner):
    return [json.loads(c["user"]) for c in runner.calls if c["role"] == "judge"]


def conflicts(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


# ---------- the settings the user asked for ----------

def test_max_rounds_is_ten_more_rounds_are_fine():
    assert read_yaml(ROOT / "config" / "settings.yaml")["max_rounds"] == 10


# ---------- one reviser call per round, only the flagged section ----------

def test_the_reviser_gets_only_the_flagged_section_and_everything_else_stays(tmp_path):
    sneaky = with_sentence(out_with(GOOD_COST), ADMISSION, text="Du brauchst kein Abitur.")
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)], reviser_outputs=[sneaky])
    res = go(runner, tmp_path)
    p = reviser_payloads(runner)[0]
    assert [s["key"] for s in p["page"]["sections"]] == ["cost"]
    assert p["flagged"] == ["cost"] and runner.count("reviser") == 1
    texts = [s["text"] for sec in res["page"]["sections"] for s in sec["sentences"]]
    assert GOOD_COST in texts and ADMISSION in texts             # fixed, others untouched
    assert "Du brauchst kein Abitur." not in texts               # planted: an unflagged edit
    assert res["report"]["calls"] == {"writer": 1, "reviser": 1, "judge": 2, "fresh_check": 1} \
        or res["report"]["calls"]["reviser"] == 1


def test_the_report_lists_failures_by_priority_and_what_must_keep_passing(tmp_path):
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)])
    go(runner, tmp_path)
    f = reviser_payloads(runner)[0]["failures"]
    assert f["priority"][0] == {"check": "numbers_in_facts", "tier": "hard_gate"}
    assert "keep_passing" in f and "numbers_in_facts" not in f["keep_passing"]


# ---------- the judge: after code checks, only when no hard gate failed, only changed text ----------

def test_a_hard_gate_failing_in_code_keeps_the_judge_out_of_the_round(tmp_path):
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)])
    res = go(runner, tmp_path)
    r1, r2 = res["report"]["rounds"][:2]
    assert r1["judged"] is False and "numbers_in_facts" in r1["judge_scope"]["skipped"]
    assert r2["judged"] is True
    assert res["report"]["calls"]["judge"] == 1       # round 2 only (round 1 never asked)


def test_planted_a_hard_gate_that_never_gets_fixed_never_costs_a_judge_call(tmp_path):
    bad = out_with(BAD_NUMBER_KW)
    runner = FakeRunner(writer_outputs=[bad], reviser_outputs=[bad])
    res = go(runner, tmp_path)
    assert res["status"] == "exception"
    assert res["report"]["calls"]["judge"] == 0 and runner.count("judge") == 0


def test_after_a_patch_the_judge_reads_only_the_changed_sentences(tmp_path):
    reworded = with_sentence(good(), GOOD_COST,
                             text="Regulär kostet das Fernstudium bei Dir 359 € monatlich.")
    runner = FakeRunner(writer_outputs=[good()], reviser_outputs=[reworded],
                        verdicts=[{3: "partly"}, {}])
    res = go(runner, tmp_path)
    first, second = judge_payloads(runner)[:2]
    assert first.get("partial") is None and len(first["sentences"]) > len(second["sentences"])
    assert second["partial"] is True
    assert {s["section"] for s in second["sentences"] if s["section"] != "head"} == {"cost"}
    assert res["status"] == "auto_released"


def test_a_patch_that_changes_no_text_costs_no_judge_call(tmp_path):
    same = good()
    runner = FakeRunner(writer_outputs=[same], reviser_outputs=[same], verdicts=[{3: "partly"}, {}])
    res = go(runner, tmp_path)
    assert res["report"]["rounds"][1]["judge_scope"]["call"] is False
    # round 1 judged the whole page; the fresh check (always whole) is the only other call
    assert res["report"]["calls"]["judge"] == 1


# ---------- the regression guard ----------

def test_a_patch_that_fixes_a_hard_gate_but_breaks_a_lower_check_is_kept_and_logged(tmp_path):
    log = tmp_path / "data" / "conflicts.jsonl"
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(GOOD_NO_KW), good()])
    res = go(runner, tmp_path, conflicts_log=log)
    assert res["status"] == "auto_released"
    r2 = res["report"]["rounds"][1]
    assert r2["guard"]["keep"] is True and r2["guard"]["top"] == "numbers_in_facts"
    broke = r2["guard"]["broke"]
    assert broke and all(b in ("keyword_fit", "keyword_minimum", "keyword_placement") for b in broke)
    got = conflicts(log)
    assert any(c["fixed"] == "numbers_in_facts" and c["broke"] in broke and c["result"] == "kept"
               for c in got)
    assert res["report"]["conflicts"], "the report keeps the pair too"
    # the broken (lower) check went on the next round's list and was fixed there
    assert "keyword_fit" in [x["check"] for x in reviser_payloads(runner)[1]["failures"]["priority"]]
    assert res["report"]["passed_round"] == 3


def test_a_patch_that_breaks_a_hard_gate_is_reverted_and_the_retry_names_it(tmp_path):
    log = tmp_path / "conflicts.jsonl"
    runner = FakeRunner(writer_outputs=[out_with(GOOD_NO_KW)],
                        reviser_outputs=[out_with(BAD_NUMBER_KW), good()])
    res = go(runner, tmp_path, conflicts_log=log)
    assert res["status"] == "auto_released"
    r2 = res["report"]["rounds"][1]
    assert r2["guard"]["keep"] is False and "numbers_in_facts" in r2["guard"]["broke"]
    assert "numbers_in_facts" in r2["rejected"]
    first, retry = reviser_payloads(runner)
    assert "rejected_attempt" not in first
    assert retry["rejected_attempt"]["broke"] == ["numbers_in_facts"]
    assert retry["rejected_attempt"]["issues"][0]["check"] == "numbers_in_facts"
    # the retry revises the page BEFORE the broken patch: its cost sentence has no 299 €
    assert "299" not in json.dumps(retry["page"])
    assert any(c["result"] == "reverted" and c["broke"] == "numbers_in_facts" for c in conflicts(log))
    assert res["report"]["passed_round"] == 3


def test_planted_a_revert_never_keeps_the_page_that_broke_a_hard_gate(tmp_path):
    res = go(FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(PRESSURE)]), tmp_path)
    texts = [s["text"] for sec in res["page"]["sections"] for s in sec["sentences"]]
    assert PRESSURE not in texts and BAD_NUMBER_KW in texts       # the page before the patch
    assert res["status"] == "exception"


def test_a_patch_that_fixes_a_lower_check_and_breaks_a_higher_one_is_reverted(tmp_path):
    """The style guide (readability, weak sections) outranks keywords (seo): a keyword patch
    that wrecks the reading level is reverted, and the retry names what it broke."""
    long = ("Regulär kostet das Fernstudium 359 € monatlich und dieses Fernstudium bietet "
            "außerordentlich umfangreiche zielgruppenspezifische Weiterbildungsmöglichkeiten "
            "hinsichtlich sämtlicher Studienorganisationsangelegenheiten.")
    runner = FakeRunner(writer_outputs=[out_with(GOOD_NO_KW)],
                        reviser_outputs=[out_with(long), good()])
    res = go(runner, tmp_path)
    r2 = res["report"]["rounds"][1]
    style = {"readability", "weak_sections", "tone_voice"}
    assert r2["guard"]["keep"] is False and set(r2["guard"]["broke"]) <= style \
        and r2["guard"]["broke"]
    assert set(reviser_payloads(runner)[1]["rejected_attempt"]["broke"]) <= style


# ---------- oscillation: another approach first, escalate only after it ----------

def test_the_same_failures_again_get_another_approach_and_only_then_an_escalation(tmp_path):
    # every patch fixes the number and breaks no_pressure (both hard gates): reverted every time
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(PRESSURE)])
    res = go(runner, tmp_path)
    pays = reviser_payloads(runner)
    assert len(pays) == 3                  # the patch, a plain retry naming it, another approach
    assert "try_other_approach" not in pays[0] and "rejected_attempt" not in pays[0]
    assert pays[1]["rejected_attempt"]["broke"] == ["tone_hard"]
    assert "try_other_approach" not in pays[1]                    # the retry comes first
    assert "try_other_approach" in pays[2] and pays[2]["rejected_attempt"]
    assert len(pays[2]["page"]["sections"]) > 1                   # another section is open to it
    assert res["status"] == "exception"
    esc = res["report"]["escalation"]
    assert "numbers_in_facts" in esc["open"] and esc["conflict"]["broke"] == "tone_hard"
    assert "no progress" in res["report"]["stopped"]
    card = res["report"]["stop_card"]
    assert card and card["conflict"]["broke"] == "tone_hard"
    assert {o["check"] for o in card["open"]} >= {"numbers_in_facts"} and all(
        o["action"] for o in card["open"])


def test_a_hard_gate_conflict_that_resolves_on_the_other_approach_is_not_escalated(tmp_path):
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(PRESSURE), good()])
    res = go(runner, tmp_path)
    pays = reviser_payloads(runner)
    assert "try_other_approach" not in pays[1] and res["status"] == "auto_released"
    assert "escalation" not in res["report"]


def test_a_patch_that_changes_nothing_escalates_too_and_keeps_the_best_page(tmp_path):
    page = out_with(BAD_NUMBER_KW)
    res = go(FakeRunner(writer_outputs=[page], reviser_outputs=[page]), tmp_path)
    assert res["status"] == "exception"
    kept = res["report"]["rounds"][res["report"]["kept_round"] - 1]
    assert kept["failed"] == res["report"]["rounds"][0]["failed"]   # never worse than round 1
    assert len(res["report"]["rounds"]) == 3


class DropsCoverage(FakeRunner):
    """The judge finds the changed section only partly answers its question from round 2 on."""

    def __call__(self, **kw):
        self.coverage = "partly" if self.count("judge") >= 1 else "yes"
        return super().__call__(**kw)


def test_planted_a_score_that_drops_is_not_kept(tmp_path):
    """Same failing checks, a lower score: the patch is reverted ("the score never drops")."""
    reworded = with_sentence(out_with(GOOD_NO_KW), PRICE,
                             text="Regulär kostet das Fernstudium bei Dir 359 € im Monat.")
    runner = DropsCoverage(writer_outputs=[out_with(GOOD_NO_KW)], reviser_outputs=[reworded])
    res = go(runner, tmp_path, max_rounds=2)
    r1, r2 = res["report"]["rounds"][:2]
    assert r1["failed"] == r2["failed"] and r2["score"]["total"] < r1["score"]["total"]
    assert r2["guard"]["keep"] is False and "score" in r2["guard"]["reason"]
    texts = [s["text"] for sec in res["page"]["sections"] for s in sec["sentences"]]
    assert GOOD_NO_KW in texts and "Regulär kostet das Fernstudium bei Dir 359 € im Monat." not in texts


def test_only_checks_built_by_code_left_means_no_reviser_call(tmp_path):
    """headings / page_design / one_primary_cta are built by code from config (diagnose.code_owned):
    the reviser can't change them, so a page failing only those stops without a call."""
    import copy
    from pipeline.build.loop import build_page
    cfg = copy.deepcopy(fx.build_cfg())
    cfg["diagnose"] = {"code_owned": ["numbers_in_facts"]}       # pretend: code-built
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)], reviser_outputs=[good()])
    res = build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(),
                     build_cfg=cfg, models=fx.MODELS, source_urls=fx.make_sources(tmp_path),
                     sources_cfg=fx.SOURCES_CFG, keyword_map=KEYWORDS)
    assert runner.count("reviser") == 0
    assert res["status"] == "exception" and "built by code" in res["report"]["stopped"]


# ---------- a stop that is not an escalation ----------

def test_rounds_ran_out_keeps_the_best_page(tmp_path):
    bad = out_with(BAD_NUMBER_KW)
    res = go(FakeRunner(writer_outputs=[bad], reviser_outputs=[bad]), tmp_path,
              max_rounds=1)
    assert res["report"]["stopped"] == "rounds ran out (1)"
    assert "escalation" not in res["report"]


# ---------- live progress per check and patch ----------

def test_progress_names_each_check_and_what_happened_to_each_patch(tmp_path):
    seen = []
    runner = FakeRunner(writer_outputs=[out_with(GOOD_NO_KW)],
                        reviser_outputs=[out_with(BAD_NUMBER_KW), good()])
    go(runner, tmp_path, on_round=seen.append)
    events = [s["check_event"] for s in seen if "check_event" in s]
    assert "code_checks_done" in events and "judge_running" in events
    assert "patch_reverted" in events and "patch_kept" in events
    done = [s for s in seen if s.get("check_event") == "code_checks_done"]
    assert any(s["checks"].get("numbers_in_facts") == "failed" for s in done)
    reverted = next(s for s in seen if s.get("check_event") == "patch_reverted")
    assert reverted["checks"]["patch"] == "reverted"
    starts = [s for s in seen if "check_event" not in s]
    assert [s["round"] for s in starts] == [1, 2, 3]
    assert all({"round", "max_rounds", "agent", "fixing", "open"} <= set(s) for s in seen)


def test_the_fresh_check_shows_in_the_progress(tmp_path):
    seen = []
    go(FakeRunner(writer_outputs=[good()]), tmp_path, on_round=seen.append)
    events = [s["check_event"] for s in seen if "check_event" in s]
    assert events[-2:] == ["fresh_check_running", "fresh_check_done"]


# ---------- the conflicts log is only written where the caller says ----------

def test_no_conflicts_file_without_a_path(tmp_path):
    runner = FakeRunner(writer_outputs=[out_with(BAD_NUMBER_KW)],
                        reviser_outputs=[out_with(GOOD_NO_KW), good()])
    res = go(runner, tmp_path)
    assert res["report"]["conflicts"] and not (tmp_path / "data").exists()

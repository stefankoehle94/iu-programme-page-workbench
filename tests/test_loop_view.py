"""The release loop shown to the user (the user: "is the loop properly shown and explain to the
users whats going on?" → "Yes, build it", 2026-12-03). From Build's report fields: rounds
(failed / fixed / new / rejected / fresh-check findings), research per missing fact, the fresh
check, report.stopped, report.stop_card, readability prose_score vs prose_score_all_words, and a
live progress file. A field the report lacks says "not recorded"; nothing is guessed."""
from app import loop_view as lv

CFG = {"checks": {"tone_voice": {"label": "Tone & voice", "members": ["tone_voice"]},
                  "numbers_in_facts": {"label": "Numbers come from facts", "members": ["numbers_in_facts"]}}}


def _round(n, failed, rejected=None, agent=None):
    return {"round": n, "agent": agent or ("writer" if n == 1 else "reviser"), "failed": failed,
            "rejected": rejected, "score": {"total": 80 + n}}


REP = {"status": "exception", "stopped": "no progress in 2 rounds after round 2",
       "rounds": [_round(1, ["tone_voice", "numbers_in_facts"]), _round(2, ["tone_voice"]),
                  _round(3, ["tone_voice", "seo"], rejected="adds an unbacked claim (claims_cited)"),
                  _round(4, ["tone_voice"])],
       "fresh_checks": [{"round": 4, "agree": False, "findings": ["s3: unsupported: no fact"]}],
       "fresh_check": {"round": 4, "agree": False, "findings": ["s3: unsupported: no fact"]},
       "stop_card": {"title": "Not released", "stopped": "no progress in 2 rounds after round 2",
                     "rounds": [], "routes": {"tone_voice": "reviser"},
                     "action": {"label": "Edit the style rule", "button": "edit_rule",
                                "for": "tone_voice", "why": "1 round did not fix it"}}}


def test_stop_sentence_in_plain_words():
    assert lv.stop_sentence(REP) == "Stopped after round 4: 2 rounds without progress"
    assert lv.stop_sentence({"status": "exception", "stopped": "rounds ran out (6)",
                             "rounds": [{}] * 6}) == "Stopped: 6 rounds used"
    assert lv.stop_sentence({"status": "auto_released", "passed_round": 3,
                             "rounds": [{}] * 3}) == "Released after 3 rounds"


def test_plant_unknown_stop_reason_is_shown_as_is_and_missing_is_not_recorded():
    assert lv.stop_sentence({"status": "exception", "stopped": "weird", "rounds": [{}]}) == "Stopped: weird"
    assert lv.stop_sentence({"status": "exception", "rounds": [{}]}) == "Why it stopped: not recorded"


def test_round_lines_name_failed_fixed_new_rejected_and_fresh_check():
    lines = lv.round_lines(REP, CFG)
    assert lines[0] == "Round 1 · writer · failed: Tone & voice, Numbers come from facts"
    assert lines[1] == "Round 2 · reviser · failed: Tone & voice · fixed: Numbers come from facts"
    assert "newly failing: Basic SEO items" in lines[2] and "rejected: adds an unbacked claim" in lines[2]
    assert "fresh check: 1 finding" in lines[3]


def test_plant_round_without_failed_list_says_not_recorded():
    assert lv.round_lines({"rounds": [{"round": 1}]}, CFG) == ["Round 1 · agent not recorded · failed: not recorded"]


def test_research_lines_per_missing_fact():
    res = {"results": {"state_recognition": {"status": "needs_hand_save", "reason": "site blocks robots"},
                       "price": {"status": "found", "fact_ids": ["f1"]},
                       "duration": {"status": "not_found"}}}
    lines = lv.research_lines(res, {"state_recognition": "Staatliche Anerkennung", "price": "Preis"})
    assert lines == ["Staatliche Anerkennung: needs you (site blocks robots)", "Preis: found",
                     "duration: not found"]
    assert lv.research_lines(None, {}) == []


def test_fresh_check_verdict():
    assert lv.fresh_line(REP) == "Fresh check (a new reader, round 4): disagrees · 1 finding"
    assert lv.fresh_line({"fresh_check": {"round": 2, "agree": True, "findings": []}}) == \
        "Fresh check (a new reader, round 2): agrees"
    assert lv.fresh_line({}) == "Fresh check: not recorded"


def test_readability_shows_both_numbers():
    rnd = {"readability": {"prose_score": 58.04, "prose_score_all_words": 45.2}}
    assert lv.readability_line(rnd, 60) == "Readability 58 (with fixed terms: 45) · target 60"
    assert lv.readability_line({}, 60) == "Readability: not recorded · target 60"


def test_progress_line_from_the_progress_file():
    p = {"round": 2, "max_rounds": 6, "agent": "reviser", "fixing": ["tone_voice", "readability"], "open": 3}
    assert lv.progress_line(p, CFG) == "Round 2 of 6 · reviser fixing Tone & voice, Readability · 3 checks still open"


def test_plant_no_progress_file_never_guesses_a_round():
    assert lv.progress_line(None, CFG) is None
    assert lv.progress_line({"done": True}, CFG) is None
    assert lv.progress_line({"round": 2}, CFG) == "Round 2 of not recorded · agent not recorded"


def test_stop_card_context_has_the_four_parts_and_one_action():
    c = lv.stop_card_context(REP, "Soziale Arbeit", CFG)
    assert c["about"] == "Soziale Arbeit · overview page"
    assert c["why_not"] == "Stopped after round 4: 2 rounds without progress · Tone & voice: 1 round did not fix it"
    assert c["ways"] == ["Edit the style rule: for Tone & voice"]
    assert c["tried"][0].startswith("Round 1")


from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: E402,F401


def _plant(root, **extra):
    import json
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep.update(extra)
    (page / "report.json").write_text(json.dumps(rep))


def test_plant_stop_card_renders_once_and_replaces_the_run_card(root):  # noqa: F811
    """PLANT: with report.stop_card, the old run card (hard_fail_3x) is not shown again."""
    _plant(root, stopped="no progress in 2 rounds after round 0",
           open_checks=[{"name": "keyword_minimum", "status": "fail", "owner": "keywords",
                         "accept_evidence": {"check": "keyword_minimum", "inputs": "fp"},
                         "user_action": {"label": "Accept the missing keywords as skipped",
                                         "button": "accept_keyword_skip"}}],
           stop_card={"title": "Not released", "stopped": "x", "rounds": [], "routes": {},
                      "action": {"label": "Accept the missing keywords as skipped",
                                 "button": "accept_keyword_skip", "for": "keyword_minimum",
                                 "why": "2 keywords have no backing fact"}})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    t = _text(at)
    assert t.count("wb-tag-needs'>Not released<") == 1
    assert "Keyword minimum still failing after 3 rounds" not in t      # the old run card is gone
    assert "Stopped after round 2: 2 rounds without progress" in t
    prim = [b for b in at.button if b.proto.type == "primary"]
    assert [b.key for b in prim] == ["stop-card"]


def test_plant_missing_loop_fields_say_not_recorded(root):  # noqa: F811
    """PLANT: an older report without stopped / fresh check / readability invents nothing."""
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    label = next(e.proto.label for e in at.expander if e.proto.label.startswith("What the agents did"))
    assert label.endswith("Why it stopped: not recorded")
    t = _text(at)
    assert "Fresh check: not recorded" in t and "Readability: not recorded" in t


def test_live_progress_line_in_the_run_panel(root, monkeypatch):  # noqa: F811
    import json
    from streamlit.testing.v1 import AppTest
    from app import data as appdata
    from tests.test_sixth_programme import MAIN
    monkeypatch.setattr(appdata, "run_status", lambda runs, kind: {
        "running": True, "log": "raw", "exit_code": None})
    (root / "data/pages" / SLUG / "progress.json").write_text(json.dumps(
        {"round": 2, "max_rounds": 6, "agent": "reviser", "fixing": ["tone_voice"], "open": 3}))
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"], at.query_params["page"] = "workspace", SLUG
    at.session_state[f"_watch_rebuild-{SLUG}__overview"] = True
    at.run()
    assert not at.exception, at.exception
    t = _text(at) + "\n".join(i.proto.body for i in at.info)
    assert "Round 2 of 6 · reviser fixing Tone & voice · 3 checks still open" in t


def test_plant_stop_round_comes_from_the_stop_text_not_the_round_count():
    """PLANT (review): stalled at round 4, the loop went on to round 6: say round 4."""
    rep = {"status": "exception", "stopped": "no progress in 2 rounds after round 2", "rounds": [{}] * 6}
    assert lv.stop_sentence(rep) == "Stopped after round 4: 2 rounds without progress"
    assert lv.stop_sentence({"status": "exception", "stopped": "no progress in 2 rounds", "rounds": []}) \
        == "Stopped (round not recorded): 2 rounds without progress"


def test_the_escalation_stop_and_the_live_check_line_are_plain_words():
    rep = {"status": "exception", "rounds": [{}] * 4,
           "stopped": "no progress: the same failures again after another approach "
                      "(numbers_in_facts, keyword_fit)"}
    assert lv.stop_sentence(rep) == ("Stopped after round 4: the same failures again after "
                                     "another approach (numbers_in_facts, keyword_fit)")
    p = {"round": 3, "max_rounds": 10, "agent": "reviser", "fixing": [], "open": 2,
         "check_event": "patch_reverted"}
    assert lv.progress_line(p, CFG).endswith("2 checks still open · patch reverted: it broke a check")
    assert lv.progress_line({**p, "check_event": "nothing_known"}, CFG).endswith("2 checks still open")


def test_rejected_list_is_plain_text():
    lines = lv.round_lines({"rounds": [{"round": 1, "agent": "writer", "failed": [],
                                        "rejected": ["a", "b"]}]}, CFG)
    assert lines[0].endswith("rejected: a, b")


def test_plant_readability_never_borrows_another_rounds_score():
    rep = {"kept_round": 9, "rounds": [{"round": 1, "readability": {"prose_score": 70}}]}
    assert lv.kept_round(rep) is None


def test_research_says_when_it_ran():
    assert lv.research_title({"at": "2026-12-03T10:00:00Z"}, "today 10:00") == \
        "Latest research for missing facts (ran today 10:00)"
    assert lv.research_title({}, None) == "Latest research for missing facts (time not recorded)"


def test_plant_accept_from_the_stop_card_records_the_code_check(root):  # noqa: F811
    """PLANT (review): the accept is logged on check:<action.for> with the open item's evidence."""
    import json
    _plant(root, stopped="rounds ran out (6)",
           open_checks=[{"name": "keyword_minimum", "status": "fail", "owner": "keywords",
                         "why_not_fixed": "2 keywords", "accept_evidence": {"check": "keyword_minimum", "inputs": "fp1"},
                         "user_action": {"label": "Accept the missing keywords as skipped", "button": "accept_keyword_skip"}}],
           stop_card={"title": "Not released", "stopped": "x", "rounds": [], "routes": {},
                      "action": {"label": "Accept the missing keywords as skipped",
                                 "button": "accept_keyword_skip", "for": "keyword_minimum", "why": "2 keywords"}})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    next(b for b in at.button if b.key == "stop-card").click().run()
    logs = [json.loads(x) for x in (root / f"data/decisions/{SLUG}.jsonl").read_text().splitlines()]
    acc = [d for d in logs if d.get("action") == "accept" and d.get("who") == "user"][-1]
    assert acc["subject"] == "check:keyword_minimum"
    assert acc["evidence"]["inputs"] == "fp1" and acc["evidence"]["page"] == f"{SLUG}__overview"


def test_plant_disabled_stop_action_does_not_hold_the_primary(root):  # noqa: F811
    """PLANT (review): accept_gap without an open gap is disabled; another button leads."""
    _plant(root, stopped="rounds ran out (6)",
           stop_card={"title": "Not released", "stopped": "x", "rounds": [], "routes": {},
                      "action": {"label": "Accept as gap", "button": "accept_gap", "for": "top_facts"}})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    prim = [b for b in at.button if b.proto.type == "primary" and not b.disabled]
    assert len(prim) == 1 and not prim[0].key.startswith("stop-card")


def test_progress_pseudo_names_and_open_null():
    """Build pages' progress.json: fixing may hold partly_backed / readability / fresh_check;
    open is null in round 1; a done file shows no round."""
    p = {"round": 1, "max_rounds": 6, "agent": "writer", "fixing": [], "open": None}
    assert lv.progress_line(p, CFG) == "Round 1 of 6 · writer"
    p = {"round": 3, "max_rounds": 6, "agent": "reviser",
         "fixing": ["partly_backed", "readability", "fresh_check"], "open": 2}
    assert lv.progress_line(p, CFG) == ("Round 3 of 6 · reviser fixing partly backed sentences, "
                                        "Readability, the fresh check's findings · 2 checks still open")
    assert lv.progress_line({"done": True, "status": "exception", "rounds": 4}, CFG) is None


def test_contract_build_writer_and_workbench_reader(tmp_path):
    """Build's write_progress → the Workbench's live line (same keys, same file)."""
    import json
    from pipeline.build.command import write_progress
    f = tmp_path / "progress.json"
    write_progress(f, {"round": 2, "max_rounds": 6, "agent": "reviser",
                       "fixing": ["tone_voice", "partly_backed"], "open": 3})
    line = lv.progress_line(json.loads(f.read_text()), CFG)
    assert line == "Round 2 of 6 · reviser fixing Tone & voice, partly backed sentences · 3 checks still open"
    write_progress(f, {"done": True, "status": "exception", "rounds": 4})
    assert lv.progress_line(json.loads(f.read_text()), CFG) is None


def test_the_stop_card_context_names_the_conflict_and_each_open_check_escaped():
    from app import exception_view
    rep = {**REP, "stop_card": {**REP["stop_card"],
                                "conflict": {"fixed": "numbers_in_facts", "broke": "<b>tone_hard</b>"},
                                "open": [{"check": "tone_voice", "action": {"label": "Edit <i>the rule"}}]}}
    ctx = lv.stop_card_context(rep, "X", CFG)
    assert "Numbers come from facts" in ctx["conflict"] and "tone hard" in ctx["conflict"]
    assert ctx["open"] == ["Tone & voice: Edit <i>the rule"]
    html = exception_view.card_html({**ctx, "recommendation": "r", "why_lines": ["w"]})
    assert "<b>tone hard" not in html and "&lt;b&gt;tone hard" in html
    assert "<i>the rule" not in html and "Edit &lt;i&gt;the rule" in html
    assert lv.stop_card_context(REP, "X", CFG)["conflict"] is None

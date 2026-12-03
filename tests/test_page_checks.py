"""Per-page checks as PR-style rows and the page tree (Part 1 step 5, approved by the user via
Control 2026-12-02). Every check on every page, Lighthouse included; a failing check shows as
failing, one that didn't run shows "not run", never as passed."""
import json

import pytest

from app.page_checks import check_rows


def _gate(name, status, kind="gate", issues=(), checked=""):
    return {"name": name, "kind": kind, "status": status, "passed": status == "pass",
            "issues": list(issues), "checked": checked}


REPORT = {"status": "exception", "kept_round": 2, "rounds": [
    {"gates": [_gate("keyword_minimum", "fail", issues=["66.7 % < 75 %"]), _gate("price_label", "fail")]},
    {"gates": [_gate("keyword_minimum", "fail", issues=["66.7 % < 75 %"], checked="12 keywords"),
               _gate("price_label", "pass", checked="price sentences"),
               _gate("external_framing", "not_run", issues=["not run: no such sentence"]),
               _gate("readability", "fail", kind="score", issues=["54.2 < 60"])]}]}


def _rows(rep=REPORT, lh=None):
    return {r["name"]: r for r in check_rows(rep, lh, {"form_factors": ["mobile"], "categories": ["seo"],
                                                       "thresholds": {"seo": 0.9, "lcp_ms": 2500,
                                                                      "cls": 0.1, "tbt_ms": 200}})}


def test_failing_gate_is_a_failing_row_with_why_history_and_next():
    r = _rows()["keyword_minimum"]
    assert r["status"] == "fail" and r["why"] == "66.7 % < 75 %" and r["checked"] == "12 keywords"
    assert r["history"] == ["round 1: fail", "round 2: fail"]
    assert "held back" in r["next"]


def test_fixed_check_shows_its_fix_in_history():
    r = _rows()["price_label"]
    assert r["status"] == "pass" and r["history"] == ["round 1: fail", "round 2: pass"]


def test_plant_check_that_did_not_run_reads_not_run():
    """PLANT: a not-run check must never read as passed."""
    r = _rows()["external_framing"]
    assert r["status"] == "not_run" and "never counted as a pass" in r["next"]


def test_score_check_failing_is_a_note_not_a_block():
    r = _rows()["readability"]
    assert r["status"] == "note" and "doesn't block" in r["next"]


def test_plant_lighthouse_missing_is_a_not_run_row():
    """PLANT: every check runs on every page, Lighthouse included; no result = not run."""
    r = _rows()["lighthouse"]
    assert r["status"] == "not_run" and "no Lighthouse result" in r["why"]


def test_order_failed_then_not_run_then_notes_then_passed():
    names = [r["name"] for r in check_rows(REPORT, None, {})]
    st = [_rows()[n]["status"] for n in names]
    assert st == sorted(st, key=["fail", "not_run", "note", "pass"].index)


def test_plant_no_report_is_one_not_run_row_never_empty():
    """PLANT: a page without a build report showed no checks at all (looked clean)."""
    rows = check_rows(None, None, {})
    assert [r["status"] for r in rows] == ["not_run", "not_run"]      # build checks + Lighthouse
    assert "no build report" in rows[0]["why"]


def test_plant_kept_round_without_gates_is_not_run():
    rows = check_rows({"kept_round": 1, "rounds": [{"diagnosis": []}]}, None, {})
    assert rows[0]["status"] == "not_run" and "no check results" in rows[0]["why"]










def test_score_notes_from_the_diagnosis_show_too():
    rep = {"kept_round": 1, "rounds": [{"gates": [_gate("du", "pass")], "diagnosis": [
        {"kind": "score", "name": "readability", "cause": "readability 54.2 < target 60"},
        {"kind": "gate", "name": "du", "cause": "x"}]}]}
    r = {r["name"]: r for r in check_rows(rep, None, {})}["readability"]
    assert r["status"] == "note" and r["why"] == "readability 54.2 < target 60"








def test_check_title_skips_a_code_name_repeated_as_checked():
    rows = {r["name"]: r for r in check_rows({"kept_round": 1, "rounds": [{"gates": [
        _gate("links", "pass", checked="links")]}]}, None, {})}
    assert rows["links"]["checked"] == ""


def test_plant_score_check_history_says_note_not_fail():
    """PLANT (review): a score check's history read 'round 2: fail' as if it blocked the page."""
    rep = {"kept_round": 1, "rounds": [{"gates": [_gate("readability", "fail", kind="score")]}]}
    r = {r["name"]: r for r in check_rows(rep, None, {})}["readability"]
    assert r["history"] == ["round 1: score note"]


def test_plant_evidence_string_is_not_split_into_letters():
    rep = {"kept_round": 1, "rounds": [{"gates": [{**_gate("du", "fail"), "hits": "Sie steht"}]}]}
    assert {r["name"]: r for r in check_rows(rep, None, {})}["du"]["evidence"] == ["Sie steht"]


def test_recheck_results_replace_the_build_statuses_history_stays():
    rc = {"checked_at": "2026-12-02T21:00:00Z", "page_sha256": "abc", "checks": [
        {"name": "keyword_minimum", "kind": "gate", "status": "pass", "issues": []},
        {"name": "lighthouse", "kind": "score", "status": "not_run", "issues": ["no Chrome"]}]}
    rows = {r["name"]: r for r in check_rows(REPORT, None, {}, recheck=rc, page_sha256="abc")}
    assert rows["keyword_minimum"]["status"] == "pass"
    assert rows["keyword_minimum"]["history"][-1] == "re-check: pass"
    assert rows["lighthouse"]["status"] == "not_run" and "no Chrome" in rows["lighthouse"]["why"]


def test_plant_recheck_of_an_older_page_version_is_ignored():
    """PLANT: a re-check made before the page was rebuilt must not overwrite today's results."""
    rc = {"page_sha256": "old", "checks": [{"name": "keyword_minimum", "kind": "gate", "status": "pass"}]}
    rows = {r["name"]: r for r in check_rows(REPORT, None, {}, recheck=rc, page_sha256="new")}
    assert rows["keyword_minimum"]["status"] == "fail"


def test_summary_line_counts_and_names_the_failures():
    from app.page_checks import summary_html
    rows = check_rows(REPORT, None, {})
    html = summary_html(rows)
    assert "1 failed" in html and "Keyword minimum" in html and "passed" in html


def test_all_checks_list_shows_every_row_escaped():
    from app.page_checks import rows_html
    rows = check_rows(REPORT, None, {})
    html = rows_html(rows + [{**rows[0], "label": "<x>", "why": "a<b", "issues": []}])
    assert html.count("<tr>") == len(rows) + 2                 # header + rows
    assert "&lt;x&gt;" in html and "a&lt;b" in html




# ---- grouped panel, 3 lines per failed check (reset checklist items 9, 12, 15) ----

def test_checks_are_grouped_in_the_six_categories():
    from app.page_checks import GROUP_ORDER, grouped
    groups = grouped(check_rows(REPORT, None, {}))
    assert GROUP_ORDER == ["Facts & trust", "Tone & voice", "Readability", "SEO & keywords",
                           "Structure & next step", "Performance"]
    names = {g["group"]: [r["name"] for r in g["rows"]] for g in groups}
    assert "keyword_minimum" in names["SEO & keywords"] and "price_label" in names["Facts & trust"]
    assert "readability" in names["Readability"] and "lighthouse" in names["Performance"]
    assert [g["group"] for g in groups] == [x for x in GROUP_ORDER if x in names]


def test_group_counts_and_failed_first_inside():
    from app.page_checks import grouped
    seo = next(g for g in grouped(check_rows(REPORT, None, {})) if g["group"] == "SEO & keywords")
    assert seo["failed"] == 1 and seo["rows"][0]["status"] == "fail"


def test_plant_every_failed_check_has_three_lines_and_one_action():
    """PLANT (the user: 'there is no JTBD what should I do and how, why cant you fix it')."""
    from app.page_checks import explain_failure
    for r in check_rows(REPORT, None, {}):
        if r["status"] in ("fail", "not_run"):
            x = explain_failure(r, open_items=False)
            assert x["tried"] and x["why"] and x["do"] and x["button"] in (
                "improve", "rebuild", "recheck", "decide"), (r["name"], x)


def test_failure_tried_line_uses_the_round_history():
    from app.page_checks import explain_failure
    r = {r["name"]: r for r in check_rows(REPORT, None, {})}["keyword_minimum"]
    x = explain_failure(r, open_items=False)
    assert "2 rounds" in x["tried"] and "66.7 % < 75 %" in x["why"]
    assert x["button"] == "improve"


def test_fact_failure_points_to_the_open_decision_when_there_is_one():
    from app.page_checks import explain_failure
    r = {"name": "top_facts", "label": "Top facts", "status": "fail", "why": "price is a gap",
         "history": ["round 1: fail"], "checked": "", "evidence": [], "next": ""}
    assert explain_failure(r, open_items=True)["button"] == "decide"
    assert explain_failure(r, open_items=False)["button"] == "improve"


def test_unknown_check_lands_in_other_never_dropped():
    from app.page_checks import grouped
    rows = [{"name": "brand_new_check", "label": "New", "status": "fail", "why": "x", "history": [],
             "checked": "", "evidence": [], "next": ""}]
    assert grouped(rows)[0]["group"] == "Other checks"


def test_plant_unrelated_open_item_does_not_turn_fact_checks_into_decide():
    """PLANT (review 2026-12-02): a stale-data or spend item says nothing about facts."""
    from app.page_checks import fact_items
    assert not fact_items([{"exception_kind": "stale_data"}, {"exception_kind": "spend_approval"}])
    assert fact_items([{"exception_kind": "top_fact_gap"}])
    assert fact_items([{"exception_kind": "unresolved_conflict"}])
    assert not fact_items([])


def _fail(history):
    return {"name": "keyword_minimum", "label": "K", "status": "fail", "why": "x",
            "history": history, "checked": "", "evidence": [], "next": ""}


def test_plant_tried_line_claims_nothing_the_report_does_not_show():
    """PLANT (review): no 'writer worked on it', no 'no automatic fix' without proof."""
    from app.page_checks import explain_failure
    none = explain_failure(_fail([]), open_items=False)["tried"]
    one = explain_failure(_fail(["round 1: fail"]), open_items=False)["tried"]
    many = explain_failure(_fail(["round 1: fail", "round 2: fail"]), open_items=False)["tried"]
    assert "not recorded" in none and "automatic fix" not in none
    assert "round 1" in one and "further round" not in one
    assert "2 rounds" in many and "worked on it" not in many and "failed in each" in many


# ---- open_checks from the build report (Build pages items 6–12, 2026-12-03) ----

def _open(name="tone_voice", button="edit_rule", owner="writer", **kw):
    return {"name": name, "group": "Tone & voice", "status": "fail", "owner": owner,
            "tried": [{"round": 1, "agent": "writer", "status": "fail", "issues": 3},
                      {"round": 2, "agent": "reviser", "status": "fail", "issues": 1}],
            "changed": "3 → 1 issue(s) over 2 round(s)",
            "why_not_fixed": "2 round(s) of writing and revising did not fix it; still: too formal",
            "user_action": {"label": "Edit the style rule", "button": button}, "also": [], **kw}


def test_open_check_gives_the_three_lines_and_its_own_button():
    from app.page_checks import explain_open
    x = explain_open(_open())
    assert "round 1 (writer): fail, 3 issue(s)" in x["tried"] and "3 → 1" in x["tried"]
    assert "too formal" in x["why"] and x["do"] == "Edit the style rule"
    assert x["button"] == "edit_rule" and x["label"] == "Edit the style rule"


def test_every_report_button_is_known():
    from app.page_checks import ACTIONS
    for b in ("upload_source", "accept_gap", "accept_keyword_skip", "accept_readability",
              "rebuild", "edit_rule", "run_keywords", "run_lighthouse", "open_facts", "report_bug"):
        assert b in ACTIONS


def test_plant_unknown_button_falls_back_to_rebuild_never_nothing():
    """PLANT: a button the app doesn't know must still give one working action."""
    from app.page_checks import explain_open
    x = explain_open(_open(button="teleport"))
    assert x["button"] == "rebuild" and x["label"]


def test_plant_pipeline_error_is_never_handed_to_the_user_as_theirs():
    from app.page_checks import explain_open
    x = explain_open(_open(owner="pipeline_error", button="edit_rule"))
    assert x["button"] == "rebuild" and "pipeline" in x["do"].lower()


def test_open_check_without_tries_says_so():
    from app.page_checks import explain_open
    assert "No round tried it" in explain_open(_open(tried=[], changed="not tried"))["tried"]


def test_merge_open_attaches_items_and_adds_missing_rows():
    """An open check the rows don't list (e.g. readability_unmet) still gets its row."""
    from app.page_checks import merge_open
    rows = [{"name": "tone_voice", "label": "Tone", "status": "fail", "why": "x", "history": [],
             "checked": "", "evidence": [], "next": ""}]
    out = merge_open(rows, [_open(), _open(name="readability", button="accept_readability")])
    by = {r["name"]: r for r in out}
    assert by["tone_voice"]["open"]["name"] == "tone_voice"
    assert by["readability"]["status"] == "fail" and by["readability"]["open"]


def test_plant_broken_open_checks_never_crash_or_hide_rows():
    from app.page_checks import merge_open
    rows = [{"name": "a", "label": "A", "status": "fail", "why": "", "history": [],
             "checked": "", "evidence": [], "next": ""}]
    assert merge_open(rows, "junk") == rows and merge_open(rows, [None, 3, {}]) == rows


def test_iu_framing_is_not_a_facts_check_any_more():
    from app.page_checks import GROUP_OF
    assert GROUP_OF.get("iu_framing") != "Facts & trust"


def test_heading_line_shows_h1_and_subline():
    from app.page_checks import heading_line
    assert heading_line({"h1": {"h1": "Psych", "subline": "Bachelor · B.Sc."}}) == "Psych · Bachelor · B.Sc."
    assert heading_line({"h1": {"h1": "Psych", "subline": None}}) == "Psych"
    assert heading_line({}) is None and heading_line(None) is None


def test_plant_same_check_twice_in_the_report_gets_one_row():
    from app.page_checks import merge_open
    out = merge_open([], [_open(name="x"), _open(name="x")])
    assert [r["name"] for r in out] == ["x"]

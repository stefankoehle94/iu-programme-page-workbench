"""Per-page checks as PR-style rows and the page tree (Part 1 step 5, approved by the user via
Control 2026-12-02). Every check on every page, Lighthouse included; a failing check shows as
failing, one that didn't run shows "not run", never as passed."""
import json

import pytest

from app.page_checks import check_rows, tree_nodes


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


ROWS = [
    {"page_id": "o", "programme": "p", "programme_name": "P", "page_type": "overview", "scope": "",
     "label": "Overview", "status": "released", "open_items": []},
    {"page_id": "fs", "programme": "p", "programme_name": "P", "page_type": "study_model", "scope": "fs",
     "label": "Fernstudium", "status": "held back", "open_items": []},
    {"page_id": "x", "programme": "p", "programme_name": "P", "page_type": "variant", "scope": "fs/x",
     "label": "X", "status": "released", "open_items": []},
    {"page_id": "gone", "programme": "p", "programme_name": "P", "page_type": "variant", "scope": "fs/y",
     "label": "Y", "status": "removed", "open_items": []},
    {"page_id": "q", "programme": "q", "programme_name": "Q", "page_type": "overview", "scope": "",
     "label": "Overview", "status": "released", "open_items": [{"id": "e"}]},
]


def test_tree_nests_programme_overview_study_model_sub_pages():
    p = tree_nodes(ROWS)[0]
    assert p["name"] == "P" and [c["page_id"] for c in p["children"]] == ["o"]
    o = p["children"][0]
    assert [c["page_id"] for c in o["children"]] == ["fs"]
    assert [c["page_id"] for c in o["children"][0]["children"]] == ["x", "gone"]


def test_programme_node_shows_only_an_aggregate():
    p, q = tree_nodes(ROWS)
    assert p["summary"] == "1 of 3 pages blocked"            # removed page not counted
    assert q["summary"] == "1 of 1 pages blocked"            # open item blocks too
    assert tree_nodes([r for r in ROWS if r["page_id"] in ("o", "x")])[0]["summary"] == "all released"


def test_plant_orphan_sub_page_is_not_lost():
    """PLANT: a sub-page whose parent isn't in the tree vanished from the navigation."""
    p = tree_nodes([ROWS[0], ROWS[2]])[0]
    assert [c["page_id"] for c in p["children"][0]["children"]] == ["x"]


def test_score_notes_from_the_diagnosis_show_too():
    rep = {"kept_round": 1, "rounds": [{"gates": [_gate("du", "pass")], "diagnosis": [
        {"kind": "score", "name": "readability", "cause": "readability 54.2 < target 60"},
        {"kind": "gate", "name": "du", "cause": "x"}]}]}
    r = {r["name"]: r for r in check_rows(rep, None, {})}["readability"]
    assert r["status"] == "note" and r["why"] == "readability 54.2 < target 60"


def test_tree_html_folds_other_programmes_and_marks_the_open_page():
    from app.page_checks import tree_html
    html = tree_html(tree_nodes(ROWS), programme="p", pid="fs")
    assert "?screen=workspace&amp;page=p&amp;pid=fs" in html and "aria-current" in html
    assert "pid=x" in html                                  # open branch shows its sub-pages
    assert "pid=q'" not in html and "page=q'" in html       # other programme folded: name only
    assert "1 of 3 pages blocked" in html
    assert "+ Add sub-page under Fernstudium" in html and "+ Add programme" in html


def test_tree_html_escapes_labels():
    from app.page_checks import tree_html
    rows = [{**ROWS[0], "label": "<b>x</b>", "programme_name": "P&Q"}]
    html = tree_html(tree_nodes(rows), programme="p", pid=None)
    assert "<b>x</b>" not in html and "P&amp;Q" in html


def test_add_sub_page_link_only_under_the_open_page():
    """Clutter (browser check 2026-12-02): an add link under every page."""
    from app.page_checks import tree_html
    html = tree_html(tree_nodes(ROWS), programme="p", pid="fs")
    assert html.count("+ Add sub-page") == 1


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
    html = rows_html(rows + [{**rows[0], "label": "<x>", "why": "a<b"}])
    assert html.count("<tr>") == len(rows) + 2                 # header + rows
    assert "&lt;x&gt;" in html and "a&lt;b" in html


def test_plant_preview_bar_never_contradicts_the_pages_own_keyword_check():
    """PLANT (browser 2026-12-02): the preview bar said 'Keywords used: FAIL (7.8)' on a study-model
    page whose own keyword check reads 66.7 %: it used the programme's keywords."""
    from app.page_checks import preview_checks
    from pipeline.checks.text import CheckResult
    res = [CheckResult("keywords", "score", False, 7.8, ["missing"]), CheckResult("du", "gate", True)]
    out = {r.name: r for r in preview_checks(res, "study_model")}
    assert out["keywords"].status == "not_run" and "Checks on this page" in out["keywords"].issues[0]
    assert "above" not in out["keywords"].issues[0]              # the preview sits below the checks
    assert out["du"].passed
    same = {r.name: r for r in preview_checks(res, "overview")}
    assert same["keywords"].score == 7.8

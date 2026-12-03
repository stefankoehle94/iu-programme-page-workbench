"""Phase B part 2 (docs/workbench_design_system.md part 4 + R4, R10; the user's decision 1):
a check row is ONE visible line (tag · name · one-sentence reason · its button); "Read more"
holds what the agents tried, why it still fails, what the button does and what the check
measures. Rows, names, lines, thresholds and examples come from Build pages' check catalogue
(config/build.yaml `checks`, one entry per Workbench row with its code-check `members`);
without it the code name is shown and nothing is invented."""
from app import page_checks as pc

CFG = {
    "check_groups": [
        {"key": "facts_trust", "label": "Facts & trust", "checks": ["claims_backed", "top_facts", "no_proof_on_page"]},
        {"key": "seo_keywords", "label": "SEO & keywords", "checks": ["keywords_on_page"]}],
    "checks": {
        "claims_backed": {"label": "Every claim is backed", "group": "facts_trust",
                          "members": ["claims_cited", "no_unsupported"],
                          "ui_line": "Every sentence says only what its facts say.",
                          "threshold": "0 uncited fact sentences",
                          "pass_example": "cites the duration fact", "fail_example": "a claim without a fact",
                          "owner": "writer"},
        "top_facts": {"label": "Top facts on the page", "group": "facts_trust", "members": ["top_facts"],
                      "ui_line": "The 5 top facts are on the page."},
        "no_proof_on_page": {"label": "No proof on the page", "group": "facts_trust",
                             "members": ["no_proof_on_page"], "hidden_unless_fail": True},
        "keywords_on_page": {"group": "seo_keywords", "members": ["keyword_fit", "keyword_minimum"]}},
}


def test_ui_text_comes_from_the_catalogue():
    ui = pc.check_ui(CFG)
    assert ui["claims_backed"]["name"] == "Every claim is backed"
    assert ui["claims_backed"]["line"] == "Every sentence says only what its facts say."
    assert ui["claims_backed"]["explain"] == "0 uncited fact sentences"
    assert ui["claims_backed"]["pass_example"] == "cites the duration fact"
    assert ui["top_facts"]["explain"] == "" and ui["top_facts"]["fail_example"] == ""


def test_members_map_to_their_row_and_group():
    assert pc.row_of(CFG)["no_unsupported"] == "claims_backed"
    assert pc.group_map(CFG)["no_unsupported"] == "Facts & trust"
    assert pc.group_map(CFG)["keyword_minimum"] == "SEO & keywords"


def test_member_rows_collapse_into_one_row_with_the_worst_status():
    rows = [pc._row("claims_cited", "pass"), pc._row("no_unsupported", "fail", why="adds a claim"),
            pc._row("top_facts", "pass")]
    out = pc.collapse(rows, CFG)
    assert [r["label"] for r in out] == ["Every claim is backed", "Top facts on the page"]
    backed = out[0]
    assert backed["status"] == "fail" and backed["name"] == "no_unsupported"   # actions use the code check
    assert backed["why"] == "adds a claim"
    assert backed["parts"] == [("Claims cited", "pass"), ("Nothing unsupported", "fail")]


def test_plant_open_member_is_the_one_the_actions_use():
    """PLANT: the member with the open check drives the button, even if another member is worse."""
    a = {**pc._row("claims_cited", "fail", why="x"), "open": {"name": "claims_cited"}}
    rows = pc.collapse([pc._row("no_unsupported", "not_run"), a], CFG)
    assert rows[0]["name"] == "claims_cited" and rows[0]["open"] == {"name": "claims_cited"}


def test_hidden_row_shows_only_when_it_fails():
    assert pc.collapse([pc._row("no_proof_on_page", "pass")], CFG) == []
    assert pc.collapse([pc._row("no_proof_on_page", "fail")], CFG)[0]["status"] == "fail"


def test_plant_row_without_label_keeps_its_code_name_and_invents_nothing():
    """PLANT: a catalogue entry without text must not produce made-up explanations."""
    r = pc.collapse([pc._row("keyword_minimum", "fail", why="x")], CFG)[0]
    assert r["label"] == "Keyword minimum" and r["explain"] == "" and r["line"] == ""


def test_plant_check_outside_the_catalogue_stays_as_it_is():
    r = pc.collapse([pc._row("lighthouse", "not_run")], CFG)
    assert len(r) == 1 and r[0]["name"] == "lighthouse" and r[0]["line"] == ""


def test_plant_junk_config_changes_nothing():
    for junk in (None, [], {"checks": "x"}, {"checks": {"a": "x"}}, {"checks": {"a": {"members": "x"}}}):
        assert pc.check_ui(junk) == {}
        assert pc.group_map(junk) == pc.GROUP_OF
        rows = [pc._row("claims_cited", "fail", why="w")]
        assert pc.collapse(rows, junk)[0]["label"] == "Claims cited"


def test_groups_follow_config_order_and_labels():
    rows = pc.collapse([pc._row("keyword_fit", "pass"), pc._row("claims_cited", "fail", why="w")], CFG)
    gs = pc.grouped(rows, pc.group_map(CFG), pc.group_order(CFG))
    assert [g["group"] for g in gs] == ["Facts & trust", "SEO & keywords"]


def test_reason_is_one_short_sentence():
    assert pc.reason("The price has no source. Also something else.") == "The price has no source."
    long = " ".join(["word"] * 40) + "."
    r = pc.reason(long)
    assert len(r.split()) <= 21 and r.endswith("…")
    assert pc.reason("") == ""


def test_read_more_holds_the_details_and_is_escaped():
    row = {**pc._row("top_facts", "fail", why="No <b>price</b>."), "explain": "Measures x.",
           "line": "The 5 top facts are on the page.", "pass_example": "ok <i>", "fail_example": "bad",
           "parts": [("Claims cited", "fail"), ("Nothing unsupported", "pass")]}
    x = {"tried": "round 1: fail", "why": "No source <i>states</i> it.", "do": "Upload the page"}
    h = pc.read_more_html(row, x, keywords=[{"keyword": "kw <a>", "why": "no fact"}])
    assert h.startswith("<details class='wb-more'><summary>Read more</summary>")
    for part in ("What the agents tried", "Why it still fails", "What the button does",
                 "What this check measures", "Missing keywords", "Measures x.", "Passes when",
                 "Fails when", "Parts", "Claims cited: failed · Nothing unsupported: passed"):
        assert part in h, part
    assert "<i>" not in h and "<a>" not in h and "&lt;i&gt;" in h


def test_plant_read_more_never_nests_another_read_more():
    """PLANT (R4): one level only."""
    row = {**pc._row("top_facts", "fail", why="w"), "explain": "", "line": ""}
    h = pc.read_more_html(row, {"tried": "t", "why": "<details>x</details>", "do": "d"})
    assert h.count("<details") == 1


def test_read_more_without_explain_leaves_that_part_out():
    row = {**pc._row("x_check", "fail", why="w"), "explain": "", "line": ""}
    h = pc.read_more_html(row, {"tried": "t", "why": "w", "do": "d"})
    assert "What this check measures" not in h and "Passes when" not in h and "Parts" not in h


def test_read_more_measures_joins_line_and_threshold():
    row = {**pc._row("a", "fail", why="w"), "line": "The 5 top facts are on the page.", "explain": "Counts them."}
    h = pc.read_more_html(row, {"tried": "t", "why": "w", "do": "d"})
    assert "The 5 top facts are on the page. Counts them." in h


def test_passed_rows_show_the_check_line_and_what_was_checked():
    r = {**pc._row("top_facts", "pass", checked="raw input"), "line": "The 5 top facts are on the page.", "explain": ""}
    h = pc.rows_html([r])
    assert "The 5 top facts are on the page." in h and "raw input" in h


def test_plant_button_follows_the_config_group_not_the_code_name():
    """PLANT (review 1): a fact check outside GROUP_OF must still point to the open fact decision."""
    cfg = {**CFG, "checks": {**CFG["checks"], "claims_backed": {**CFG["checks"]["claims_backed"],
                                                                "members": ["new_fact_check"]}}}
    r = pc._row("new_fact_check", "fail", why="w", history=["round 1: fail"])
    x = pc.explain_failure(r, open_items=True, group_of=pc.group_map(cfg))
    assert x["button"] == "decide"


import pytest  # noqa: E402


@pytest.mark.parametrize("text,want", [
    ("e.g. the price is missing. More.", "e.g. the price is missing."),
    ("Readability 8.1 > 7; target 7", "Readability 8.1 > 7; target 7"),
    ("LCP 2.5 s is above 2.5 s.", "LCP 2.5 s is above 2.5 s."),
    ("60 % < 75 %", "60 % < 75 %"),
    ("Is it backed? Nobody knows.", "Is it backed?"),
])
def test_reason_never_cuts_mid_sentence(text, want):
    assert pc.reason(text) == want


def test_long_reason_keeps_its_last_number_visible_in_read_more():
    long = " ".join(["word"] * 40) + " 62 %."
    row = {**pc._row("a", "fail", why=long), "line": "", "explain": ""}
    h = pc.read_more_html(row, {"tried": "t", "why": "other", "do": "d"})
    assert "62 %" in h                              # the full reason is one click away


def test_old_name_outside_the_catalogue_still_finds_its_group():
    gs = pc.grouped([pc._row("numbers_in_facts", "fail")], pc.group_map(CFG))
    assert gs[0]["group"] == "Facts & trust"


def test_keyword_entries_without_a_keyword_are_skipped():
    row = {**pc._row("a", "fail"), "line": "", "explain": ""}
    h = pc.read_more_html(row, {"tried": "t", "why": "w", "do": "d"}, keywords=[{"why": "x"}, {"keyword": "k", "why": "y"}])
    assert "None" not in h and "k (y)" in h


def test_plant_non_string_why_is_handled():
    assert pc.reason(["a list"]) == "['a list']" or pc.reason(["a list"]) == ""


from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: E402,F401


def test_page_view_uses_the_catalogue_rows(root):  # noqa: F811
    """With config/build.yaml `checks`, the page shows the catalogue's label, line and threshold;
    the button stays keyed by the code check (fc-keyword_minimum)."""
    import yaml
    cfg = yaml.safe_load((root / "config/build.yaml").read_text())
    cfg["checks"] = {"keywords_on_page": {"label": "Keywords on the page", "group": "seo_keywords",
                                          "members": ["keyword_fit", "keyword_minimum"],
                                          "ui_line": "Enough planned keywords made it onto the page.",
                                          "threshold": "at least 75 % of the planned keywords"}}
    (root / "config/build.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    import json
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["open_checks"] = [{"name": "keyword_minimum", "status": "fail", "owner": "keywords",
                           "user_action": {"label": "Accept the missing keywords as skipped",
                                           "button": "accept_keyword_skip"}}]
    (page / "report.json").write_text(json.dumps(rep))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    t = _text(at)
    assert "<b>Keywords on the page</b>" in t and "at least 75 % of the planned keywords" in t
    keys = {b.key for b in at.button} | {getattr(b, "key", None) for b in at.get("link_button")}
    assert "fc-keyword_minimum" in keys


def test_plant_two_open_members_keep_both_actions():
    """PLANT (review): both open members of one row stay reachable."""
    a = {**pc._row("keyword_fit", "fail", why="fit low"), "open": {"name": "keyword_fit"}}
    b = {**pc._row("keyword_minimum", "fail", why="62 % < 75 %"), "open": {"name": "keyword_minimum"}}
    r = pc.collapse([a, b], CFG)[0]
    assert r["name"] == "keyword_fit" and [m["name"] for m in r["more_open"]] == ["keyword_minimum"]


def test_plant_missing_member_is_not_run_never_pass():
    """PLANT (review): a member with no result is 'not run', never a pass."""
    r = pc.collapse([pc._row("claims_cited", "pass")], CFG)[0]
    assert r["status"] == "not_run"
    assert ("Nothing unsupported", "not_run") in r["parts"]


def test_no_report_does_not_invent_missing_members():
    r = pc.collapse([pc._row("build_checks", "not_run", why="no build report")], CFG)
    assert [x["name"] for x in r] == ["build_checks"]


def test_passed_merged_row_names_every_member_checked():
    rows = [pc._row("claims_cited", "pass", checked="cites"), pc._row("no_unsupported", "pass", checked="judge")]
    r = pc.collapse(rows, CFG)[0]
    assert r["checked"] == "cites · judge"


def test_plant_member_in_two_rows_stays_in_the_first():
    cfg = {"checks": {"a": {"label": "A", "members": ["x"]}, "b": {"label": "B", "members": ["x"]}}}
    assert pc.row_of(cfg)["x"] == "a"


def test_lead_reason_comes_first_in_the_headline():
    a = {**pc._row("claims_cited", "fail", why="second"), "open": {"name": "claims_cited"}}
    rows = [pc._row("no_unsupported", "fail", why="first"), a]
    assert pc.collapse(rows, CFG)[0]["why"].startswith("second")


def _rep(members, gates=()):
    return {"kept_round": 1, "rounds": [{"gates": list(gates) or [
        {"name": "keyword_placement", "kind": "gate", "status": "pass", "passed": True, "issues": []}],
        "groups": [{"key": "seo_keywords", "checks": [{"name": "title_meta_h1", "members": members}]}]}]}


def test_score_members_come_from_the_report_groups():
    """Build pages: seo and readability are score rows, not gates; their status is in
    rounds[].groups[].checks[].members[]."""
    rows = pc.check_rows(_rep([{"name": "keyword_placement", "status": "pass"},
                               {"name": "seo", "status": "fail", "issues": ["meta missing"]}]),
                         None, {})
    seo = next(r for r in rows if r["name"] == "seo")
    assert seo["status"] == "fail" and "meta missing" in seo["why"]


def test_plant_old_report_without_member_status_shows_seo_not_run():
    """PLANT: never a pass it didn't earn."""
    rows = pc.check_rows(_rep([]), None, {})
    cfg = {"checks": {"title_meta_h1": {"label": "Title, meta and H1",
                                        "members": ["keyword_placement", "seo"]}}}
    r = next(x for x in pc.collapse(rows, cfg) if x.get("row") == "title_meta_h1")
    assert r["status"] == "not_run" and ("Basic SEO items", "not_run") in r["parts"]


def test_gate_result_wins_over_a_group_member_copy():
    rows = pc.check_rows(_rep([{"name": "keyword_placement", "status": "fail"}]), None, {})
    assert [r["status"] for r in rows if r["name"] == "keyword_placement"] == ["pass"]

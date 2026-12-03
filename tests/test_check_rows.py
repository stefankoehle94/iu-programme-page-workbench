"""Phase B part 2 (docs/workbench_design_system.md part 4 + R4, R10; the user's decision 1):
a check row is ONE visible line (tag · name · one-sentence reason · its button); "Read more"
holds what the agents tried, why it still fails, what the button does and what the check
measures. Names, lines and explanations come from config/build.yaml check_fixes.<name>.ui
(Build pages' 13 checks); without it the code name is shown and nothing is invented."""
from app import page_checks as pc

CFG = {
    "check_groups": [
        {"key": "facts_trust", "label": "Facts & trust", "checks": ["claims_backed", "top_facts"]},
        {"key": "seo_keywords", "label": "SEO & keywords", "checks": ["keywords_on_page"]}],
    "check_fixes": {
        "claims_backed": {"owner": "writer", "merges": ["claims_cited", "no_unsupported"],
                          "ui": {"name": "Every claim is backed",
                                 "line": "Each sentence says only what its facts say.",
                                 "explain": "The judge compares each fact sentence with its quote."}},
        "top_facts": {"owner": "facts", "ui": {"name": "Top facts",
                                               "line": "The 5 top facts are on the page."}},
        "keywords_on_page": {"owner": "keywords"}},       # no ui block yet
}


def test_ui_text_comes_from_config():
    ui = pc.check_ui(CFG)
    assert ui["claims_backed"] == {"name": "Every claim is backed",
                                   "line": "Each sentence says only what its facts say.",
                                   "explain": "The judge compares each fact sentence with its quote."}
    assert ui["top_facts"]["explain"] == ""


def test_merged_old_names_map_to_the_new_check():
    ui = pc.check_ui(CFG)
    assert ui["claims_cited"]["name"] == "Every claim is backed"
    assert pc.group_map(CFG)["no_unsupported"] == "Facts & trust"


def test_plant_check_without_ui_block_gets_its_code_name_and_no_invented_text():
    """PLANT: a missing ui block must not produce made-up explanations."""
    ui = pc.check_ui(CFG)
    assert "keywords_on_page" not in ui
    r = pc.apply_ui([pc._row("keywords_on_page", "fail", why="x")], ui)[0]
    assert r["label"] == "Keywords on page" and r["explain"] == "" and r["line"] == ""


def test_plant_junk_config_changes_nothing():
    for junk in (None, [], {"check_fixes": "x"}, {"check_fixes": {"a": {"ui": "x"}}}):
        assert pc.check_ui(junk) == {}
        assert pc.group_map(junk) == pc.GROUP_OF


def test_groups_follow_config_order_and_labels():
    rows = [pc._row("keywords_on_page", "pass"), pc._row("claims_backed", "fail", why="w")]
    gs = pc.grouped(rows, pc.group_map(CFG), [g["label"] for g in CFG["check_groups"]])
    assert [g["group"] for g in gs] == ["Facts & trust", "SEO & keywords"]


def test_reason_is_one_short_sentence():
    assert pc.reason("The price has no source. Also something else.") == "The price has no source."
    long = " ".join(["word"] * 40) + "."
    r = pc.reason(long)
    assert len(r.split()) <= 21 and r.endswith("…")
    assert pc.reason("") == ""


def test_read_more_holds_the_details_and_is_escaped():
    row = {**pc._row("top_facts", "fail", why="No <b>price</b>."), "explain": "Measures x.",
           "line": "The 5 top facts are on the page."}
    x = {"tried": "round 1: fail", "why": "No source <i>states</i> it.", "do": "Upload the page"}
    h = pc.read_more_html(row, x, keywords=[{"keyword": "kw <a>", "why": "no fact"}])
    assert h.startswith("<details class='wb-more'><summary>Read more</summary>")
    for part in ("What the agents tried", "Why it still fails", "What the button does",
                 "What this check measures", "Missing keywords", "Measures x."):
        assert part in h
    assert "<i>" not in h and "<a>" not in h and "&lt;i&gt;" in h


def test_plant_read_more_never_nests_another_read_more():
    """PLANT (R4): one level only."""
    row = {**pc._row("top_facts", "fail", why="w"), "explain": "", "line": ""}
    h = pc.read_more_html(row, {"tried": "t", "why": "<details>x</details>", "do": "d"})
    assert h.count("<details") == 1


def test_read_more_without_explain_leaves_that_part_out():
    row = {**pc._row("x_check", "fail", why="w"), "explain": "", "line": ""}
    h = pc.read_more_html(row, {"tried": "t", "why": "w", "do": "d"})
    assert "What this check measures" not in h


def test_read_more_measures_joins_line_and_explain():
    row = {**pc._row("a", "fail", why="w"), "line": "The 5 top facts are on the page.", "explain": "Counts them."}
    h = pc.read_more_html(row, {"tried": "t", "why": "w", "do": "d"})
    assert "The 5 top facts are on the page. Counts them." in h


def test_passed_rows_show_the_check_line_and_what_was_checked():
    r = {**pc._row("top_facts", "pass", checked="raw input"), "line": "The 5 top facts are on the page.", "explain": ""}
    h = pc.rows_html([r])
    assert "The 5 top facts are on the page." in h and "raw input" in h


def test_plant_button_follows_the_config_group_not_the_code_name():
    """PLANT (review 1): a renamed fact check must still point to the open fact decision."""
    r = pc._row("claims_backed", "fail", why="w", history=["round 1: fail"])
    x = pc.explain_failure(r, open_items=True, group_of=pc.group_map(CFG))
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


def test_old_merged_names_get_distinct_labels_and_own_ui_wins():
    cfg = {"check_groups": CFG["check_groups"],
           "check_fixes": {**CFG["check_fixes"],
                           "claims_cited": {"ui": {"name": "Own name", "line": "l"}}}}
    ui = pc.check_ui(cfg)
    assert ui["claims_cited"]["name"] == "Own name"
    rows = pc.apply_ui([pc._row("no_unsupported", "fail"), pc._row("claims_backed", "fail")], pc.check_ui(CFG))
    assert rows[0]["label"] != rows[1]["label"] and rows[0]["label"].startswith("Every claim is backed")


def test_old_name_outside_merges_still_finds_its_group():
    assert pc.group_map(CFG).get("numbers_in_facts", pc.GROUP_OF["numbers_in_facts"]) == "Facts & trust"
    gs = pc.grouped([pc._row("numbers_in_facts", "fail")], pc.group_map(CFG))
    assert gs[0]["group"] == "Facts & trust"


def test_keyword_entries_without_a_keyword_are_skipped():
    row = {**pc._row("a", "fail"), "line": "", "explain": ""}
    h = pc.read_more_html(row, {"tried": "t", "why": "w", "do": "d"}, keywords=[{"why": "x"}, {"keyword": "k", "why": "y"}])
    assert "None" not in h and "k (y)" in h


def test_plant_non_string_why_is_handled():
    assert pc.reason(["a list"]) == "['a list']" or pc.reason(["a list"]) == ""

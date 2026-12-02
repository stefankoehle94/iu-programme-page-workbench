"""Overview across all programmes (v3, approved by the user 2026-12-02: "Yes, build v3"): per
programme counts and what waits for the user, totals, patterns across reports, budget, activity.
Everything read from files the pipeline writes; nothing missing is ever shown as fine."""
import json

import pytest

from app.overview import activity, budget, programme_summary, totals, waits_across
from app.patterns import diagnosis_patterns
from pipeline.decisions import append_decision


def _page(root, slug, rel, status="auto_released", score=85.0, diag=(), built_at="2026-12-02T17:00:00+00:00"):
    d = root / "data" / "pages" / slug / rel
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.html").write_text("<html><body>p</body></html>")
    rounds = [{"round": i + 1, "score": {"total": score},
               "diagnosis": [{"kind": "gate", "name": n, "cause": f"{n} cause"} for n in names]}
              for i, names in enumerate(diag or [()])]
    (d / "report.json").write_text(json.dumps({
        "status": status, "built_at": built_at, "passed_round": None, "rounds": rounds,
        "decision": {"status": status, "reason": "keywords below minimum" if status != "auto_released" else "ok"}}))


def _tree(root, slug, pages):
    d = root / "data" / "pages" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "tree.json").write_text(json.dumps({"programme": slug, "pages": pages}))


@pytest.fixture
def root(tmp_path):
    # programme a: overview + 2 study models (one held back) + 1 variant removed by the user
    _page(tmp_path, "a", "", diag=[("keyword_minimum", "price_label"), ()])
    _page(tmp_path, "a", "study_model/fs", status="exception", score=84.9,
          diag=[("keyword_minimum",), ("price_label",), ("keyword_minimum",)])
    _page(tmp_path, "a", "study_model/ds", diag=[("price_label",), ()])
    _page(tmp_path, "a", "variant/fs--x", diag=[("keyword_minimum",)])
    _tree(tmp_path, "a", [
        {"page_type": "overview", "scope": "", "label": "Bachelor A", "path": "data/pages/a/default.html"},
        {"page_type": "study_model", "scope": "fs", "label": "Fernstudium Bachelor A",
         "path": "data/pages/a/study_model/fs/default.html"},
        {"page_type": "study_model", "scope": "ds", "label": "Duales Studium Bachelor A",
         "path": "data/pages/a/study_model/ds/default.html"},
        {"page_type": "variant", "scope": "fs/x", "label": "X Bachelor A",
         "path": "data/pages/a/variant/fs--x/default.html"}])
    from pipeline.page_selection import seed, set_switch
    seed("a", [{"layer": "study_model", "scope": "fs"}, {"layer": "study_model", "scope": "ds"},
               {"layer": "variant", "scope": "fs/x"}], tmp_path)
    set_switch("a", "variant", "fs/x", False, "", tmp_path, tmp_path / "data" / "decisions")
    # programme b: overview only, held back, two open exceptions
    _page(tmp_path, "b", "", status="exception", score=70.0, diag=[("keyword_minimum",)])
    dec = tmp_path / "data" / "decisions"
    for slug in ("b", "c"):
        append_decision(dec, slug, step="facts", subject="field:state_recognition",
                        action="exception", exception_kind="top_fact_gap",
                        reason="Top fact missing: Staatliche Anerkennung.",
                        evidence={"field": "state_recognition"})
    append_decision(dec, "b", step="write", subject="run:write", action="exception",
                    exception_kind="hard_fail_3x", reason="Not released: no pass after 3 rounds",
                    evidence={})
    return tmp_path


PROGS = [{"slug": "a", "name": "A", "degree": "B.A."}, {"slug": "b", "name": "B", "degree": "B.Sc."},
         {"slug": "c", "name": "C", "degree": "B.A."}]


def test_programme_counts_from_the_tree(root):
    s = programme_summary(PROGS[0], root)
    assert (s["pages"], s["built"], s["released"], s["held"], s["removed"]) == (3, 3, 2, 1, 1)


def test_programme_without_tree_counts_its_overview(root):
    s = programme_summary(PROGS[1], root)
    assert (s["pages"], s["built"], s["released"], s["held"]) == (1, 1, 0, 1)
    assert s["tree_run"] is False


def test_plant_programme_with_nothing_built_is_not_shown_as_fine(root):
    """PLANT: no page, no log must read 'not built yet', never 0 held back = all good."""
    s = programme_summary({"slug": "zz", "name": "Z"}, root)
    assert s["built"] == 0 and s["state"] == "not built yet"


def test_waits_counts_open_exceptions_and_held_pages(root):
    a = programme_summary(PROGS[0], root)
    b = programme_summary(PROGS[1], root)
    assert a["waits"] == 1                                  # held-back study model, no exception
    assert b["waits"] == 2                                  # gap + hard fail


def test_totals_add_up(root):
    t = totals([programme_summary(p, root) for p in PROGS])
    assert t["built"] == 4 and t["released"] == 2 and t["held"] == 2 and t["exceptions"] == 3


def test_plant_same_gap_in_two_programmes_is_one_card(root):
    """PLANT: the same missing top fact in 2 programmes showed as 2 unrelated cards."""
    cards = waits_across([programme_summary(p, root) for p in PROGS])
    gap = [c for c in cards if c["kind"] == "top_fact_gap"]
    assert len(gap) == 1 and gap[0]["programmes"] == ["B", "C"]
    assert any(c["kind"] == "held_back" and c["programmes"] == ["A"] and "Fernstudium" in c["title"]
               for c in cards)


def test_patterns_count_pages_and_programmes(root):
    pats = {p["name"]: p for p in diagnosis_patterns(root)}
    km = pats["keyword_minimum"]
    assert km["pages"] == 3 and km["of_pages"] == 4 and km["programmes"] == ["a", "b"]  # removed variant not counted
    assert pats["price_label"]["pages"] == 3


def test_pattern_says_whether_the_reviser_fixed_it(root):
    pl = {p["name"]: p for p in diagnosis_patterns(root)}["price_label"]
    assert pl["fixed"] == 3 and pl["still_failing"] == 0          # gone in the last round
    km = {p["name"]: p for p in diagnosis_patterns(root)}["keyword_minimum"]
    assert km["still_failing"] == 2                                # fs, b (x removed by the user)


def test_rare_issue_is_not_a_pattern(root):
    _page(root, "a", "study_model/ds", diag=[("rare_thing",)])
    assert "rare_thing" not in {p["name"] for p in diagnosis_patterns(root, min_pages=2)}


def test_old_versions_are_not_counted(root):
    _page(root, "a", "versions/20261202T000000Z", diag=[("keyword_minimum",)])
    assert {p["name"]: p for p in diagnosis_patterns(root)}["keyword_minimum"]["of_pages"] == 4


def test_budget_sums_spend_with_corrections(root):
    (root / "config").mkdir()
    (root / "config" / "keyword_volume.yaml").write_text("total_cap_usd: 0.50\n")
    (root / "data" / "keywords").mkdir(parents=True)
    (root / "data" / "keywords" / "volume_spend.jsonl").write_text(
        '{"cost_usd": 0.10}\n{"cost_usd": -0.01}\nnot json\n')
    b = budget(root)
    assert b["spent_usd"] == pytest.approx(0.09) and b["cap_usd"] == 0.5


def test_plant_missing_spend_ledger_is_unknown_not_zero(root):
    assert budget(root)["spent_usd"] is None


def test_activity_newest_first_and_names_user_actions(root):
    items = activity(PROGS, root)
    assert items[0]["at"] >= items[-1]["at"]
    assert any(i["who"] == "user" and "removed" in i["text"] for i in items)


def test_plant_score_notes_on_every_page_are_not_patterns(root):
    """PLANT: 'partly backed' score notes sit on all pages and drowned the real patterns."""
    d = root / "data" / "pages" / "a" / "report.json"
    rep = json.loads(d.read_text())
    rep["rounds"][0]["diagnosis"].append({"kind": "score", "name": "support", "cause": "partly"})
    d.write_text(json.dumps(rep))
    for slug_rel in ("study_model/fs", "study_model/ds", "variant/fs--x"):
        p = root / "data" / "pages" / "a" / slug_rel / "report.json"
        r = json.loads(p.read_text())
        r["rounds"][0]["diagnosis"].append({"kind": "score", "name": "support", "cause": "partly"})
        p.write_text(json.dumps(r))
    assert "support" not in {p["name"] for p in diagnosis_patterns(root)}


# ---- HTML parts of the overview screen ----

from app.overview import activity_html, kpis_html, patterns_html, programmes_html  # noqa: E402


def test_programmes_table_links_each_programme_and_escapes(root):
    s = programme_summary({"slug": "a", "name": "A <b>", "degree": "B.A."}, root)
    html = programmes_html([s])
    assert "?screen=workspace&amp;page=a" in html and "A &lt;b&gt;" in html
    assert "<script" not in html


def test_plant_programme_without_a_run_says_not_built(root):
    s = programme_summary({"slug": "zz", "name": "Z"}, root)
    assert "not built yet" in programmes_html([s])


def test_kpis_show_unknown_budget_as_unknown(root):
    html = kpis_html(totals([programme_summary(PROGS[0], root)]), {"spent_usd": None, "cap_usd": 0.5})
    assert "unknown" in html and "$0.00" not in html


def test_patterns_html_names_label_and_fixed_count(root):
    html = patterns_html(diagnosis_patterns(root))
    assert "Keyword minimum missed" in html and "3 of 4 pages" in html and "fixed by the reviser" in html


def test_no_pattern_says_so():
    assert "No pattern" in patterns_html([])


def test_activity_html_marks_the_users_actions(root):
    html = activity_html(activity(PROGS, root))
    assert "wb-feed" in html and "You removed" in html


@pytest.mark.parametrize("subject,shown", [("field:state_recognition", "Staatliche Anerkennung"),
                                           ("run:write", "the page build"),
                                           ("search_volume_spend", "keyword spend"),
                                           ("field:unknown_x", "unknown_x")])
def test_plant_activity_subjects_read_plainly(subject, shown):
    """PLANT: 'field:state_recognition' and 'run:write' showed as codes."""
    from app.overview import plain_subject
    assert plain_subject(subject, {"state_recognition": "Staatliche Anerkennung"}) == shown


# ---- review 2026-12-02 ----

def test_plant_broken_log_never_crashes_and_never_reads_as_fine(root):
    """PLANT: one unreadable decision log took the whole overview down."""
    (root / "data" / "decisions" / "b.jsonl").write_text("{broken\n")
    s = programme_summary(PROGS[1], root)
    assert s["state"] == "waits for you" and s["log_broken"]
    assert any(c["kind"] == "log_broken" for c in waits_across([s]))
    activity(PROGS, root)                                   # no crash


def test_plant_release_block_folded_into_a_gap_is_not_counted_twice(root):
    """PLANT: the gap card + a 'held back' card for the same overview page."""
    dec = root / "data" / "decisions"
    append_decision(dec, "c", step="write", subject="run:write", action="exception",
                    exception_kind="release_blocked", reason="Not released: top fact gap",
                    evidence={"top_fact_gaps": ["state_recognition"]})
    _page(root, "c", "", status="exception")
    s = programme_summary(PROGS[2], root)
    assert s["waits"] == 1 and not s["held_pages"]


def test_held_page_named_by_an_exception_gets_no_card_of_its_own(root):
    dec = root / "data" / "decisions"
    append_decision(dec, "a", step="write", subject="page:x", action="exception",
                    exception_kind="hard_fail_3x", reason="Fernstudium no pass",
                    evidence={"page": "study_model:fs"})
    s = programme_summary(PROGS[0], root)
    assert s["waits"] == 1 and not s["held_pages"]


def test_nothing_built_but_exceptions_open_reads_waits(root):
    s = programme_summary(PROGS[2], root)                    # c: a gap, no page
    assert s["built"] == 0 and s["state"] == "waits for you"


def test_patterns_skip_removed_pages_and_unlisted_programmes(root):
    pats = {p["name"]: p for p in diagnosis_patterns(root, min_pages=1, slugs=["a"])}
    assert pats["keyword_minimum"]["of_pages"] == 3          # a: overview, fs, ds (x removed)
    assert pats["keyword_minimum"]["pages"] == 2


@pytest.mark.parametrize("bad", ['{"cost_usd": NaN}', '{"cost_usd": Infinity}'])
def test_budget_ignores_nan(root, bad):
    (root / "data" / "keywords").mkdir(parents=True, exist_ok=True)
    (root / "data" / "keywords" / "volume_spend.jsonl").write_text(bad + '\n{"cost_usd": 0.1}\n')
    assert budget(root)["spent_usd"] == pytest.approx(0.1)


def test_money_line_formats_ints_and_unknown():
    from app.overview import money_line
    assert money_line({"spent_usd": 0, "cap_usd": 0.5}) == "$0.0000 of $0.50"
    assert money_line({"spent_usd": None, "cap_usd": 0.5}) == "unknown"
    assert money_line({"spent_usd": 0.1, "cap_usd": True}) == "$0.1000"


def test_plant_activity_build_count_skips_removed_pages(root):
    """PLANT: activity said '4 built' while the table said 3 (removed variant counted)."""
    line = [i for i in activity(PROGS, root) if i["text"].startswith("A: ")][0]["text"]
    assert line == "A: 3 page(s) built, 2 released"


def test_exception_naming_the_page_by_request_id_folds_its_held_card(root):
    """Page builder contract 2026-12-02: decisions name the page in evidence.request_id."""
    t = json.loads((root / "data/pages/a/tree.json").read_text())
    t["pages"][1]["request_id"] = "a-sm-fs"
    (root / "data/pages/a/tree.json").write_text(json.dumps(t))
    append_decision(root / "data" / "decisions", "a", step="write", subject="page:a-sm-fs",
                    action="exception", exception_kind="hard_fail_3x", reason="no pass",
                    evidence={"request_id": "a-sm-fs"})
    s = programme_summary(PROGS[0], root)
    assert s["waits"] == 1 and not s["held_pages"]


def test_built_decision_is_not_a_card(root):
    append_decision(root / "data" / "decisions", "a", step="write", subject="page:a-sm-fs",
                    action="built", reason="built, held back",
                    evidence={"request_id": "a-sm-fs", "status": "exception"})
    assert programme_summary(PROGS[0], root)["waits"] == 1


def test_plant_log_line_that_is_not_an_object_counts_as_broken(root):
    """PLANT: a JSON line like `5` passed the loader and crashed activity()."""
    with open(root / "data" / "decisions" / "b.jsonl", "a") as f:
        f.write("5\n")
    s = programme_summary(PROGS[1], root)
    assert s["log_broken"] and s["state"] == "waits for you"
    activity(PROGS, root)


def test_pattern_carries_its_proof(root):
    """Control 2026-12-02: each pattern opens its proof: which pages, which check, examples, why."""
    km = {p["name"]: p for p in diagnosis_patterns(root)}["keyword_minimum"]
    assert km["check"] == "keyword_minimum"
    assert {(x["programme"], x["page"]) for x in km["proof"]} == {("a", ""), ("a", "study_model/fs"), ("b", "")}
    ex = next(x for x in km["proof"] if x["page"] == "study_model/fs")
    assert ex["rounds"] == [1, 3] and ex["still_failing"] is True and ex["cause"] == "keyword_minimum cause"
    assert "3 or more pages" in km["why"]


def test_pages_html_links_each_page_and_escapes():
    from app.overview import pages_html
    html = pages_html([{"page_id": "p<1>", "programme": "a", "programme_name": "A&B", "label": "L",
                        "page_type": "study_model", "status": "held back", "score": 70.0,
                        "open_items": [{"reason": "x"}], "log_broken": False}])
    assert "?screen=workspace&amp;page=a&amp;pid=p%3C1%3E" in html and "A&amp;B" in html
    assert "study model" in html and "held back" in html and ">1<" in html


def test_plant_pages_html_broken_log_never_shows_zero_items():
    from app.overview import pages_html
    html = pages_html([{"page_id": "x", "programme": "a", "programme_name": "A", "label": "L",
                        "page_type": "overview", "status": "released", "score": 80.0,
                        "open_items": [], "log_broken": True}])
    assert "log can't be read" in html and ">—<" not in html


def test_pages_html_empty_says_so():
    from app.overview import pages_html
    assert "No page matches" in pages_html([])


def test_pages_html_inside_a_programme_group_drops_the_programme_column():
    from app.overview import pages_html
    row = {"page_id": "x", "programme": "a", "programme_name": "Prog A", "label": "L",
           "page_type": "overview", "status": "released", "score": 80.0, "open_items": [],
           "log_broken": False}
    assert "Prog A" in pages_html([row]) and "Prog A" not in pages_html([row], show_programme=False)

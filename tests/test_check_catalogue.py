"""Phase B part 2 (the user via Control, 2026-12-03: "Yes, 13 checks", docs/checks.md Part 2
merges 1–5): the Workbench shows catalogue checks from config/build.yaml `checks`, each with a UI
line, threshold, examples and owner. Code checks keep running and blocking unchanged."""
import pytest

from pipeline.build.inputs import load_build_config
from pipeline.build.loop import group_checks

CFG = load_build_config()
CAT = CFG["checks"]
FIELDS = ["label", "group", "members", "ui_line", "threshold", "pass_example", "fail_example",
          "owner"]


def rows(**status):
    return [{"name": n, "status": s} for n, s in status.items()]


def test_every_catalogue_check_has_every_field():
    for key, c in CAT.items():
        for f in FIELDS:
            assert c.get(f), f"{key} lacks {f}"
        assert c["owner"] in {"writer", "code", "facts", "keywords", "measure", "pipeline", "user"}


def test_every_code_check_is_in_exactly_one_catalogue_check():
    members = [m for c in CAT.values() for m in c["members"]]
    assert len(members) == len(set(members))
    gates = set(CFG["required_checks"]) | {"readability", "lighthouse", "seo", "external_framing"}
    assert gates <= set(members), gates - set(members)


def test_groups_list_catalogue_checks_in_order():
    listed = [k for g in CFG["check_groups"] for k in g["checks"]]
    assert sorted(listed) == sorted(CAT)
    for g in CFG["check_groups"]:
        for k in g["checks"]:
            assert CAT[k]["group"] == g["key"]


def test_merges_1_to_4():
    assert CAT["claims_backed"]["members"] == ["claims_cited", "no_unsupported"]
    assert CAT["keywords_on_page"]["members"] == ["keyword_fit", "keyword_minimum"]
    assert CAT["title_meta_h1"]["members"] == ["keyword_placement", "seo"]
    assert CAT["no_proof_on_page"]["hidden_unless_fail"] is True
    assert CAT["page_design"]["hidden_unless_fail"] is True


def test_visible_count():
    """docs/checks.md said 13; 14 after merges 1–4, 15 with the FAQ row (2026-12-03); 20 with
    the overview basics rows (2026-12-04; mock_honest and images_logged show only on a fail);
    25 with the 5 SEO rows; 29 with the 4 visible guideline-update rows (2026-12-04; its 10
    code-built rows show only on a fail)."""
    assert sum(1 for c in CAT.values() if not c.get("hidden_unless_fail")) == 29


def test_merged_row_is_the_worst_member():
    out = group_checks(rows(claims_cited="pass", no_unsupported="fail"), CFG["check_groups"], CAT)
    row = next(c for g in out for c in g["checks"] if c["name"] == "claims_backed")
    assert row["status"] == "fail"
    assert [m["name"] for m in row["members"]] == ["claims_cited", "no_unsupported"]
    assert row["label"] == CAT["claims_backed"]["label"]


def test_missing_member_is_not_run_never_pass():
    out = group_checks(rows(claims_cited="pass"), CFG["check_groups"], CAT)
    row = next(c for g in out for c in g["checks"] if c["name"] == "claims_backed")
    assert row["status"] == "not_run"


def test_hidden_check_is_hidden_when_passing():
    out = group_checks(rows(no_proof_on_page="pass"), CFG["check_groups"], CAT)
    assert "no_proof_on_page" not in [c["name"] for g in out for c in g["checks"]]


def test_plant_hidden_check_shows_as_pipeline_error_when_failing():
    out = group_checks(rows(page_design="fail"), CFG["check_groups"], CAT)
    row = next(c for g in out for c in g["checks"] if c["name"] == "page_design")
    assert row["status"] == "fail" and row["pipeline_error"] is True


@pytest.mark.parametrize("score,want", [(100, "pass"), (80, "fail"), (None, "not_run")])
def test_seo_score_counts_only_when_complete(score, want):
    """Merge 4: the 5 SEO basics are pass only when all 5 are there (no target-less score)."""
    r = [{"name": "keyword_placement", "status": "pass"},
         {"name": "seo", "kind": "score", "score": score,
          "status": "not_run" if score is None else "pass" if score == 100 else "fail"}]
    out = group_checks(r, CFG["check_groups"], CAT)
    row = next(c for g in out for c in g["checks"] if c["name"] == "title_meta_h1")
    assert row["status"] == want


def test_old_two_arg_call_still_groups_code_checks():
    out = group_checks(rows(du="pass"), [{"key": "x", "label": "X", "checks": ["du"]}])
    assert out[0]["checks"][0]["name"] == "du"


def test_every_round_reports_catalogue_rows(tmp_path):
    from tests.test_build_loop import FakeRunner, run
    rnd = run(FakeRunner(), tmp_path=tmp_path)["report"]["rounds"][0]
    names = [c["name"] for g in rnd["groups"] for c in g["checks"]]
    assert "claims_backed" in names and "claims_cited" not in names
    row = next(c for g in rnd["groups"] for c in g["checks"] if c["name"] == "title_meta_h1")
    seo = next(m for m in row["members"] if m["name"] == "seo")
    assert seo["status"] in {"pass", "fail"} and seo["score"] is not None
    assert row["ui_line"] and row["owner"] == "writer"


def test_hidden_check_not_run_is_shown_never_vanishes():
    """No vacuous checks: a hidden check that did not run is shown as not_run."""
    out = group_checks(rows(page_design="not_run"), CFG["check_groups"], CAT)
    row = next(c for g in out for c in g["checks"] if c["name"] == "page_design")
    assert row["status"] == "not_run"


def test_variation_checks_are_catalogued_in_their_own_group():
    names = ["same_facts_every_view", "variant_spec_fits", "hook_matches_interest",
             "primary_cta_label", "no_layout_shift"]
    group = next(g for g in CFG["check_groups"] if g["key"] == "variations")
    assert group["label"] == "Variations" and group["checks"] == names
    for n in names:
        assert CAT[n]["members"] == [n] and CAT[n]["group"] == "variations"

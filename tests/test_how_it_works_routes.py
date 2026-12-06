"""How it works, picture 3 (the user 2026-12-04): where a check that is still open after the
build loop goes, from config/build.yaml checks (owner) and routing, and whether that happens on
its own or waits for the user's click."""
from pathlib import Path


from app import loop_view
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parents[1]
BUILD = read_yaml(ROOT / "config/build.yaml")


def _rows():
    return loop_view.route_rows(BUILD)


def _row_of(check):
    name = loop_view._check_name(check, BUILD)
    return next(r for r in _rows() if name in r["checks"])


def test_every_check_shows_with_its_own_stop_card_action():
    for check, fix in BUILD["check_fixes"].items():
        row = _row_of(check)
        assert fix["action"]["label"].replace("{field}", "fact") in row["next"], check


def test_keywords_lighthouse_and_template_checks_wait_for_the_user():
    for check in ("keyword_fit", "keyword_minimum", "keyword_placement", "lighthouse",
                  "one_primary_cta", "headings", "page_design", "claims_cited"):
        assert _row_of(check)["auto"] is False, check
    assert "Edit the page template rule" in _row_of("one_primary_cta")["next"]
    assert "bug report" not in _row_of("one_primary_cta")["next"].lower()


def test_on_its_own_only_where_create_really_researches():
    from pipeline.create import facts_to_research
    for r in _rows():
        assert r["auto"] is (r["target"] == "facts_research" and r["auto"])
    for check in ("top_facts", "price_label"):
        assert _row_of(check)["auto"] is True
        rep = {"stop_card": {"routes": {check: "facts_research"}},
               "decision": {"top_fact_gaps": ["x"]}}
        assert facts_to_research(rep), check


def test_plant_a_new_facts_check_create_doesnt_research_is_not_shown_as_automatic():
    cfg = {**BUILD, "check_fixes": {"brand_new": {"owner": "facts", "action": {"label": "Do X"}}}}
    (row,) = loop_view.route_rows(cfg)
    assert row["auto"] is False and "Do X" in row["next"]


def test_plant_an_owner_without_a_route_goes_to_the_pipeline_team_not_dropped():
    cfg = {"routing": {"writer": "reviser"},
           "check_fixes": {"x": {"owner": "pipeline_error", "action": {"label": "Report it"}}}}
    (row,) = loop_view.route_rows(cfg)
    assert row["target"] == "pipeline_team" and "Report it" in row["next"]


def test_routes_html_escapes_and_says_who_acts():
    html = loop_view.routes_html([{"target": "t", "checks": ["<b>x</b>"], "next": "n",
                                   "auto": False},
                                  {"target": "facts_research", "checks": ["y"], "next": "m",
                                   "auto": True}])
    assert "<b>x</b>" not in html and "wb-routes" in html
    assert "Your click" in html and "On its own, then your click" in html


def test_every_check_has_a_plain_name():
    for r in _rows():
        for name in r["checks"]:
            assert "_" not in name and name[0].isupper(), name

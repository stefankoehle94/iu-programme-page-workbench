"""How it works, picture 3 (the user 2026-12-04): where a check that is still open after the
build loop goes, from config/build.yaml checks (owner) and routing, and whether that happens on
its own or waits for the user's click."""
from pathlib import Path

import yaml

from app import loop_view

ROOT = Path(__file__).resolve().parents[1]
BUILD = yaml.safe_load((ROOT / "config/build.yaml").read_text(encoding="utf-8"))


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


# ---------- the last run's gate results (Control 2026-12-04) ----------

import json  # noqa: E402

from tests.test_sixth_programme import SLUG, NAME, _run, _text, root  # noqa: E402,F401

GATES = {"at": "2026-12-04T10:00:00+00:00", "gates": [
    {"step": "research", "ok": True, "tries_used": 1, "reason": "", "missing": [],
     "history": [{"ok": False, "missing": ["hub"], "reason": "the programme's hub page is not saved intact"},
                 {"ok": True, "missing": [], "reason": ""}]},
    {"step": "facts", "ok": False, "tries_used": 1, "reason": "top fact(s) missing: price",
     "missing": ["price"], "history": []}]}


def test_gate_results_html_says_what_happened_per_step():
    html = loop_view.gate_results_html({"Z": GATES})
    assert "Research" in html and "passed after 1 re-run" in html
    assert "Facts" in html and "not good enough" in html and "price" in html


def test_plant_gate_results_escape_and_skip_bad_files():
    bad = {"Z": {"gates": [{"step": "<b>x</b>", "ok": "yes"}, "junk"]}, "Y": "junk"}
    html = loop_view.gate_results_html(bad)
    assert "<b>x</b>" not in html


def test_how_screen_shows_the_last_runs_gates(root):  # noqa: F811
    d = root / "data/pages" / SLUG
    d.mkdir(parents=True, exist_ok=True)
    (d / "step_gates.json").write_text(json.dumps(GATES), "utf-8")
    t = _text(_run(screen="how"))
    assert "Last run's checks" in t and NAME in t and "top fact(s) missing: price" in t


def test_how_screen_without_gate_results_says_so(root):  # noqa: F811
    assert "No run has gate results yet" in _text(_run(screen="how"))


def test_every_check_has_a_plain_name():
    for r in _rows():
        for name in r["checks"]:
            assert "_" not in name and name[0].isupper(), name

"""Two follow-ups from Facts' report (Control 2026-12-05):
1. superseded_for: a study model with its own value uses it; the all-models fact stays for the
   other models (Facts marks it superseded_for the models that have their own).
2. E5 snapshot quality also for term research and discover: a cookie wall is never used.
No network."""
import json

import httpx

from pipeline.build import blocks as B
from pipeline.build.inputs import writer_input
from pipeline.build import term_research as R
from pipeline.snapshot_quality import load_quality

IU = "https://www.iu.de/bachelor/x/"


def f(fid, field, value, model=None, **kw):
    return {"id": fid, "field": field, "value": value, "model": model, "quote": str(value),
            "status": "auto_accepted", **kw}


def facts():
    return [f("sm_f", "study_models", "Fernstudium", "Fernstudium", layer="study_model", url=IU + "fernstudium/"),
            f("sm_d", "study_models", "Duales Studium", "Duales Studium", layer="study_model", url=IU + "duales-studium/"),
            f("dur_all", "duration", "7 Semester", superseded_for=["Fernstudium"]),
            f("dur_f", "duration", "36 Monate", "Fernstudium")]


def _rows():
    return {r["model"]: r for r in B.build_cost_time(facts())["rows"]}


def test_planted_the_fernstudium_row_shows_its_own_duration():
    rows = _rows()
    assert rows["Fernstudium"]["duration"] == {"value": "36 Monate", "fact_id": "dur_f"}


def test_the_all_models_value_stays_for_the_model_without_its_own():
    rows = _rows()
    assert rows["Duales Studium"]["duration"] == {"value": "7 Semester", "fact_id": "dur_all"}


def test_plant_an_all_models_value_superseded_for_every_model_is_shown_for_none():
    fs = facts()
    fs[2]["superseded_for"] = ["Fernstudium", "Duales Studium"]
    rows = {r["model"]: r for r in B.build_cost_time(fs)["rows"]}
    assert all((r["duration"] or {}).get("fact_id") != "dur_all" for r in rows.values())


def test_model_cards_use_the_same_rule():
    cards = {c["model"]: c for c in B.build_model_cards(facts(), {})}
    assert any("36 Monate" in b for b in cards["Fernstudium"]["bullets"])
    assert not any("7 Semester" in b for b in cards["Fernstudium"]["bullets"])
    assert any("7 Semester" in b for b in cards["Duales Studium"]["bullets"])


def test_the_writer_is_told_which_models_an_all_models_fact_is_not_for():
    sections = [{"key": "cost_time", "fields": ["duration"]}]
    got = {x["id"]: x for x in writer_input({"name": "T"}, facts(), sections)["sections"][0]["facts"]}
    assert got["dur_all"]["not_for_models"] == ["Fernstudium"]
    assert "not_for_models" not in got["dur_f"]


def test_the_writer_and_judge_prompts_explain_not_for_models():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for p in ("writer", "judge"):
        assert "not_for_models" in (root / f"prompts/{p}.md").read_text(encoding="utf-8"), p


# ---------- E5 quality for term research and discover ----------

COOKIE_WALL = ('<html><head><title>Cookies</title></head><body><div id="cookie-banner">'
               "Wir verwenden Cookies. Bitte Zustimmen oder Akzeptieren.</div></body></html>")
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": []}}, "blocked": {"domains": []}}


def _handler(html):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})
    return handler


def test_planted_a_cookie_wall_found_by_term_research_is_not_saved(tmp_path):
    out = R.fetch_pages(["https://www.iu.de/magazin/was-ist-x/"], CFG, tmp_path / "g",
                        transport=httpx.MockTransport(_handler(COOKIE_WALL)), pause_seconds=0,
                        quality=load_quality())
    assert out["https://www.iu.de/magazin/was-ist-x/"] is None
    manifest = json.loads((tmp_path / "g" / "manifest_terms.json").read_text())
    assert "snapshot quality" in manifest["failures"][0]["reason"]


def test_the_researcher_checks_page_quality_by_default(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(R, "fetch_pages", lambda urls, cfg, out, **kw: seen.setdefault("kw", kw) and {} or {})
    rs = R.Researcher(tmp_path, CFG, {"sitemaps": []})
    rs.fetch(["https://www.iu.de/a/"])
    assert seen["kw"].get("quality") is not None


def test_planted_a_cookie_wall_found_by_discover_is_not_used(tmp_path):
    from pipeline.discover import discover
    rules = [{"id": "topic_x", "fields": ["state_recognition"], "kind": "topic",
              "urls": ["https://www.kmk.org/x.html"]}]
    cfg = {"tiers": {1: {"domains": []}, 2: {"domains": ["www.kmk.org"]}}, "blocked": {"domains": []}}
    res = discover({"slug": "t", "name": "T"}, rules, cfg, tmp_path, pause_seconds=0, backoff_seconds=0,
                   transport=httpx.MockTransport(_handler(COOKIE_WALL)), quality=load_quality())
    assert res["pages"] == [] and "snapshot quality" in res["decisions"][0]["reason"]


def test_a_plain_all_models_fact_keeps_its_old_place():
    fs = facts()
    fs[2].pop("superseded_for")
    rows = {r["model"]: r for r in B.build_cost_time(fs)["rows"]}
    assert "Duales Studium" not in rows                      # no new row, as before
    assert rows["Fernstudium"]["duration"]["fact_id"] == "dur_f"


def test_a_variant_in_superseded_for_excludes_its_family():
    fs = facts()
    fs[2]["superseded_for"] = ["Fernstudium Vollzeit"]
    fs[3]["model"] = "Fernstudium Vollzeit"
    cards = {c["model"]: c for c in B.build_model_cards(fs, {})}
    assert not any("7 Semester" in b for b in cards["Fernstudium"]["bullets"])

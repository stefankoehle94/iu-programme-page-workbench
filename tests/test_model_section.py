"""The user (Control question card, 2026-12-03): "where are the Links to the other pages like
duales and fernstudium and the explanation what it is and when is what sensible to do".
1. Each study model links to IU's live model page: the iu.de URL of that model's own facts
   (layer study_model), never a hard-coded address. Later: our own model pages (parked).
2. Section „Welches Studienmodell passt zu Dir?" near time_model: one short block per model
   (what it is, who it suits, its time model), only from that model's checked facts; each
   block ends with its iu.de link. Covered by the existing checks; a model claim without a
   fact fails."""
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.build.loop import assemble, model_family, model_links
from tests.planted_errors.build import fixtures as fx

REPO = Path(__file__).resolve().parent.parent
BUILD = yaml.safe_load((REPO / "config/build.yaml").read_text(encoding="utf-8"))
DUAL, FERN = "https://www.iu.de/bachelor/x/duales-studium/", "https://www.iu.de/bachelor/x/fernstudium/"


def mf(fid, model, field, url, layer="study_model", status="auto_accepted", authority="iu"):
    return {"id": fid, "model": model, "field": field, "value": "v", "url": url, "layer": layer,
            "status": status, "authority": authority}


FACTS = [mf("f_d1", "Duales Studium", "funding", DUAL),
         mf("f_d2", "Duales myStudium", "duration", DUAL),
         mf("f_f1", "Fernstudium", "study_start", FERN),
         mf("f_f2", "Fernstudium Vollzeit", "duration", FERN),
         mf("f_hub", None, "nc", "https://www.iu.de/bachelor/x/", layer="programme"),
         mf("f_ext", "Fernstudium", "career_pay", "https://web.arbeitsagentur.de/x", authority="external"),
         mf("f_bad", "Teilzeit", "duration", "https://evil.example/x")]


def test_links_come_from_each_models_own_iu_facts():
    links = model_links(FACTS)
    assert links["Duales Studium"] == DUAL and links["Fernstudium"] == FERN
    assert "Teilzeit" not in links                       # not an iu.de page
    assert all("iu.de" in u for u in links.values())


def test_a_variant_belongs_to_its_models_link():
    links = model_links(FACTS)
    assert model_family("Fernstudium Vollzeit", links) == "Fernstudium"
    assert model_family("Duales myStudium", links) == "Duales myStudium"      # its own page
    assert model_family("Unbekannt", links) is None


def test_config_has_the_section_right_after_why_iu():
    """Overview basics (2026-12-04): models after why / why_iu, before cost & time."""
    keys = [s["key"] for s in BUILD["sections"]]
    assert keys.index("models") == keys.index("why_iu") + 1 == keys.index("cost_time") - 1
    sec = next(s for s in BUILD["sections"] if s["key"] == "models")
    assert sec["heading"] == "Welches Studienmodell passt zu Dir?" and sec.get("models_only")
    assert "welches" in BUILD["question_words"]
    types = yaml.safe_load((REPO / "config/page_types.yaml").read_text(encoding="utf-8"))
    order = types["page_types"]["overview"]["sections"]
    assert order.index("models") == order.index("why_iu") + 1


def test_the_writer_gets_only_model_facts_for_the_section():
    from pipeline.build.inputs import writer_input
    sec = {"key": "models", "heading": "H", "fields": ["funding", "nc", "study_start"], "models_only": True}
    got = writer_input({"name": "X"}, [dict(f, quote="q") for f in FACTS[:5]], [sec])
    ids = {f["id"] for f in got["sections"][0]["facts"]}
    assert ids == {"f_d1", "f_f1"}


def _assembled():
    cfg = {**fx.build_cfg(), "sections": [
        {"key": "hero", "heading": None, "question": False, "fields": []},
        {"key": "models", "heading": "Welches Studienmodell passt zu Dir?", "question": True,
         "fields": ["funding", "study_start"], "models_only": True},
        {"key": "next_step", "heading": None, "question": False, "fields": []}]}
    out = {"title": "T", "meta_description": "M", "sections": [
        {"key": "hero", "sentences": []},
        {"key": "models", "sentences": [
            {"text": "Es gibt zwei Studienmodelle.", "type": "framing", "fact_ids": []},
            {"text": "Im Fernstudium startest Du jederzeit.", "type": "fact", "fact_ids": ["f_f1"]},
            {"text": "Im dualen Studium zahlt der Praxispartner.", "type": "fact", "fact_ids": ["f_d1"]},
            {"text": "Das Vollzeit-Fernstudium dauert 36 Monate.", "type": "fact", "fact_ids": ["f_f2"]}]},
        {"key": "next_step", "sentences": []}]}
    usable = [dict(f, quote="q") for f in FACTS if f["id"] != "f_bad"]
    return assemble(out, {"slug": "x", "name": "X"}, usable, cfg), cfg


def test_blocks_group_sentences_by_model_and_end_with_the_link():
    page, _ = _assembled()
    sec = next(s for s in page["sections"] if s["key"] == "models")
    blocks = sec["blocks"]
    assert [b["model"] for b in blocks] == [None, "Fernstudium", "Duales Studium"]
    assert blocks[0]["url"] is None and blocks[1]["url"] == FERN and blocks[2]["url"] == DUAL
    assert blocks[1]["sentence_ids"] == ["s2", "s4"]       # the Vollzeit variant joins Fernstudium


def test_render_shows_each_block_with_its_iu_link():
    from pipeline.build.render import render
    page, cfg = _assembled()
    soup = BeautifulSoup(render(page, {}, {}, {}, cfg), "html.parser")
    sec = soup.find(attrs={"data-section": "models"})
    assert [h.get_text(strip=True) for h in sec.find_all("h3")] == ["Fernstudium", "Duales Studium"]
    links = [a["href"] for a in sec.find_all("a", attrs={"data-model-link": True})]
    assert links == [FERN, DUAL]
    assert "Es gibt zwei Studienmodelle." in sec.get_text(" ")


def test_fact_box_study_model_tiles_link_to_the_model_page():
    from pipeline.build.render import render
    page = fx.good_page_with_fact_box()
    page["fact_box"] = [{"field": "study_models", "label": "Studienmodelle", "model": "Fernstudium",
                         "value": "Fernstudium", "fact_id": "f_f1"}]
    page["model_links"] = {"Fernstudium": FERN}
    soup = BeautifulSoup(render(page, {}, {}, {}, fx.build_cfg()), "html.parser")
    a = soup.find(attrs={"data-section": "fact_box"}).find("a")
    assert a and a["href"] == FERN


def test_plant_model_claim_without_a_fact_fails_claims_backed():
    from pipeline.build.gates import run_gates
    page = fx.good_page()
    page["sections"].insert(1, {"key": "models", "heading": "Welches Studienmodell passt zu Dir?",
                                "table": [], "sentences": [
                                    {"id": "s99", "text": "Das duale Studium passt zu Dir, wenn Du gern arbeitest.",
                                     "type": "fact", "fact_ids": []}]})
    html = fx.render_faq(page) if hasattr(fx, "render_faq") else ""
    gates = run_gates(page, html, fx.facts_by_id(), fx.ALLOWED,
                      {s: m["url"] for s, m in fx.SOURCE_META.items()}, fx.sources_cfg_with_external(),
                      judge=fx.judge_ok(page))
    claims = next(g for g in gates if g.name == "claims_cited")
    assert claims.status == "fail" and any("s99" in i for i in claims.issues)

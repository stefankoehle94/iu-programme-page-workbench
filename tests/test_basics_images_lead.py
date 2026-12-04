"""Overview page basics, Task B5 (spec §4.7, §5, §7 R6/R8; Control's lead contract 2026-12-04):
pictures per slot, the lead form markup, mock honesty, every picture logged."""
import json
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.build.basics_checks import check_images_logged, check_mock_honest
from pipeline.build.gates import status
from pipeline.build.render import render
from pipeline.images import select
from tests.test_basics_blocks import IU, two_model_facts
from tests.test_basics_prompts import basics_page
from tests.test_image_select import CDN, img, section

CFG = yaml.safe_load((Path(__file__).resolve().parent.parent / "config/build.yaml").read_text(encoding="utf-8"))

HUB = ("<html><body><main>"
       f'<div class="hero"><h1>Bachelor Testprogramm</h1><img src="{CDN},g_face/Hero-Bachelor-Testprogramm.webp" alt="Frau am Laptop"></div>'
       + section("karriere", "Deine Zukunft", img("role-a", "Team bespricht einen Fall"), img("role-b", "Frau berät einen Mann"))
       + section("intro", "Studiere Testprogramm", img("content-photo", "Gruppe von Leuten bei einer Diskussion"))
       + "</main></body></html>")
MODEL = ("<html><body><main>"
         + section("intro", "Fernstudium", img("fern-photo", "Frau lernt zu Hause am Laptop"))
         + "</main></body></html>")


def _root(tmp_path):
    for sid, html, meta in (("src_hub", HUB, {"role": "hub", "url": IU}),
                            ("src_fern", MODEL, {"role": "model", "url": IU + "fernstudium/"})):
        d = tmp_path / "data" / "sources" / sid
        d.mkdir(parents=True)
        (d / "snapshot.html").write_text(html, encoding="utf-8")
        (d / "meta.json").write_text(json.dumps({"id": sid, "programme": "testprogramm", "hash": "sha256:x", **meta}),
                                     encoding="utf-8")
    return tmp_path


def test_role_and_model_slots_matched_by_section_and_alt(tmp_path):
    manifest, log = select.select("testprogramm", _root(tmp_path), select.load_rules(), two_model_facts(),
                                  name="Testprogramm", level="bachelor")
    slots = {e["slot"]: e for e in manifest["images"]}
    assert slots["hero"]["source_url"].endswith("Hero-Bachelor-Testprogramm.webp")
    assert slots["role:1"]["source_url"].endswith("role-a.jpg")
    assert slots["role:2"]["source_url"].endswith("role-b.jpg")
    assert slots["model:Fernstudium"]["source_url"].endswith("fern-photo.jpg")
    assert "model:Duales Studium" in log["empty_slots"]           # no picture: the slot stays empty
    kept = {c["image_id"]: c for c in log["candidates"] if c.get("kept")}
    assert kept["fern-photo.jpg"]["slot"] == "model:Fernstudium"


def test_empty_image_slot_renders_nothing():
    soup = BeautifulSoup(render(basics_page(two_model_facts())), "html.parser")
    for card in soup.select("[data-model-cards] li, [data-role-cards] li"):
        assert card.find("img") is None
    assert all(i.get("src") for i in soup.find_all("img"))


def _imgs(*entries):
    return {"images": [dict(e) for e in entries]}


def test_images_logged_fails_without_log_entry():
    page = {"images": [{"slot": "hero", "source_url": "https://x/hero.jpg", "logged": True, "why": "hub hero"},
                       {"slot": "role:1", "source_url": "https://x/a.jpg", "logged": False, "why": None}]}
    r = check_images_logged(page, {}, CFG)
    assert status(r) == "fail" and "role:1" in " ".join(r.issues)


def test_images_logged_passes_when_every_picture_has_its_reason():
    page = {"images": [{"slot": "hero", "source_url": "https://x/hero.jpg", "logged": True, "why": "hub hero"}]}
    assert status(check_images_logged(page, {}, CFG)) == "pass"
    assert status(check_images_logged({}, {}, CFG)) == "not_run"


def test_image_log_reads_manifest_and_selection_log(tmp_path):
    from pipeline.build.blocks import image_log
    d = tmp_path / "data" / "images" / "p"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"images": [
        {"slot": "hero", "source_url": "https://x/h.jpg"}, {"slot": "role:1", "source_url": "https://x/r.jpg"}]}))
    (d / "selection_log.json").write_text(json.dumps({"candidates": [
        {"source_url": "https://x/h.jpg", "kept": True, "slot": "hero", "reason": None}]}))
    got = {e["slot"]: e for e in image_log("p", tmp_path)}
    assert got["hero"]["logged"] is True and got["role:1"]["logged"] is False
    assert image_log("none", tmp_path) == []


def test_lead_form_posts_to_local_lead_endpoint():
    facts = two_model_facts() + [{"id": "bc", "field": "brochure_contents", "status": "auto_accepted",
                                  "value": ["Alle Inhalte", "Kosten im Überblick", "Studienmodelle"], "quote": "x"}]
    soup = BeautifulSoup(render(basics_page(facts)), "html.parser")
    form = soup.find("form", attrs={"data-lead": True})
    assert form["action"] == "/lead" and form["method"].lower() == "post"      # never absolute, never iu.de
    names = {i.get("name") for i in form.find_all(["input", "select", "textarea"])}
    # Control's /lead contract (2026-12-04): urlencoded POST, these fields; the server marks mock
    assert {"programme", "interest", "first_name", "last_name", "email", "phone", "finder_answers"} <= names
    assert "mock" not in names
    assert "JSON.stringify(picked)" in str(soup)
    assert [li.get_text() for li in soup.select("[data-lead-contents] li")] == \
        ["Alle Inhalte", "Kosten im Überblick", "Studienmodelle"]
    assert form.find(attrs={"data-mock-note": True}).get_text().startswith("Testformular")
    lead_sec = form.find_parent("section")
    assert lead_sec["data-section"] == "lead"


def test_mock_honest_fails_on_sicher_uebertragen():
    html = render(basics_page(two_model_facts()))
    assert status(check_mock_honest(html, CFG)) == "pass"
    bad = html.replace("Testformular: Deine Angaben bleiben auf diesem Rechner.",
                       "Deine Daten werden sicher übertragen.")
    r = check_mock_honest(bad, CFG)
    assert status(r) == "fail" and "sicher übertragen" in " ".join(r.issues)


def test_mock_honest_not_run_without_a_form():
    assert status(check_mock_honest("<html><body><p>x</p></body></html>", CFG)) == "not_run"


def test_the_finder_posts_nothing():
    soup = BeautifulSoup(render(basics_page(two_model_facts(), "finder")), "html.parser")
    finder = soup.find(attrs={"data-interactive": "finder"})
    assert finder.name == "form" and not finder.get("action") and not finder.get("method")


def contract_facts():
    """Every field in the Facts contract (shared plan §Facts, value shapes exactly as written there)."""
    from tests.test_basics_blocks import f
    return two_model_facts() + [
        f("cr1", "career_roles", {"role": "Berater:in", "description": "Du berätst Familien."}, authority="external"),
        f("cr2", "career_roles", {"role": "Fallmanager:in", "description": "Du begleitest Fälle."}, authority="external"),
        f("loc", "locations", ["Berlin", "Hamburg"], "Duales Studium", virtual_campus=True),
        f("tm", "trial_month", "4 Wochen kostenlos testen", "Fernstudium"),
        f("cc", "contact_channels", [{"kind": "phone", "label": "+49 30 000 00 00"},
                                     {"kind": "email", "label": "beratung@example.org"}]),
        f("bc", "brochure_contents", ["Alle Inhalte", "Kosten im Überblick"]),
        f("rt", "rating", {"score": "4,6", "scale": "5", "label": "Bewertungsportal"}),
        f("aw", "award", {"name": "Testpreis", "year": "2025"}),
        f("wh_fv", "weekly_hours", "40 Stunden", "Fernstudium Vollzeit"),
        f("wh_ft", "weekly_hours", "30 Stunden", "Fernstudium Teilzeit I"),
        f("pr", "professional_recognition", "staatliche Anerkennung als Testberuf"),
    ]


def test_all_contract_fields_render_every_block():
    """Control 2026-12-04: when Facts delivers the missing fields, every block fills without code
    changes. One fixture with every contract field; each block must render with its fact."""
    soup = BeautifulSoup(render(basics_page(contract_facts())), "html.parser")
    assert soup.select_one("[data-hook]")
    assert len(soup.select("[data-chips] li")) == 3                               # Abschluss, Dauer, Kosten
    assert [li["data-kind"] for li in soup.select("[data-proof] li")] == ["recognition", "rating", "award"]
    assert [li["data-model"] for li in soup.select("[data-model-cards] > li")] == ["Duales Studium", "Fernstudium"]
    assert soup.select_one('[data-interactive="finder"] fieldset')
    heads = [th.get_text() for th in soup.select("[data-cost-time] thead th")]
    assert "Stunden pro Woche" in heads
    assert {td.get("data-fact-ids") for td in soup.select("[data-cost-time] td")} >= {"wh_fv", "wh_ft"}
    assert [h.get_text() for h in soup.select("[data-role-cards] h3")] == ["Berater:in", "Fallmanager:in"]
    assert [li["data-kind"] for li in soup.select("[data-contact] li")] == ["phone", "email"]
    assert [li.get_text() for li in soup.select("[data-lead-contents] li")] == ["Alle Inhalte", "Kosten im Überblick"]
    assert soup.find("form", attrs={"data-lead": True})["action"] == "/lead"


def test_plant_each_missing_contract_field_drops_only_its_block():
    full = contract_facts()
    cases = {"career_roles": "[data-role-cards]", "contact_channels": "[data-contact]",
             "brochure_contents": "[data-lead-contents]"}
    for field, sel in cases.items():
        soup = BeautifulSoup(render(basics_page([x for x in full if x["field"] != field])), "html.parser")
        assert soup.select_one(sel) is None, field
        assert soup.select_one("[data-model-cards]") and soup.select_one("[data-chips]")
    soup = BeautifulSoup(render(basics_page([x for x in full if x["field"] not in ("rating", "award")])), "html.parser")
    assert [li["data-kind"] for li in soup.select("[data-proof] li")] == ["recognition"]
    soup = BeautifulSoup(render(basics_page([x for x in full if x["field"] != "weekly_hours"])), "html.parser")
    assert "Stunden pro Woche" not in [th.get_text() for th in soup.select("[data-cost-time] thead th")]

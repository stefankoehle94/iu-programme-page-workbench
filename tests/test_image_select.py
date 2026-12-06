"""Reproducible picture selection (pipeline/images/select.py, rules in config/images.yaml).
Planted candidates for every rule; same inputs must give the same manifest. Offline."""
import json
from pathlib import Path

import pytest

from pipeline.images import select

REPO = Path(__file__).resolve().parents[1]
CDN = "https://res.cloudinary.com/iugroup/image/upload/q_auto:eco,c_fill,dpr_auto,w_1220,f_jpg"


def img(name, alt="", ar="ar_2:1"):
    return f'<img src="{CDN},{ar},g_face/{name}.jpg" alt="{alt}">'


def section(sid, heading, *imgs):
    return f'<section id="{sid}" data-component="content-section"><h2>{heading}</h2>{"".join(imgs)}</section>'


HUB = ('<html><body><nav><a href="/bachelor/testprogramm/">Testprogramm</a>'
       '<a href="/bachelor/pflege/">Pflege</a><a href="/master/mba/">Master of Business Administration</a></nav>'
       "<main>"
       '<div class="hero"><h1>Bachelor Testprogramm</h1>'
       f'<img src="{CDN},g_face/Hero-Bachelor-Testprogramm.webp" alt="Bachelor Testprogramm: Frau am Laptop, AI-generated">'
       f'<img src="{CDN},g_face/Siegel_1._Platz.png" alt="">'
       '<img src="https://res.cloudinary.com/iugroup/image/upload/ai-label" alt=""></div>'
       + section("intro", "Studiere Testprogramm", img("content-photo", "Gruppe von Leuten bei einer Diskussion"))
       + section("v-3", "Deine Zukunft", img("career-photo", "Karrieremöglichkeit “Projektleitung”: Team plant ein Projekt"),
                 img("therapy", "Zwei Frauen bei Therapiesitzung"),
                 img("psy", "Psychologin spricht mit kleinem Jungen"),
                 f'<img src="{CDN},ar_16:9/04%20-%20Karriere/MBA/Health/mba-photo.jpg" alt="Frau hält Vortrag">')
       + section("v-9", "Lerne Deine Studiengangsleitungen kennen", img("prof", "Prof. Dr. Muster", "ar_1:1"))
       + section("v-10", "Diese Studiengänge könnten Dich auch interessieren", img("other", "Bachelor Pflege: Frau im Flur, AI-generated"))
       + section("v-11", "Mehr", img("no-alt", ""), img("seal", "staatlich anerkannte Hochschule"),
                 img("logo-svg", "x").replace("f_jpg", "f_svg"),
                 img("other-prog", "Titelbild für Infoseite “Bachelor Business Administration”: Studentin lächelt"),
                 img("spare-photo", "Mann am Schreibtisch, AI-generated"))
       + "</main></body></html>")


@pytest.fixture
def root(tmp_path):
    d = tmp_path / "data" / "sources" / "src_test_hub"
    d.mkdir(parents=True)
    (d / "snapshot.html").write_text(HUB, encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"id": "src_test_hub", "programme": "testprogramm",
                                             "role": "hub", "hash": "sha256:abc"}), encoding="utf-8")
    return tmp_path


def run(root, facts=None):
    return select.select("testprogramm", root, select.load_rules(), facts or [], name="Testprogramm",
                         level="bachelor")


def by_file(log):
    return {c["image_id"]: c for c in log["candidates"]}


# ---------- each rule ----------

@pytest.mark.parametrize("image_id, rule", [
    ("Siegel_1._Platz.png", "seal_or_award"),
    ("ai-label", "ai_label_overlay"),
    ("prof.jpg", "portrait"),
    ("other.jpg", "not_this_section"),
    ("no-alt.jpg", "no_alt_text"),
    ("seal.jpg", "seal_or_award"),
    ("logo-svg.jpg", "vector_graphic"),
    ("other-prog.jpg", "other_programme"),
    ("therapy.jpg", "implies_licensed_profession"),
    ("psy.jpg", "implies_licensed_profession"),
    ("mba-photo.jpg", "other_degree_level"),
])
def test_planted_candidate_is_excluded_by_its_rule(root, image_id, rule):
    _, log = run(root)
    c = by_file(log)[image_id]
    assert c["kept"] is False and c["rule"] == rule, c
    assert c["reason"]


def test_kept_pictures_fill_the_slots(root):
    manifest, _ = run(root)
    slots = {e["slot"]: e for e in manifest["images"]}
    assert slots["hero"]["source_url"].endswith("Hero-Bachelor-Testprogramm.webp")
    assert slots["content"]["source_url"].endswith("content-photo.jpg")
    assert slots["role:1"]["source_url"].endswith("career-photo.jpg")
    assert slots["why_iu"]["source_url"].endswith("spare-photo.jpg")      # spare fills the gap


def test_alt_comes_from_iu_cleaned_and_ai_label_from_iu(root):
    manifest, _ = run(root)
    slots = {e["slot"]: e for e in manifest["images"]}
    assert slots["hero"]["alt"] == "Frau am Laptop" and slots["hero"]["ai_generated"] is True
    assert slots["role:1"]["alt"] == "Team plant ein Projekt" and slots["role:1"]["ai_generated"] is False
    for e in manifest["images"]:
        assert e["alt_source"] == "iu"


@pytest.mark.parametrize("p0,p1,p2", [
    ("approved", "Mit dem Abschluss erhältst Du die Approbation als Psychotherapeut:in.", True),
    ("rejected", "Approbation als Psychotherapeut:in", False),
], ids=['test_profession_photo_is_kept_when_a_usable_fact_grants_the_title', 'test_a_rejected_fact_does_not_grant_the_title'])
def test_profession_photo_is_kept_when_a_usable_fact_grants_the_title(root, p0, p1, p2):
    facts = [{"field": "career_fields", "status": p0,
              "value": p1}]
    _, log = run(root, facts)
    assert by_file(log)["therapy.jpg"]["kept"] is p2


@pytest.mark.parametrize("raw, alt, ai", [
    ("Bachelor Soziale Arbeit: Frau mit Gruppe von Kindern, AI-generated", "Frau mit Gruppe von Kindern", True),
    (", AI-generated", "", True),
    ("Karrieremöglichkeit “Controller:in”: Frau arbeitet am Laptop im Büro", "Frau arbeitet am Laptop im Büro", False),
    ('Titelbild für Studiengangseite "myStudium BWL": Frau in Büro mit Tablet in der Hand, AI-generated',
     "Frau in Büro mit Tablet in der Hand", True),
    ("Karrierebild für Studiengangseite duales Studium Gesundheitsmanagement", "", False),
    ("Gruppe von Leuten bei einer Diskussion", "Gruppe von Leuten bei einer Diskussion", False),
])
def test_alt_cleanup(raw, alt, ai):
    assert select.clean_alt(raw, select.load_rules()) == (alt, ai)


def test_no_hero_is_reported_not_invented(root):
    html = HUB.replace("Hero-Bachelor-Testprogramm.webp", "Hero.webp").replace(
        "Bachelor Testprogramm: Frau am Laptop, AI-generated", "")
    (root / "data/sources/src_test_hub/snapshot.html").write_text(html, encoding="utf-8")
    manifest, log = run(root)
    assert "hero" not in {e["slot"] for e in manifest["images"]}
    assert "hero" in log["empty_slots"]


# ---------- reproducible ----------

def test_same_inputs_give_the_same_manifest(root):
    assert run(root) == run(root)


def test_programme_names_are_not_in_the_code():
    code = (REPO / "pipeline" / "images" / "select.py").read_text(encoding="utf-8").lower()
    for name in ("soziale", "psycholog", "betriebswirtschaft", "gesundheitsmanagement"):
        assert name not in code


def test_a_manifest_is_generated_and_reproducible(tmp_path):
    """A selection from the same snapshots gives the same manifest every time, marked as made by
    the pipeline. On a fixture root, never the live data/ (Control audit 2026-12-05)."""
    from tests.test_image_fit import _root
    root = _root(tmp_path, with_other=False)
    rules = select.load_rules()
    first, _ = select.select("testprogramm", root, rules, [], name="Testprogramm", level="bachelor")
    again, _ = select.select("testprogramm", root, rules, [], name="Testprogramm", level="bachelor")
    assert first["generated_by"] == "pipeline.images.select" and first["images"]
    assert json.dumps(first, sort_keys=True) == json.dumps(again, sort_keys=True)


def test_plant_a_changed_snapshot_changes_the_manifest(tmp_path):
    from tests.test_image_fit import _root
    root = _root(tmp_path, with_other=False)
    rules = select.load_rules()
    before, _ = select.select("testprogramm", root, rules, [], name="Testprogramm", level="bachelor")
    snap = root / "data" / "sources" / "src_hub" / "snapshot.html"
    snap.write_text(snap.read_text(encoding="utf-8").replace("Frau am Laptop", "Mann am Tisch"), encoding="utf-8")
    after, _ = select.select("testprogramm", root, rules, [], name="Testprogramm", level="bachelor")
    assert before["images"] != after["images"]

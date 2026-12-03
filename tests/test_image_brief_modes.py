"""Pictures for programmes without an IU page: the brief's images.mode (Stefan 2026-12-02).
upload | pool | generate (→ none, logged) | none. Programmes with an IU page keep their snapshots."""
import json
import shutil
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

from pipeline.images import reuse, select

REPO = Path(__file__).resolve().parents[1]
CDN = "https://res.cloudinary.com/iugroup/image/upload/q_auto:eco,c_fill,dpr_auto,w_1220,f_jpg,ar_2:1,g_face"
PLANTED = REPO / "tests" / "planted_errors" / "design"


def _img(name, alt):
    return f'<img src="{CDN}/{name}.jpg" alt="{alt}">'


SOURCE_HUB = ('<html><body><nav><a href="/bachelor/alt/">Altprogramm</a></nav><main>'
              f'<div class="hero"><h1>Bachelor Altprogramm</h1><img src="{CDN}/hero-alt.jpg" '
              'alt="Bachelor Altprogramm: Frau mit Gruppe von Kindern, AI-generated"></div>'
              '<section id="karriere"><h2>Deine Zukunft</h2>'
              + _img("kinder-garten", "Erzieherin spielt mit Kindern im Garten")
              + _img("campus-kinder", "Studentin mit Kindern auf dem Campus")
              + _img("psy", "Psychologin spricht mit Kindern")
              + _img("laptop", "Mann am Laptop")
              + "</section></main></body></html>")


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config" / "images.yaml", tmp_path / "config" / "images.yaml")
    shutil.copy(REPO / "config" / "build.yaml", tmp_path / "config" / "build.yaml")
    (tmp_path / "config" / "programmes.yaml").write_text(yaml.safe_dump({"programmes": [
        {"slug": "alt", "name": "Altprogramm", "hub_url": "https://www.iu.de/bachelor/alt/"},
        {"slug": "neu", "name": "Neuprogramm", "hub_url": None}]}), encoding="utf-8")
    d = tmp_path / "data" / "sources" / "src_alt_hub"
    d.mkdir(parents=True)
    (d / "snapshot.html").write_text(SOURCE_HUB, encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"id": "src_alt_hub", "programme": "alt", "role": "hub",
                                             "hash": "sha256:x"}), encoding="utf-8")
    (tmp_path / "data" / "briefs").mkdir(parents=True)
    return tmp_path


def brief(root, images):
    (root / "data" / "briefs" / "neu.yaml").write_text(
        yaml.safe_dump({"slug": "neu", "name": "Neuprogramm", "images": images}, allow_unicode=True),
        encoding="utf-8")


def sel(root, facts=None):
    return select.select("neu", root, select.load_rules(root), facts or [])


def by_id(log):
    return {c["image_id"]: c for c in log["candidates"]}


# ---------- none / generate ----------

def test_mode_none_gives_no_pictures_and_says_so(root):
    brief(root, {"mode": "none"})
    manifest, log = sel(root)
    assert manifest["images"] == [] and manifest["mode"] == "none" and log["mode"] == "none"


def test_mode_generate_leaves_every_slot_to_the_fallbacks(root):
    """Since 2026-12-03: select() picks no IU picture; run() → stock.fill (Pexels, FLUX)."""
    brief(root, {"mode": "generate"})
    manifest, log = sel(root)
    assert manifest["images"] == [] and manifest["mode"] == "generate"
    assert "fallbacks" in log["note"] and log["empty_slots"]


def test_no_brief_and_no_snapshot_means_none(root):
    manifest, log = sel(root)
    assert manifest["images"] == [] and "no brief" in log["note"]


def test_unknown_mode_is_none_with_a_note(root):
    brief(root, {"mode": "steal"})
    manifest, log = sel(root)
    assert manifest["images"] == [] and "unknown" in log["note"]


# ---------- upload ----------

def _upload(root, **over):
    folder = root / "data" / "briefs" / "neu"
    folder.mkdir(exist_ok=True)
    (folder / "hero.jpg").write_bytes(b"\xff\xd8jpeg")
    entry = {"slot": "hero", "file": "hero.jpg", "source": "IU Marketing, Shooting 2026-11",
             "alt": "Studentin lernt am Küchentisch", "rights": "IU, internal use"}
    entry.update(over)
    brief(root, {"mode": "upload", "files": [entry]})


def test_upload_uses_the_brief_file_with_its_source_and_alt(root):
    _upload(root)
    manifest, log = sel(root)
    [e] = manifest["images"]
    assert e["slot"] == "hero" and e["origin"] == "upload" and e["source"].startswith("IU Marketing")
    assert e["alt"] == "Studentin lernt am Küchentisch" and e["alt_source"] == "brief"


@pytest.mark.parametrize("over, rule", [
    ({"alt": ""}, "no_alt_text"),
    ({"alt": "Staatlich anerkannte Hochschule, Platz 1"}, "claim_in_alt"),
    ({"alt": "Psychologin im Gespräch"}, "implies_licensed_profession"),
    ({"file": "missing.jpg"}, "upload_file_missing"),
    ({"source": ""}, "upload_no_source"),
    ({"slot": "sidebar"}, "unknown_slot"),
])
def test_planted_upload_errors_are_excluded(root, over, rule):
    _upload(root, **over)
    manifest, log = sel(root)
    assert manifest["images"] == []
    assert log["candidates"][0]["rule"] == rule, log


# ---------- pool ----------

def test_pool_picks_by_topic_and_excludes_specifics(root):
    brief(root, {"mode": "pool", "topics": ["Kinder"]})
    manifest, log = sel(root)
    c = by_id(log)
    assert c["campus-kinder.jpg"]["rule"] == "pool_study_model_or_place"
    assert c["psy.jpg"]["rule"] == "implies_licensed_profession"
    assert c["laptop.jpg"]["rule"] == "pool_no_topic_match"
    picked = {e["source_url"].rsplit("/", 1)[-1] for e in manifest["images"]}
    assert picked == {"hero-alt.jpg", "kinder-garten.jpg"}
    for e in manifest["images"]:
        assert e["origin"] == "pool" and "Kinder" in e["pool_reason"] and e["source_id"] == "src_alt_hub"


def test_pool_without_topics_picks_nothing(root):
    brief(root, {"mode": "pool"})
    manifest, log = sel(root)
    assert manifest["images"] == [] and "topics" in log["note"]


def test_pool_is_deterministic(root):
    brief(root, {"mode": "pool", "topics": ["Kinder"]})
    assert sel(root) == sel(root)


def test_programme_with_its_own_page_ignores_the_brief(root):
    (root / "data" / "briefs" / "alt.yaml").write_text(yaml.safe_dump({"images": {"mode": "none"}}),
                                                       encoding="utf-8")
    manifest, _ = select.select("alt", root, select.load_rules(root), [])
    assert manifest["images"] and manifest["mode"] == "snapshots"


# ---------- template without pictures ----------

def test_page_without_pictures_shows_the_no_photo_hero():
    from pipeline.build.render import render
    from tests.planted_errors.build import fixtures as fx
    soup = BeautifulSoup(render(fx.good_page()), "html.parser")
    hero = soup.find("section", attrs={"data-section": "hero"})
    assert hero.find("img") is None
    frame = hero.select_one(".frame.no-photo")
    assert frame is not None and frame.get("aria-hidden") == "true"
    assert reuse.page_design_problems(str(soup)) == []


def test_planted_hero_without_photo_and_without_frame_fails():
    html = (PLANTED / "hero_without_photo_or_frame.html").read_text(encoding="utf-8")
    assert any("hero" in p for p in reuse.page_design_problems(html))

"""IU look for generated pages (templates/, pipeline/images/reuse.py): the page still has exactly
one primary CTA, loads nothing from another host, and every reused picture carries its source.
Planted errors in tests/planted_errors/design/ must fail."""
import copy
import json
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from pipeline.build.render import render
from pipeline.checks.text import check_one_primary_cta, load_rules
from pipeline.images import reuse
from tests.planted_errors.build import fixtures as fx

REPO = Path(__file__).resolve().parents[1]
PLANTED = REPO / "tests" / "planted_errors" / "design"
REAL_PAGE = REPO / "tests/fixtures/real/data/pages/soziale-arbeit/page.json"   # frozen copy


def real_html() -> str:
    return render(json.loads(REAL_PAGE.read_text(encoding="utf-8")))


# ---------- planted errors must fail ----------

def test_planted_second_primary_cta_fails():
    html = (PLANTED / "second_primary_cta.html").read_text(encoding="utf-8")
    assert not check_one_primary_cta(html, load_rules()).passed


@pytest.mark.parametrize("name", ["external_script.html", "external_image_font.html"])
def test_planted_external_resource_is_found(name):
    html = (PLANTED / name).read_text(encoding="utf-8")
    assert reuse.external_refs(html)


def test_external_image_font_finds_every_kind():
    found = reuse.external_refs((PLANTED / "external_image_font.html").read_text(encoding="utf-8"))
    joined = " ".join(found)
    for part in ("fonts.googleapis.com", "x.woff2", "hero.jpg", "x.jpg"):
        assert part in joined


@pytest.mark.parametrize("snippet", [
    '<base href="https://evil.example/">',
    '<meta http-equiv="refresh" content="0; url=https://evil.example/">',
    '<svg><image href="https://res.cloudinary.com/x.jpg"/></svg>',
    '<svg><use xlink:href="https://www.iu.de/sprite.svg#i"/></svg>',
    '<div style="background:image-set(\'https://www.iu.de/a.jpg\' 1x)"></div>',
    '<iframe srcdoc="&lt;img src=&quot;https://www.iu.de/a.jpg&quot;&gt;"></iframe>',
    '<img srcset="data:image/png;base64,AA 1x,\n https://www.iu.de/b.jpg\t2x" alt="a">',
])
def test_planted_other_loading_paths_are_found(snippet):
    assert reuse.external_refs(f"<html><head></head><body>{snippet}</body></html>")


def test_canonical_link_is_not_a_load():
    assert reuse.external_refs('<link rel="canonical" href="https://www.iu.de/x/">') == []


def test_local_refs_are_not_external():
    html = ('<html><body><a href="#next_step">x</a><img src="data:image/jpeg;base64,AA" alt="a">'
            '<a data-cta="primary" href="#">B</a></body></html>')
    assert reuse.external_refs(html) == []


# ---------- the real rendered page ----------

def test_real_page_one_primary_cta_and_nothing_external():
    html = real_html()
    assert check_one_primary_cta(html, load_rules()).passed
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find("script") is None
    assert reuse.external_refs(html) == []


def test_real_page_images_have_alt_and_hero_photo():
    # the frozen page as it was built with its reused IU pictures (programme images were wiped
    # with the reset of 2026-12-02; a fresh render has the frame-and-icon hero instead)
    soup = BeautifulSoup((REAL_PAGE.parent / "default.html").read_text(encoding="utf-8"),
                         "html.parser")
    imgs = soup.find_all("img")
    assert imgs, "expected reused IU pictures on the page"
    for img in imgs:
        assert (img.get("alt") or "").strip(), "every reused picture needs a real alt text"
        assert img["src"].startswith("data:image/")
    hero = soup.find("section", attrs={"data-section": "hero"})
    assert hero.find("img") is not None


def test_programme_without_pictures_still_renders():
    html = render(fx.good_page(), build_cfg=fx.legacy_build_cfg())   # legacy-section fixture page
    soup = BeautifulSoup(html, "html.parser")
    assert len(soup.find_all(attrs={"data-cta": "primary"})) == 3      # hero, cost, end (2026-12-03)
    hero = soup.find("section", attrs={"data-section": "hero"})
    assert hero.find("img") is None
    assert reuse.external_refs(html) == []


# ---------- picture provenance ----------

def _good_manifest(tmp_path):
    snap_dir = tmp_path / "data" / "sources" / "src_x"
    snap_dir.mkdir(parents=True)
    url = "https://res.cloudinary.com/iugroup/image/upload/w_1220/hero.jpg"
    (snap_dir / "snapshot.html").write_text(f'<img src="{url}" alt="">', encoding="utf-8")
    img_dir = tmp_path / "data" / "images" / "testprogramm"
    img_dir.mkdir(parents=True)
    (img_dir / "hero.jpg").write_bytes(b"jpegbytes")
    entry = {"slot": "hero", "file": "hero.jpg", "source_url": url, "source_id": "src_x",
             "fetched_at": "2026-12-02T02:55:00Z", "sha256": reuse.sha256(b"jpegbytes"),
             "alt": "Frau mit Gruppe von Kindern", "ai_generated": True,
             "rights": "reuse allowed by Stefan 2026-12-02"}
    return {"programme": "testprogramm", "images": [entry]}


def test_good_manifest_has_no_problems(tmp_path):
    assert reuse.image_problems(_good_manifest(tmp_path), tmp_path) == []


@pytest.mark.parametrize("change, expect", [
    (lambda e: e.update(source_url="https://example.com/hero.jpg"), "host"),
    (lambda e: e.update(source_url="https://res.cloudinary.com/iugroup/image/upload/other.jpg"), "snapshot"),
    (lambda e: e.update(alt=""), "alt"),
    (lambda e: e.pop("fetched_at"), "fetched_at"),
    (lambda e: e.update(sha256="0" * 64), "hash"),
    (lambda e: e.update(slot="sidebar"), "slot"),
    (lambda e: e.update(alt="Staatlich anerkannte Hochschule, Platz 1"), "claim"),
    (lambda e: e.update(source_url="https://res.cloudinary.com/iugroup/image/upload/w_1220/he"), "snapshot"),
    (lambda e: e.update(file="../hero.jpg"), "plain name"),
    (lambda e: e.update(slot="logo"), "slot"),
])
def test_planted_manifest_errors(tmp_path, change, expect):
    m = _good_manifest(tmp_path)
    change(m["images"][0])
    problems = reuse.image_problems(m, tmp_path)
    assert any(expect in p for p in problems), problems


def test_planted_duplicate_slot(tmp_path):
    m = _good_manifest(tmp_path)
    m["images"].append(dict(m["images"][0]))
    assert any("used twice" in p for p in reuse.image_problems(m, tmp_path))


def test_planted_font_hash_mismatch(tmp_path):
    m = _good_manifest(tmp_path)
    (tmp_path / "data" / "images" / "testprogramm" / "f.woff2").write_bytes(b"font")
    m["fonts"] = [{"weight": 400, "file": "f.woff2", "source_url": "https://www.iu.de/f.woff2",
                   "sha256": "0" * 64, "fetched_at": "2026-12-02T00:00:00Z", "rights": "OFL"}]
    assert any("hash" in p for p in reuse.image_problems(m, tmp_path))


def test_committed_manifests_are_clean(tmp_path):
    """The committed image manifests (today the shared logo + fonts) against the frozen
    snapshots they name (data/sources was wiped on 2026-12-02). Only git-tracked files: a
    programme's untracked build output is never read by a test (Control 2026-12-03)."""
    import shutil
    shutil.copytree(REPO / "tests/fixtures/site_assets", tmp_path / "data" / "images" / "_site")
    shutil.copytree(REPO / "tests/fixtures/real/data/sources", tmp_path / "data" / "sources")
    paths = sorted((tmp_path / "data" / "images").glob("*/manifest.json"))
    assert paths, "no committed manifest to check (never a vacuous pass)"
    for path in paths:
        m = json.loads(path.read_text(encoding="utf-8"))
        assert reuse.image_problems(m, tmp_path) == [], path


def test_generated_assets_are_in_sync(tmp_path):
    """templates/assets.j2 and templates/fonts.css are generated from data/images/_site only
    (here its frozen copy, tests/fixtures/site_assets: never the live data/)."""
    import shutil
    shutil.copytree(REPO / "tests/fixtures/site_assets", tmp_path / "data" / "images" / "_site")
    shutil.copytree(REPO / "config", tmp_path / "config")
    assert reuse.assets_template(tmp_path) == (REPO / "templates" / "assets.j2").read_text(encoding="utf-8")
    assert reuse.fonts_css(tmp_path) == (REPO / "templates" / "fonts.css").read_text(encoding="utf-8")


# ---------- logo only with the case-study banner; header button = same next step (Stefan 2026-12-02) ----------

@pytest.mark.parametrize("name, expect", [
    ("logo_without_banner.html", "banner"),
    ("header_button_other_target.html", "same target"),
    ("header_button_primary_style.html", "outline"),
    ("header_button_marked_primary.html", "header"),
])
def test_planted_brand_and_header_errors(name, expect):
    problems = reuse.page_design_problems((PLANTED / name).read_text(encoding="utf-8"))
    assert any(expect in p for p in problems), problems


def test_real_page_logo_has_banner_and_header_button_follows_the_rules():
    html = real_html()
    assert reuse.page_design_problems(html) == []
    soup = BeautifulSoup(html, "html.parser")
    banner = soup.find(attrs={"data-case-banner": True})
    assert banner is not None and "Fallstudie" in banner.get_text()
    header_ctas = soup.find("header").find_all(attrs={"data-cta": True})
    assert len(header_ctas) == 1 and header_ctas[0]["data-cta"] == "secondary"



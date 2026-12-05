"""Control (2026-12-03, first real Rebuild): a build wrote committed files (templates/assets.j2,
data/images/_site/manifest.json) in the shared checkout, and a test read the live untracked
data/images. Generated per-programme output must never touch committed files; the committed
site assets (logo, fonts) change only when they are missing."""
import base64
import json
import shutil
from pathlib import Path

from pipeline.build.render import picture_slots
from pipeline.images import reuse, select

REPO = Path(__file__).resolve().parent.parent
SITE = REPO / "tests" / "fixtures" / "site_assets"      # frozen copy of the committed data/images/_site


def site_root(dest: Path) -> Path:
    """A root with the site assets, templates and config: never the live data/."""
    shutil.copytree(SITE, dest / "data" / "images" / "_site")
    for rel in ("templates", "config"):
        shutil.copytree(REPO / rel, dest / rel)
    return dest
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def test_assets_template_holds_only_site_assets(tmp_path):
    text = reuse.assets_template(site_root(tmp_path))
    assert "set logo" in text and "case_banner" in text
    assert "set images" not in text                 # programme pictures are not in a template


def test_render_reads_programme_pictures_at_render_time(tmp_path):
    folder = tmp_path / "data" / "images" / "p"
    folder.mkdir(parents=True)
    (folder / "a.png").write_bytes(PNG)
    (folder / "manifest.json").write_text(json.dumps({"programme": "p", "images": [
        {"slot": "hero", "file": "a.png", "alt": "Eine Person lernt", "ai_generated": True}]}))
    pics = picture_slots("p", tmp_path)
    assert pics["hero"]["alt"] == "Eine Person lernt" and pics["hero"]["ai"] is True
    assert pics["hero"]["src"].startswith("data:image/png;base64,")
    assert picture_slots("nothing", tmp_path) == {}


def test_plant_programme_images_run_leaves_committed_files_alone(tmp_path, monkeypatch):
    """select.run for a programme must not rewrite the committed site manifest or templates."""
    site_root(tmp_path)
    before = {p: p.read_bytes() for p in [tmp_path / "data/images/_site/manifest.json",
                                          tmp_path / "templates/assets.j2",
                                          tmp_path / "templates/fonts.css"]}
    monkeypatch.setattr(select, "select", lambda slug, root, rules: (
        {"programme": slug, "mode": "none", "images": []},
        {"programme": slug, "mode": "none", "candidates": [], "empty_slots": []}))
    monkeypatch.setattr(select, "_download", lambda *a, **k: [])
    monkeypatch.setattr(select, "snapshots", lambda slug, root: [])
    select.run(["p"], root=tmp_path)
    for path, data in before.items():
        assert path.read_bytes() == data, path

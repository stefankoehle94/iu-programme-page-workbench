"""The suite never reads or writes the checkout's own data/images (the Workbench's programme
pictures, untracked). With them present, 3 tests errored in the main checkout (2026-12-06):
render() took the pictures from the repo. tests/conftest.py redirects that folder once."""
from pipeline.build.blocks import image_log
from pipeline.images import reuse
from pipeline.step_gates import images_gate

LIVE = reuse.ROOT / reuse.IMAGES


def test_plant_the_repo_root_never_reaches_the_live_images(live_hits):
    assert reuse.images_dir(reuse.ROOT) != LIVE
    reuse.picture_slots("soziale-arbeit")
    reuse.load_manifest("soziale-arbeit")
    assert [h for h in live_hits if "images" in str(h)] == []


def test_a_tmp_root_keeps_its_own_pictures(tmp_path):
    folder = tmp_path / reuse.IMAGES / "x"
    assert reuse.images_dir(tmp_path) / "x" == folder
    folder.mkdir(parents=True)
    (folder / "a.jpg").write_bytes(b"\xff\xd8\xff")
    (folder / "manifest.json").write_text(
        '{"images": [{"slot": "hero", "file": "a.jpg", "alt": "Ein Bild"}]}', encoding="utf-8")
    assert reuse.picture_slots("x", tmp_path)["hero"]["alt"] == "Ein Bild"


def test_every_reader_goes_through_the_redirect(live_hits):
    folder = reuse.images_dir(reuse.ROOT) / "zz-planted"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(
        '{"images": [{"slot": "hero", "source_url": "https://www.iu.de/a.jpg"}]}', encoding="utf-8")
    assert images_gate("zz-planted")["ok"] is True
    assert [r["slot"] for r in image_log("zz-planted", reuse.ROOT)] == ["hero"]
    assert reuse.load_manifest(reuse.SITE)["fonts"]          # the frozen logo and fonts
    assert [h for h in live_hits if "images" in str(h)] == []

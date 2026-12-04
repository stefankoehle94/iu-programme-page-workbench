"""E6 image fit eval (Control 2026-12-04, the user: "All core evals"; docs/reviews/2026-12-04_eval-
coverage.md). A picture belongs to this programme and its slot:
- its source page lies under this programme's own iu.de page (hub path);
- IU's alt text names no other programme (config/programmes.yaml or IU's menu);
- it carries no word config images.yaml `slot_fit.<slot>.avoid_words` lists for that slot.
A mismatch takes the next candidate or leaves the slot empty, logged. No network."""
import json

import yaml

from pipeline.images import select
from tests.test_image_select import CDN, img, section

IU = "https://www.iu.de/bachelor/testprogramm/"
OTHER = "https://www.iu.de/bachelor/anderes-programm/"

HUB = ("<html><body><main>"
       f'<div class="hero"><h1>Bachelor Testprogramm</h1><img src="{CDN}/Hero-Testprogramm.webp" alt="Frau am Laptop"></div>'
       + section("karriere", "Deine Zukunft", img("role-a", "Team bespricht einen Fall"),
                 img("role-psy", "Studierende der Psychologie im Hörsaal"),
                 img("role-campus", "Campus Gebäude von außen"), img("role-b", "Frau berät einen Mann"))
       + "</main></body></html>")
OTHER_PAGE = ("<html><body><main>"
              + section("intro", "Studiere es", img("other-photo", "Gruppe von Leuten bei einer Diskussion"))
              + "</main></body></html>")


def _root(tmp_path, with_other=True):
    pages = [("src_hub", HUB, {"role": "hub", "url": IU})]
    if with_other:     # planted: another programme's page saved under this programme's name
        pages.append(("src_other", OTHER_PAGE, {"role": "model", "url": OTHER}))
    for sid, html, meta in pages:
        d = tmp_path / "data" / "sources" / sid
        d.mkdir(parents=True)
        (d / "snapshot.html").write_text(html, encoding="utf-8")
        (d / "meta.json").write_text(json.dumps({"id": sid, "programme": "testprogramm", "hash": "sha256:x", **meta}),
                                     encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "programmes.yaml").write_text(yaml.safe_dump({"programmes": [
        {"slug": "testprogramm", "name": "Testprogramm", "hub_url": IU},
        {"slug": "psychologie", "name": "Psychologie", "hub_url": "https://www.iu.de/bachelor/psychologie/"}]}),
        encoding="utf-8")
    return tmp_path


def _rules(**slot_fit):
    rules = select.load_rules()
    rules["slot_fit"] = slot_fit
    return rules


def _run(tmp_path, rules=None, **kw):
    return select.select("testprogramm", _root(tmp_path, **kw), rules or _rules(), [], name="Testprogramm",
                         level="bachelor")


def test_plant_a_picture_from_another_programmes_page_is_never_used(tmp_path):
    manifest, log = _run(tmp_path)
    used = {e["source_url"] for e in manifest["images"]}
    assert not any("other-photo" in u for u in used)
    miss = next(c for c in log["candidates"] if c["image_id"] == "other-photo.jpg")
    assert miss["kept"] is False and miss["rule"] == "image_fit_other_page"
    assert OTHER in miss["reason"] and "iu.de/bachelor/testprogramm/" in miss["reason"]


def test_plant_an_alt_naming_another_programme_is_not_used(tmp_path):
    manifest, log = _run(tmp_path)
    miss = next(c for c in log["candidates"] if c["image_id"] == "role-psy.jpg")
    assert miss["kept"] is False and miss["rule"] in ("image_fit_other_programme", "other_programme")
    assert "Psychologie" in miss["reason"]


def test_a_slot_misfit_takes_the_next_candidate(tmp_path):
    manifest, log = _run(tmp_path, _rules(role={"avoid_words": ["Campus", "Gebäude"]}))
    slots = {e["slot"]: e["source_url"] for e in manifest["images"]}
    assert slots["role:1"].endswith("role-a.jpg") and slots["role:2"].endswith("role-b.jpg")
    assert not any(slots.get(f"role:{n}", "").endswith("role-campus.jpg") for n in (1, 2, 3))
    fit = log["fit"]
    assert {"slot": "role:2", "image_id": "role-campus.jpg", "rule": "image_fit_slot",
            "reason": fit[0]["reason"]} == fit[0] and "Campus" in fit[0]["reason"]


def test_no_fitting_candidate_leaves_the_slot_empty_and_logs_it(tmp_path):
    manifest, log = _run(tmp_path, _rules(role={"avoid_words": ["Team", "Frau", "Campus"]}))
    assert not any(e["slot"].startswith("role:") for e in manifest["images"])
    assert "role:1" in log["empty_slots"]
    assert {f["image_id"] for f in log["fit"]} >= {"role-a.jpg", "role-b.jpg"}


def test_known_good_pictures_still_fill_their_slots(tmp_path):
    manifest, log = _run(tmp_path, with_other=False)
    slots = {e["slot"]: e["source_url"] for e in manifest["images"]}
    assert slots["hero"].endswith("Hero-Testprogramm.webp")
    assert slots["role:1"].endswith("role-a.jpg")
    assert log.get("fit") == []


def test_the_real_config_has_a_slot_fit_block():
    rules = select.load_rules()
    assert isinstance(rules.get("slot_fit"), dict)


def test_a_name_inside_this_programmes_own_name_is_no_other_programme():
    others = {"wipsy": "Wirtschaftspsychologie", "psy": "Psychologie"}
    c = {"page_url": "https://www.iu.de/bachelor/wirtschaftspsychologie/", "iu_alt": "Psychologie studieren"}
    assert select.page_misfit(c, "wipsy", "iu.de/bachelor/wirtschaftspsychologie/", others) is None
    c2 = {**c, "iu_alt": "Studierende der Psychologie im Hörsaal"}
    assert select.page_misfit(c2, "other", "iu.de/bachelor/wirtschaftspsychologie/", {"other": "Testprogramm", **others})


def test_hub_matching_ignores_scheme_case_and_fragment():
    hub = select._page_key("https://www.iu.de/Bachelor/Testprogramm/#top")
    c = {"page_url": "http://iu.de/bachelor/testprogramm/fernstudium", "iu_alt": "x"}
    assert select.page_misfit(c, "t", hub, {}) is None

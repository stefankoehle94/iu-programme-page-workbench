"""Programme brief (agreed 2026-12-02): data/briefs/<slug>.yaml, written by the 'Define a new
page' form. IU-internal source the pipeline quotes like a page. Only fields with authority: iu."""
import yaml
import pytest

from app.briefs import IMAGE_MODES, brief_fields, save_brief, validate_brief

FIELDS = {"fields": [
    {"key": "price", "authority": "iu", "label": "Preis", "scope": "model"},
    {"key": "duration", "authority": "iu", "label": "Dauer", "hint": "je Zeitmodell", "scope": "model"},
    {"key": "accreditation", "authority": "external", "label": "Akkreditierung"},
]}


def good(**kw):
    return {"programme": "informatik", "name": "Informatik", "degree": "B.Sc.",
            "provided_by": "IU Produktmanagement",
            "provided_at": "2026-12-02",
            "fields": {"price": [{"model": "fernstudium", "text": "Das Studium kostet 299 € im Monat."}]},
            "images": {"mode": "none"}, **kw}


def test_form_offers_only_iu_fields_with_label_and_hint():
    f = brief_fields(FIELDS)
    assert [x["key"] for x in f] == ["price", "duration"]
    assert f[1]["label"] == "Dauer" and f[1]["hint"] == "je Zeitmodell"


def test_known_good_brief_passes():
    assert validate_brief(good(), FIELDS) == []


@pytest.mark.parametrize("change,word", [
    ({"provided_by": ""}, "provided_by"),
    ({"provided_at": ""}, "provided_at"),
    ({"provided_at": "02.12.2026"}, "provided_at"),
    ({"fields": {"accreditation": [{"model": None, "text": "Akkreditiert."}]}}, "accreditation"),
    ({"fields": {"price": [{"model": None, "text": " "}]}}, "no field"),   # blank rows dropped
    ({"fields": {}}, "no field"),
    ({"programme": "Informatik!"}, "programme"),
    ({"images": {"mode": "magic"}}, "images"),
])
def test_plant_bad_brief_is_refused(change, word):
    problems = validate_brief(good(**change), FIELDS)
    assert problems and any(word in p for p in problems)


def test_plant_personal_name_in_provided_by_is_refused():
    """Principle 5: a role, never a person's name."""
    assert any("role" in p for p in validate_brief(good(provided_by="Max Mustermann"), FIELDS))


PHOTO = {"slot": "hero", "file": "data/briefs/informatik/hero.jpg",
         "source": "IU Marketing, 2026-11", "alt": "Studierende im Hörsaal",
         "rights": "IU-eigenes Foto", "ai_generated": False}


def test_upload_photo_needs_slot_source_alt_and_rights():
    for key in ("slot", "source", "alt", "rights", "file"):
        b = good(images={"mode": "upload", "files": [{**PHOTO, key: ""}]})
        assert any(key in p for p in validate_brief(b, FIELDS)), key
    assert validate_brief(good(images={"mode": "upload", "files": []}), FIELDS)
    assert validate_brief(good(images={"mode": "upload", "files": [PHOTO]}), FIELDS) == []


def test_plant_unknown_slot_and_file_outside_the_brief_folder():
    b = good(images={"mode": "upload", "files": [{**PHOTO, "slot": "banner"}]})
    assert any("slot" in p for p in validate_brief(b, FIELDS))
    b = good(images={"mode": "upload", "files": [{**PHOTO, "file": "data/pages/x/evil.jpg"}]})
    assert any("data/briefs/informatik/" in p for p in validate_brief(b, FIELDS))


def test_files_only_for_upload_and_topics_only_for_pool():
    b = good(images={"mode": "pool", "files": [PHOTO]})
    assert any("only for upload" in p for p in validate_brief(b, FIELDS))
    b = good(images={"mode": "none", "topics": ["campus"]})
    assert any("only for pool" in p for p in validate_brief(b, FIELDS))
    assert validate_brief(good(images={"mode": "pool", "topics": ["campus"]}), FIELDS) == []


@pytest.mark.parametrize("key", ["name", "degree"])
def test_name_and_degree_are_required(key):
    assert any(key in p for p in validate_brief(good(**{key: ""}), FIELDS))


def test_image_modes_and_default():
    assert IMAGE_MODES == ("none", "upload", "pool", "generate")      # first = form default


def test_save_writes_the_agreed_format(tmp_path):
    path = save_brief(tmp_path, good(), FIELDS)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert path.name == "informatik.yaml"
    assert list(data) == ["programme", "name", "degree", "provided_by", "provided_at",
                          "fields", "images"]
    assert data["fields"]["price"][0] == {"model": "fernstudium",
                                          "text": "Das Studium kostet 299 € im Monat."}


def test_save_refuses_a_bad_brief_and_writes_nothing(tmp_path):
    with pytest.raises(ValueError):
        save_brief(tmp_path, good(provided_by=""), FIELDS)
    assert not list(tmp_path.iterdir())


def test_empty_rows_are_dropped_before_saving(tmp_path):
    b = good(fields={"price": [{"model": None, "text": "Kostet 299 €."},
                               {"model": None, "text": ""}], "duration": []})
    data = yaml.safe_load(save_brief(tmp_path, b, FIELDS).read_text(encoding="utf-8"))
    assert data["fields"] == {"price": [{"model": None, "text": "Kostet 299 €."}]}


def test_save_is_atomic_no_temp_left(tmp_path):
    save_brief(tmp_path, good(), FIELDS)
    assert [p.name for p in tmp_path.iterdir()] == ["informatik.yaml"]


def test_plant_two_photos_with_the_same_file_are_refused():
    b = good(images={"mode": "upload", "files": [PHOTO, {**PHOTO, "slot": "content"}]})
    assert any("same file" in p for p in validate_brief(b, FIELDS))


# ---- add a programme: one function for the form and the CLI (2026-12-02) ----

from app.briefs import add_programme_with_brief  # noqa: E402
from pipeline.decisions import load_decisions  # noqa: E402

SOURCES_CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []}}


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "programmes.yaml").write_text(
        "# programmes\nprogrammes:\n  - slug: alt\n    name: Alt\n    degree: B.A.\n"
        "    hub_url: https://www.iu.de/bachelor/alt/\n", encoding="utf-8")
    return tmp_path


def add(repo, **kw):
    args = dict(slug="informatik", name="Informatik", degree="B.Sc.", hub="", brief=good(),
                photos={}, fact_fields=FIELDS, sources_cfg=SOURCES_CFG, roles=None)
    args.update(kw)
    return add_programme_with_brief(repo, **args)


def test_add_with_brief_writes_brief_entry_and_logs_the_user(repo):
    add(repo)
    assert (repo / "data" / "briefs" / "informatik.yaml").exists()
    assert "slug: informatik" in (repo / "config" / "programmes.yaml").read_text()
    assert "# programmes" in (repo / "config" / "programmes.yaml").read_text()   # comments kept
    log = load_decisions(repo / "data" / "decisions", "informatik")
    assert log[-1]["who"] == "user" and log[-1]["action"] == "add" and log[-1]["step"] == "define"


def test_add_with_hub_only_needs_no_brief(repo):
    add(repo, hub="https://www.iu.de/bachelor/informatik/", brief=None)
    assert not (repo / "data" / "briefs").exists()


def test_plant_neither_hub_nor_brief_is_refused(repo):
    with pytest.raises(ValueError, match="iu.de page or a programme brief"):
        add(repo, brief=None)


def test_plant_existing_slug_writes_nothing(repo):
    with pytest.raises(ValueError, match="already exists"):
        add(repo, slug="alt", brief=good(programme="alt"))
    assert not (repo / "data" / "briefs").exists()


def test_plant_bad_brief_writes_nothing(repo):
    with pytest.raises(ValueError):
        add(repo, brief=good(provided_by=""))
    assert "informatik" not in (repo / "config" / "programmes.yaml").read_text()
    assert not (repo / "data" / "briefs").exists()


def test_upload_photos_are_stored_next_to_the_brief(repo):
    b = good(images={"mode": "upload", "files": [PHOTO]})
    add(repo, brief=b, photos={"hero.jpg": b"jpegbytes"})
    assert (repo / "data" / "briefs" / "informatik" / "hero.jpg").read_bytes() == b"jpegbytes"


def test_plant_listed_photo_without_upload_is_refused(repo):
    b = good(images={"mode": "upload", "files": [PHOTO]})
    with pytest.raises(ValueError, match="hero.jpg"):
        add(repo, brief=b, photos={})


# ---- improve an existing programme: add or edit its brief (2026-12-02) ----

from app.briefs import edit_brief, load_brief  # noqa: E402


def test_edit_adds_a_brief_to_a_programme_with_only_an_iu_page(repo):
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    assert load_brief(repo, "alt")["fields"]["price"]
    log = load_decisions(repo / "data" / "decisions", "alt")
    assert log[-1]["action"] == "edit_brief" and log[-1]["who"] == "user"
    assert log[-1]["evidence"]["added"] == ["price"]


def test_edit_logs_which_fields_changed(repo):
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    b = good(programme="alt", fields={
        "price": [{"model": None, "text": "Das Studium kostet 319 € im Monat."}],
        "duration": [{"model": None, "text": "Das Studium dauert 36 Monate."}]})
    edit_brief(repo, b, photos={}, fact_fields=FIELDS)
    ev = load_decisions(repo / "data" / "decisions", "alt")[-1]["evidence"]
    assert ev == {"added": ["duration"], "changed": ["price"], "removed": [],
                  "other_changes": [], "brief": "data/briefs/alt.yaml"}


def test_plant_edit_for_an_unknown_programme_is_refused(repo):
    with pytest.raises(ValueError, match="unknown programme"):
        edit_brief(repo, good(programme="nope"), photos={}, fact_fields=FIELDS)


def test_plant_invalid_edit_keeps_the_old_brief(repo):
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    with pytest.raises(ValueError):
        edit_brief(repo, good(programme="alt", provided_by=""), photos={}, fact_fields=FIELDS)
    assert load_brief(repo, "alt")["provided_by"] == "IU Produktmanagement"


def test_load_brief_missing_is_none(repo):
    assert load_brief(repo, "alt") is None


# ---- review 2026-12-02 ----

import pandas as pd  # noqa: E402

from app.briefs import collect_brief  # noqa: E402

NAN = float("nan")


def raw(rows, photo_rows=(), photos=None, mode="none", models="", topics=""):
    return {"provided_by": "IU Produktmanagement", "provided_at": __import__("datetime").date(2026, 12, 2),
            "models": models, "rows": pd.DataFrame(rows, columns=["field", "study model", "statement"]),
            "mode": mode, "topics": topics, "photos": photos or {},
            "photo_rows": pd.DataFrame(list(photo_rows),
                                       columns=["file name", "slot", "source", "alt", "rights"]),
            "label_to_key": {"Preis": "price", "Dauer": "duration"}}


def test_plant_blank_cells_are_blank_never_the_word_nan():
    b, _, err = collect_brief("x", "X", "B.A.", raw([["Preis", NAN, "Kostet 299 €."],
                                                     [NAN, NAN, NAN]]))
    assert err is None and b["fields"] == {"price": [{"model": None, "text": "Kostet 299 €."}]}
    b, _, err = collect_brief("x", "X", "B.A.", raw(
        [["Preis", NAN, "Kostet 299 €."]], photo_rows=[["a.jpg", "hero", NAN, NAN, NAN]],
        photos={"a.jpg": b"x"}, mode="upload"))
    f = b["images"]["files"][0]
    assert f["source"] == "" and f["alt"] == "" and f["rights"] == ""


def test_plant_photo_in_a_subfolder_is_refused():
    b = good(images={"mode": "upload", "files": [{**PHOTO, "file": "data/briefs/informatik/sub/a.jpg"}]})
    assert any("data/briefs/informatik/" in p for p in validate_brief(b, FIELDS))


def test_plant_photo_with_a_wrong_extension_is_refused():
    b = good(images={"mode": "upload", "files": [{**PHOTO, "file": "data/briefs/informatik/a.exe"}]})
    assert any("jpg" in p for p in validate_brief(b, FIELDS))


def test_plant_orphan_brief_file_blocks_a_new_programme(repo):
    (repo / "data" / "briefs").mkdir(parents=True)
    (repo / "data" / "briefs" / "informatik.yaml").write_text("old: true")
    with pytest.raises(ValueError, match="already"):
        add(repo)
    assert (repo / "data" / "briefs" / "informatik.yaml").read_text() == "old: true"


def test_failed_add_leaves_no_empty_photo_folder(repo):
    b = good(images={"mode": "upload", "files": [PHOTO]})
    with pytest.raises(ValueError):
        add(repo, brief=b, photos={"hero.jpg": b"x"}, hub="http://not-https.example/")
    assert not (repo / "data" / "briefs" / "informatik").exists()
    assert not (repo / "data" / "briefs" / "informatik.yaml").exists()


def test_unchanged_save_logs_nothing(repo):
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    n = len(load_decisions(repo / "data" / "decisions", "alt"))
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    assert len(load_decisions(repo / "data" / "decisions", "alt")) == n


def test_pictures_and_provider_changes_are_logged(repo):
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    edit_brief(repo, good(programme="alt", provided_by="IU Marketing",
                          images={"mode": "pool", "topics": ["campus"]}),
               photos={}, fact_fields=FIELDS)
    ev = load_decisions(repo / "data" / "decisions", "alt")[-1]["evidence"]
    assert set(ev["other_changes"]) == {"images", "provided_by"}


def test_fields_the_form_does_not_offer_are_kept(repo):
    """A field the form doesn't show (e.g. removed from fact_fields) is kept, not deleted."""
    import yaml as y
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    path = repo / "data" / "briefs" / "alt.yaml"
    d = y.safe_load(path.read_text())
    d["fields"]["old_field"] = [{"model": None, "text": "Alt."}]
    path.write_text(y.safe_dump(d, allow_unicode=True))
    edit_brief(repo, good(programme="alt"), photos={}, fact_fields=FIELDS)
    assert "old_field" in y.safe_load(path.read_text())["fields"]


@pytest.mark.parametrize("content", ["- a list\n", "{broken: [", "programme: x\nimages:\n  files: 5\n"])
def test_plant_cli_add_with_a_bad_brief_file_says_not_added(tmp_path, capsys, content):
    from types import SimpleNamespace
    from pipeline.run import cmd_add
    f = tmp_path / "b.yaml"
    f.write_text(content)
    code = cmd_add(SimpleNamespace(slug="zz-test", name="Z", degree="B.A.", hub_url=None,
                                   brief=str(f)))
    assert code == 2 and "Not added" in capsys.readouterr().out

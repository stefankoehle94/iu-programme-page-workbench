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

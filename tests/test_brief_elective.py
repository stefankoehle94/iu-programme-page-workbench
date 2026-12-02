"""Writer brief: module facts carry "elective" from the course plan item, so a variant can lead
with its compulsory modules (Fact checking's contents facts, 2026-12-02). The career section
takes career_roles (IU's "Typische Tätigkeiten laut Studienschwerpunkt")."""
from pipeline.build.inputs import _brief
from tests.planted_errors.build import fixtures as fx

BASE = {"id": "f_m", "field": "contents", "quote": "Modul A", "model": None, "authority": "iu"}


def test_compulsory_module_is_marked_not_elective():
    assert _brief({**BASE, "item": {"group": "5. Semester", "ects": 5, "elective": False}})["elective"] is False


def test_elective_module_is_marked_elective():
    assert _brief({**BASE, "item": {"group": "Wahlpflichtmodule", "elective": True}})["elective"] is True


def test_plant_fact_without_item_gets_no_elective_key():
    # a missing item must not read as "compulsory" (no vacuous mark)
    assert "elective" not in _brief(BASE)
    assert "elective" not in _brief({**BASE, "item": {"group": "x"}})


def test_career_section_takes_career_roles_once_the_field_exists():
    # career_roles arrives with Fact checking's branch (claude/variant-sections). Until
    # config/fact_fields.yaml knows the field, no section may list it (test_build_degree_fields).
    import yaml
    known = {f["key"] for f in yaml.safe_load((fx.ROOT / "config/fact_fields.yaml")
                                              .read_text(encoding="utf-8"))["fields"]}
    sec = next(s for s in fx.real_build_cfg()["sections"] if s["key"] == "career")
    assert ("career_roles" in sec["fields"]) == ("career_roles" in known), \
        "add career_roles to the career section of config/build.yaml when the field lands"

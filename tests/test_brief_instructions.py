"""Request chat 'improve' saves the user's wish as a writer instruction in the programme brief
(contract docs/intake_pages_contract.md `instructions:`, agreed 2026-12-02). A wish is never a
fact: numbers, prices, dates and outside-world words are refused at intake."""
import yaml
import pytest

from app.briefs import add_instruction, _saved_shape

ROLES = ["IU Produktmanagement", "IU Marketing"]
FF = {"rules": {"external_claim_words": ["BAföG", "Gehalt"]}}


def _read(root, slug="p"):
    return yaml.safe_load((root / "data/briefs" / f"{slug}.yaml").read_text())


def test_wish_is_appended_with_scope_role_and_date(tmp_path):
    add_instruction(tmp_path, "p", "Berufsbegleitend stärker betonen", "fernstudium",
                    "IU Produktmanagement", ROLES, FF, today="2026-12-02")
    add_instruction(tmp_path, "p", "Kürzer schreiben", "", "IU Marketing", ROLES, FF, today="2026-12-03")
    ins = _read(tmp_path)["instructions"]
    assert ins[0] == {"text": "Berufsbegleitend stärker betonen", "scope": "fernstudium",
                      "provided_by": "IU Produktmanagement", "provided_at": "2026-12-02"}
    assert "scope" not in ins[1] and len(ins) == 2


def test_existing_brief_keys_are_kept(tmp_path):
    (tmp_path / "data/briefs").mkdir(parents=True)
    (tmp_path / "data/briefs/p.yaml").write_text(yaml.safe_dump({"programme": "p", "name": "P",
                                                                 "fields": {"x": 1}}))
    add_instruction(tmp_path, "p", "Kürzer schreiben", "", "IU Marketing", ROLES, FF, today="2026-12-02")
    b = _read(tmp_path)
    assert b["name"] == "P" and b["fields"] == {"x": 1} and len(b["instructions"]) == 1


@pytest.mark.parametrize("text", ["Erwähne 98 % Jobquote", "Preis 199 Euro nennen",
                                  "Start am 01.04. betonen", "BAföG erwähnen", "Gehalt hervorheben"])
def test_plant_wish_with_a_fact_is_refused(tmp_path, text):
    """PLANT: a number, price, date or outside-world word is a fact, never an instruction."""
    with pytest.raises(ValueError):
        add_instruction(tmp_path, "p", text, "", "IU Marketing", ROLES, FF, today="2026-12-02")
    assert not (tmp_path / "data/briefs/p.yaml").exists()


def test_plant_unknown_role_or_long_text_is_refused(tmp_path):
    with pytest.raises(ValueError):
        add_instruction(tmp_path, "p", "Kürzer", "", "Max Mustermann", ROLES, FF, today="2026-12-02")
    with pytest.raises(ValueError):
        add_instruction(tmp_path, "p", "x" * 301, "", "IU Marketing", ROLES, FF, today="2026-12-02")


def test_plant_editing_the_brief_keeps_instructions_and_pages():
    """PLANT: saving a brief from the form dropped `instructions:` and `pages:`."""
    shape = _saved_shape({"programme": "p", "instructions": [{"text": "a"}],
                          "pages": [{"layer": "study_model", "scope": "fs", "model": "FS"}]})
    assert shape["instructions"] == [{"text": "a"}] and shape["pages"][0]["scope"] == "fs"


@pytest.mark.parametrize("text", ["Zwei Jahre Dauer betonen", "Sag dass es kostenlos ist",
                                  "Mention it is free", "Sag es ist billig", "günstigster Anbieter"])
def test_plant_number_and_price_words_are_refused(tmp_path, text):
    with pytest.raises(ValueError):
        add_instruction(tmp_path, "p", text, "", "IU Marketing", ROLES, FF, today="2026-12-02")


def test_saved_wish_is_logged_as_the_users_decision(tmp_path):
    from pipeline.decisions import load_decisions
    add_instruction(tmp_path, "p", "Kürzer schreiben", "fs", "IU Marketing", ROLES, FF,
                    today="2026-12-02", request_id="p__sm__fs")
    d = load_decisions(tmp_path / "data/decisions", "p")[-1]
    assert d["who"] == "user" and d["action"] == "add_wish" and d["evidence"]["request_id"] == "p__sm__fs"
    assert d["reason"] == "Kürzer schreiben"


def test_roles_follow_the_data_root(tmp_path):
    from app.briefs import load_roles
    (tmp_path / "config").mkdir()
    (tmp_path / "config/briefs.yaml").write_text("provided_by_roles: [Testrolle]\n")
    assert load_roles(tmp_path / "config/briefs.yaml") == ["Testrolle"]



@pytest.mark.parametrize("text", ["Kosten klarer erklären", "Den Preis weiter oben zeigen"])
def test_emphasis_on_cost_is_a_wish_not_a_fact(tmp_path, text):
    add_instruction(tmp_path, "p", text, "", "IU Marketing", ROLES, FF, today="2026-12-02")

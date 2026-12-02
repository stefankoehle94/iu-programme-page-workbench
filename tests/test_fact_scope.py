"""Facts carry layer + scope (Fact checking, 2026-12-02). Wherever a value is listed, the user
sees which study model or variant it belongs to (text only)."""
import pytest

from app.review import review_queue, scope_label, value_with_scope

SEG = {"fernstudium": "Fernstudium", "duales-studium": "Duales Studium"}


@pytest.mark.parametrize("fact,shown", [
    ({"layer": "programme", "scope": ""}, ""),
    ({"layer": "study_model", "scope": "duales-studium"}, "Duales Studium"),
    ({"layer": "variant", "scope": "duales-studium/dms"}, "Duales Studium / dms"),
    ({"layer": "variant", "scope": "fernstudium/180-ects"}, "Fernstudium / 180 ECTS"),
    ({"layer": "study_model", "scope": "neues-modell"}, "neues-modell"),   # unknown: as is
    ({}, ""), ({"scope": None}, "")])
def test_scope_label(fact, shown):
    assert scope_label(fact, SEG) == shown


def test_plant_two_values_of_one_field_show_their_variant():
    """PLANT: 7 vs 6 Semester looked like a conflict; they belong to different variants."""
    a = {"value": "7 Semester", "layer": "study_model", "scope": "duales-studium"}
    b = {"value": "6 Semester", "layer": "study_model", "scope": "fernstudium"}
    assert value_with_scope(a, SEG) == "7 Semester (Duales Studium)"
    assert value_with_scope(b, SEG) == "6 Semester (Fernstudium)"


def test_programme_wide_value_has_no_suffix():
    assert value_with_scope({"value": "kein NC", "scope": ""}, SEG) == "kein NC"


def test_review_cards_carry_the_scope_label():
    doc = {"facts": [{"id": "f1", "field": "duration", "value": "7 Semester",
                      "status": "needs_review", "layer": "study_model",
                      "scope": "duales-studium"}]}
    items = review_queue(doc, SEG)
    assert items[0]["facts"][0]["scope_label"] == "Duales Studium"


def test_main_lists_values_with_scope():
    """Conflict card and rejected list show 'value (scope)'; the decision table and its overrule
    picker show the scope once, in the fact column."""
    from pathlib import Path
    src = (Path(__file__).parent.parent / "app" / "main.py").read_text(encoding="utf-8")
    assert src.count("value_with_scope(") >= 2
    assert "review.scope_label(f, _segments(), labels)" in src
    assert src.count("_labels(") >= 3                 # layer labels on all three


# ---- labels from the layers file (Fact checking, main 7e89d71) ----

from app.review import layer_labels  # noqa: E402

LAYERS = [
    {"layer": "programme", "scope": "", "label": "Bachelor Soziale Arbeit"},
    {"layer": "study_model", "scope": "duales-studium",
     "label": "Duales Studium Bachelor Soziale Arbeit"},
    {"layer": "variant", "scope": "duales-studium/dms",
     "label": "Duales myStudium Bachelor Soziale Arbeit"},
    {"layer": "variant", "scope": "duales-studium/ds",
     "label": "Duales Studium Bachelor Soziale Arbeit"},
    {"layer": "study_model", "scope": "fernstudium"},                       # no label
]


def test_layer_labels_drop_the_programme_name():
    labels = layer_labels(LAYERS)
    assert labels["duales-studium"] == "Duales Studium"
    assert labels["duales-studium/dms"] == "Duales myStudium"


def test_plant_variant_reading_like_its_model_keeps_its_code():
    """PLANT: 'ds' would read exactly like its study model 'Duales Studium'."""
    assert layer_labels(LAYERS)["duales-studium/ds"] == "Duales Studium · ds"


def test_scope_without_label_is_left_out():
    assert "fernstudium" not in layer_labels(LAYERS)


@pytest.mark.parametrize("bad", [None, [], [{"scope": "x"}], ["junk"], [{"label": 5, "scope": "x"}]])
def test_layer_labels_never_crash(bad):
    assert isinstance(layer_labels(bad), dict)


def test_scope_label_prefers_the_layer_label_and_falls_back():
    labels = layer_labels(LAYERS)
    assert scope_label({"scope": "duales-studium/dms"}, SEG, labels) == "Duales myStudium"
    assert scope_label({"scope": "fernstudium"}, SEG, labels) == "Fernstudium"           # fallback
    assert value_with_scope({"value": "7 Semester", "scope": "duales-studium/dms"}, SEG,
                            labels) == "7 Semester (Duales myStudium)"


def test_plant_programme_name_in_the_middle_is_dropped_too():
    """PLANT: 'Fernstudium Bachelor X - Kinder- und Jugendpsychologie' stayed long."""
    layers = [{"layer": "programme", "scope": "", "label": "Bachelor X"},
              {"layer": "variant", "scope": "fernstudium/kjp",
               "label": "Fernstudium Bachelor X - Kinder- und Jugendpsychologie"}]
    assert layer_labels(layers)["fernstudium/kjp"] == "Fernstudium - Kinder- und Jugendpsychologie"


def test_duplicate_label_code_is_tidied():
    layers = [{"layer": "programme", "scope": "", "label": "Bachelor X"},
              {"layer": "study_model", "scope": "fernstudium", "label": "Fernstudium Bachelor X"},
              {"layer": "variant", "scope": "fernstudium/180-ects-de", "label": "Fernstudium Bachelor X"}]
    assert layer_labels(layers)["fernstudium/180-ects-de"] == "Fernstudium · 180 ECTS de"


def test_plant_programme_name_inside_a_word_is_kept():
    """PLANT: 'Recht' cut 'Wirtschaftsrecht' to 'Wirtschafts'."""
    layers = [{"layer": "programme", "scope": "", "label": "Recht"},
              {"layer": "variant", "scope": "fernstudium/w", "label": "Fernstudium Wirtschaftsrecht"}]
    assert layer_labels(layers)["fernstudium/w"] == "Fernstudium Wirtschaftsrecht"


def test_two_top_level_pages_reading_alike_keep_their_codes():
    layers = [{"layer": "programme", "scope": "", "label": "Bachelor X"},
              {"layer": "study_model", "scope": "a", "label": "Studium Bachelor X"},
              {"layer": "study_model", "scope": "b", "label": "Studium - Bachelor X"}]
    labels = layer_labels(layers)
    assert labels["a"] != labels["b"]

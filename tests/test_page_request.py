"""Page request + page types (docs/HANDOVER_UPDATE_01.md §2.1-2.3, §4; shape added 2026-12-02).
Offline. Tests first: pipeline/build/request.py and config/page_types.yaml do not exist yet.
Planted errors: tests/planted_errors/page_request/*.py, each defines plant(req) and
EXPECT_IN_ERROR (input name that the validation error must name).
"""
import copy
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build import request as R

ROOT = Path(__file__).resolve().parents[1]
PLANTS = sorted((ROOT / "tests" / "planted_errors" / "page_request").glob("*.py"))
PROGRAMMES = [{"slug": "testprogramm", "name": "Testprogramm", "degree": "B.A."}]
STAGES = ["exploring", "comparing", "deciding"]
TYPES = ["overview", "study_model", "variant", "sea_landing"]
ENUMS = {
    "page_type": TYPES,
    "goal": ["help_decide", "capture_lead", "start_application"],
    "market": ["DE", "AT", "CH", "INT"],
    "language": ["de", "en"],
    "audience_intent": ["default", "working_professional", "no_abitur", "career_changer", "first_degree"],
    "journey_stage": STAGES,
    "entry_channel": ["seo", "sea", "social", "ai_assistant", "email", "direct"],
    "length": ["short", "standard", "detailed"],
    "personalisation": ["off", "variants", "visitor_choice", "decision_helper", "qa"],
    "images": ["reuse", "generate", "none"],
}
SCOPE_FOR = {"overview": "", "sea_landing": "", "study_model": "fernstudium",
             "variant": "fernstudium/180-ects-de"}


@pytest.fixture(scope="module")
def pt():
    return R.load_page_types()


@pytest.fixture(scope="module")
def build_cfg():
    return yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))


def mk(pt, page_type="overview", **kw):
    kw.setdefault("scope", SCOPE_FOR[page_type])
    if page_type in ("study_model", "variant"):   # a layer page needs its model (review fix)
        kw.setdefault("model", "Fernstudium")
    return R.make_request("testprogramm", page_type, page_types=pt, **kw)


# ---- config -------------------------------------------------------------------------
def test_request_inputs_tuple():
    assert tuple(R.REQUEST_INPUTS) == (
        "programme", "page_type", "shape", "scope", "goal", "study_models", "market", "language",
        "audience_intent", "journey_stage", "entry_channel", "deciding_questions", "sections",
        "length", "personalisation", "images", "seo_target_queries")


def test_config_shapes_and_enums(pt):
    assert pt["shapes"] == ["layered", "dynamic"]
    for k, v in ENUMS.items():
        assert list(pt["inputs"][k]) == v, k


def test_config_defaults(pt):
    d = pt["request_defaults"]
    assert d["study_models"] == "auto" and d["market"] == "DE" and d["language"] == "de"
    assert d["audience_intent"] == "default" and d["journey_stage"] == "exploring"
    assert d["entry_channel"] == "seo"
    assert d["deciding_questions"] == ["admission", "cost", "time_model", "recognition", "career"]
    assert d["sections"] == {"include": [], "exclude": []}
    assert d["length"] == "standard" and d["personalisation"] == "off" and d["images"] == "reuse"
    assert d["seo_target_queries"] == "auto" and d["shape"] == "layered"


def test_config_next_steps(pt, build_cfg):
    ns = pt["next_steps"]
    for k in ("brochure", "advisor", "apply"):
        assert ns[k]["label"] and "href" in ns[k]
    assert ns["brochure"]["label"] == build_cfg["cta"]["label"] == "Studienbroschüre anfordern"


def test_config_page_types(pt, build_cfg):
    goals = {"overview": "help_decide", "study_model": "start_application",
             "variant": "start_application", "sea_landing": "capture_lead"}
    levels = {"overview": "programme", "study_model": "study_model",
              "variant": "variant", "sea_landing": "programme"}
    assert set(pt["page_types"]) == set(TYPES)
    for t in TYPES:
        p = pt["page_types"][t]
        assert p["goal"] == goals[t] and p["scope_level"] == levels[t]
        assert p["sections"] and isinstance(p["sections"], list)
        assert set(p["next_step"]) == set(STAGES)
        for s in STAGES:
            assert p["next_step"][s] in pt["next_steps"]


def test_overview_is_todays_page(pt, build_cfg):
    o = pt["page_types"]["overview"]
    assert o["sections"] == [s["key"] for s in build_cfg["sections"]]
    assert o["next_step"]["exploring"] == "brochure"


def test_sea_landing_config(pt):
    s = pt["page_types"]["sea_landing"]
    assert all(s["next_step"][st] == "brochure" for st in STAGES)
    assert "form" in s["sections"]
    assert s["form"]["mockup"] is True
    assert isinstance(s["form"]["note"], str) and s["form"]["note"].strip()


def test_extra_sections_cover_non_build_sections(pt, build_cfg):
    base = {s["key"] for s in build_cfg["sections"]}
    used = {k for p in pt["page_types"].values() for k in p["sections"]}
    extra = used - base
    assert {"form"} <= extra
    for k in extra:
        e = pt["extra_sections"][k]
        assert e["heading"] is not None or e["heading"] is None  # key present
        assert "heading" in e and e["question"] is False and isinstance(e["fields"], list)


# ---- make_request -------------------------------------------------------------------
def test_make_request_has_every_input(pt):
    req = mk(pt)
    assert set(R.REQUEST_INPUTS) <= set(req)
    assert req["programme"] == "testprogramm" and req["page_type"] == "overview"
    assert req["shape"] == "layered" and req["goal"] == "help_decide"


@pytest.mark.parametrize("t,goal", [("overview", "help_decide"), ("study_model", "start_application"),
                                    ("variant", "start_application"), ("sea_landing", "capture_lead")])
def test_goal_defaults_to_page_type_goal(pt, t, goal):
    assert mk(pt, t)["goal"] == goal


def test_overrides_win(pt):
    req = mk(pt, goal="capture_lead", market="AT", shape="dynamic")
    assert (req["goal"], req["market"], req["shape"]) == ("capture_lead", "AT", "dynamic")
    assert mk(pt)["market"] == "DE"


# ---- validate (known-good) ----------------------------------------------------------
@pytest.mark.parametrize("t", TYPES)
def test_valid_requests_pass(pt, t):
    assert R.validate(mk(pt, t), pt, PROGRAMMES) == []


def test_valid_dynamic_and_overrides_pass(pt):
    req = mk(pt, shape="dynamic", journey_stage="deciding", length="short",
             sections={"include": ["proof"], "exclude": ["faq"]},
             deciding_questions=["cost", "career"])
    assert R.validate(req, pt, PROGRAMMES) == []


@pytest.mark.parametrize("key", list(ENUMS))
def test_every_enum_outside_values_fails(pt, key):
    req = mk(pt)
    req[key] = "nonsense"
    errs = R.validate(req, pt, PROGRAMMES)
    assert errs and any(key in e for e in errs)


def test_scope_rules(pt):
    assert any("scope" in e for e in R.validate(mk(pt, scope="x"), pt, PROGRAMMES))
    assert any("scope" in e for e in R.validate(mk(pt, "study_model", scope="a/b"), pt, PROGRAMMES))
    assert any("scope" in e for e in R.validate(mk(pt, "variant", scope="a"), pt, PROGRAMMES))
    # a sub-page below a variant is a variant too (page tree at any depth, Control STEP 2)
    assert not any("scope" in e for e in R.validate(mk(pt, "variant", scope="a/b/c"), pt, PROGRAMMES))
    assert any("scope" in e for e in R.validate(mk(pt, "variant", scope=""), pt, PROGRAMMES))


def test_unknown_include_and_deciding_question(pt):
    req = mk(pt, sections={"include": ["nope"], "exclude": []})
    assert any("sections" in e for e in R.validate(req, pt, PROGRAMMES))
    # faq is a section but not a deciding question
    req = mk(pt, deciding_questions=["faq"])
    assert any("deciding_questions" in e for e in R.validate(req, pt, PROGRAMMES))
    req = mk(pt, deciding_questions=["nope"])
    assert any("deciding_questions" in e for e in R.validate(req, pt, PROGRAMMES))


# ---- planted errors -----------------------------------------------------------------
def test_plants_exist():
    names = {p.stem for p in PLANTS}
    assert {"invalid_shape", "variant_one_segment", "study_model_empty_scope",
            "unknown_section_exclude", "unknown_journey_stage", "unknown_programme",
            "missing_input"} <= names


@pytest.mark.parametrize("path", PLANTS, ids=lambda p: p.stem)
def test_plant_is_documented(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and "Must" in first


@pytest.mark.parametrize("path", PLANTS, ids=lambda p: p.stem)
def test_plant_fails_validation_naming_input(pt, path):
    ns = runpy.run_path(str(path))
    base = mk(pt)
    assert R.validate(copy.deepcopy(base), pt, PROGRAMMES) == []  # known-good baseline
    bad = ns["plant"](copy.deepcopy(base))
    errs = R.validate(bad, pt, PROGRAMMES)
    assert errs, f"{path.stem}: planted error not caught"
    assert any(ns["EXPECT_IN_ERROR"] in e for e in errs), errs


# ---- next_step ----------------------------------------------------------------------
def test_next_step_by_stage(pt):
    for t in TYPES:
        for s in STAGES:
            req = mk(pt, t, journey_stage=s)
            key = pt["page_types"][t]["next_step"][s]
            ns = R.next_step(req, pt)
            assert ns == {"key": key, "label": pt["next_steps"][key]["label"],
                          "href": pt["next_steps"][key]["href"]}


def test_next_step_overview_exploring_is_brochure(pt):
    assert R.next_step(mk(pt), pt)["key"] == "brochure"
    assert R.next_step(mk(pt, "sea_landing", journey_stage="deciding"), pt)["key"] == "brochure"


# ---- blueprint ----------------------------------------------------------------------
def test_blueprint_overview_default_is_build_sections(pt, build_cfg):
    assert R.blueprint(mk(pt), pt, build_cfg) == build_cfg["sections"]


def test_blueprint_exclude_and_include(pt, build_cfg):
    req = mk(pt, sections={"include": ["proof"], "exclude": ["faq", "cost"]})
    keys = [s["key"] for s in R.blueprint(req, pt, build_cfg)]
    base = [s["key"] for s in build_cfg["sections"] if s["key"] not in ("faq", "cost")]
    assert keys == base + ["proof"]


def test_blueprint_include_no_duplicates(pt, build_cfg):
    req = mk(pt, sections={"include": ["faq", "faq"], "exclude": []})
    keys = [s["key"] for s in R.blueprint(req, pt, build_cfg)]
    assert len(keys) == len(set(keys))


def test_blueprint_sea_landing_has_form_with_key(pt, build_cfg):
    bp = R.blueprint(mk(pt, "sea_landing"), pt, build_cfg)
    assert [s["key"] for s in bp] == pt["page_types"]["sea_landing"]["sections"]
    form = next(s for s in bp if s["key"] == "form")
    assert form["question"] is False


# ---- load_request -------------------------------------------------------------------
def test_load_request_fills_defaults(pt, tmp_path):
    f = tmp_path / "r.yaml"
    f.write_text("programme: testprogramm\npage_type: overview\n", encoding="utf-8")
    req = R.load_request(f, pt, PROGRAMMES)
    assert req["shape"] == "layered" and req["goal"] == "help_decide" and req["market"] == "DE"


def test_load_request_invalid_lists_every_error(pt, tmp_path):
    f = tmp_path / "r.yaml"
    f.write_text("programme: gibtesnicht\npage_type: overview\nshape: stacked\n"
                 "journey_stage: sleeping\n", encoding="utf-8")
    with pytest.raises(ValueError) as e:
        R.load_request(f, pt, PROGRAMMES)
    msg = str(e.value)
    assert "programme" in msg and "shape" in msg and "journey_stage" in msg


# ---- request_id / output_dir --------------------------------------------------------
def test_request_id(pt):
    assert R.request_id(mk(pt)) == "testprogramm__overview"
    assert R.request_id(mk(pt, "variant")) == "testprogramm__variant__fernstudium--180-ects-de"
    assert R.request_id(mk(pt, "study_model")) == "testprogramm__study_model__fernstudium"
    assert R.request_id(mk(pt, shape="dynamic")) == "testprogramm__overview__dynamic"
    rid = R.request_id(mk(pt, "variant", shape="dynamic"))
    assert rid == "testprogramm__variant__fernstudium--180-ects-de__dynamic"
    assert "/" not in rid


def test_output_dir(pt, tmp_path):
    base = tmp_path / "data" / "pages" / "testprogramm"
    assert R.output_dir(mk(pt), tmp_path) == base
    assert R.output_dir(mk(pt, "sea_landing"), tmp_path) == base / "sea_landing"
    assert R.output_dir(mk(pt, "study_model"), tmp_path) == base / "study_model" / "fernstudium"
    assert R.output_dir(mk(pt, "variant"), tmp_path) == base / "variant" / "fernstudium--180-ects-de"
    assert R.output_dir(mk(pt, shape="dynamic"), tmp_path) == base / "dynamic"
    assert R.output_dir(mk(pt, "variant", shape="dynamic"), tmp_path) == base / "dynamic"

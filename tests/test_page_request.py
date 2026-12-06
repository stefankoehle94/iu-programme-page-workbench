"""Page request for the overview (docs/HANDOVER_UPDATE_01.md §2.1). Scope reduced 2026-12-02 (the
user): one page per programme, the overview. Study model / variant / SEA pages, `scope` and the
dynamic `shape` are gone. Planted errors: tests/planted_errors/page_request/*.py."""
import copy
import runpy
from pathlib import Path

import pytest

from pipeline.build import request as R
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parents[1]
PLANTS = sorted((ROOT / "tests/planted_errors/page_request").glob("*.py"))
PROGRAMMES = [{"slug": "testprogramm", "name": "Testprogramm", "degree": "B.A."}]


@pytest.fixture(scope="module")
def pt():
    return R.load_page_types()


@pytest.fixture(scope="module")
def build_cfg():
    return read_yaml(ROOT / "config/build.yaml")


def mk(pt, **over):
    return R.make_request("testprogramm", page_types=pt, **over)


def test_only_the_overview_page_type_is_left(pt):
    assert list(pt["page_types"]) == ["overview"]
    assert pt["inputs"]["page_type"] == ["overview"]
    assert "shape" not in R.REQUEST_INPUTS and "scope" not in R.REQUEST_INPUTS


def test_make_request_has_every_input_and_the_page_type_goal(pt):
    req = mk(pt)
    assert set(R.REQUEST_INPUTS) <= set(req)
    assert req["page_type"] == "overview" and req["goal"] == "help_decide"


def test_the_default_request_is_valid_and_overrides_win(pt):
    assert R.validate(mk(pt), pt, PROGRAMMES) == []
    req = mk(pt, journey_stage="deciding", length="short")
    assert req["journey_stage"] == "deciding" and R.validate(req, pt, PROGRAMMES) == []


@pytest.mark.parametrize("key", ["goal", "market", "language", "audience_intent", "journey_stage",
                                 "entry_channel", "length", "personalisation", "images"])
def test_every_enum_outside_values_fails(pt, key):
    errs = R.validate(mk(pt, **{key: "nope"}), pt, PROGRAMMES)
    assert any(key in e for e in errs), errs


def test_unknown_include_and_deciding_question(pt):
    errs = R.validate(mk(pt, sections={"include": ["form"], "exclude": []},
                         deciding_questions=["weather"]), pt, PROGRAMMES)
    assert any("sections.include" in e for e in errs) and any("deciding_questions" in e for e in errs)


def test_plants_exist():
    assert {"unknown_page_type", "old_shape_key", "unknown_section_exclude", "unknown_journey_stage",
            "unknown_programme", "missing_input"} <= {p.stem for p in PLANTS}


@pytest.mark.parametrize("path", PLANTS, ids=lambda p: p.stem)
def test_plant_fails_validation_naming_input(pt, path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and "Must" in first
    ns = runpy.run_path(str(path))
    base = mk(pt)
    assert R.validate(copy.deepcopy(base), pt, PROGRAMMES) == []      # known-good baseline
    errs = R.validate(ns["plant"](copy.deepcopy(base)), pt, PROGRAMMES)
    assert errs and any(ns["EXPECT_IN_ERROR"] in e for e in errs), (path.stem, errs)


@pytest.mark.parametrize("stage,secondary", [("exploring", "brochure"), ("comparing", "advisor"),
                                             ("deciding", None)])
def test_next_step_by_stage(pt, stage, secondary):
    req = mk(pt, journey_stage=stage)
    assert R.next_step(req, pt)["key"] == "secure_place"      # the primary never changes
    sec = R.secondary_step(req, pt)
    assert (sec["key"] if sec else None) == secondary


def test_blueprint_default_exclude_and_include(pt, build_cfg):
    keys = [s["key"] for s in R.blueprint(mk(pt), pt, build_cfg)]
    assert keys == pt["page_types"]["overview"]["sections"]
    keys = [s["key"] for s in R.blueprint(mk(pt, sections={"include": ["faq"], "exclude": ["career"]}),
                                          pt, build_cfg)]
    assert "career" not in keys and keys.count("faq") == 1


def test_load_request_fills_defaults_and_lists_every_error(pt, tmp_path):
    good = tmp_path / "r.yaml"
    good.write_text("programme: testprogramm\n", encoding="utf-8")
    req = R.load_request(good, pt, PROGRAMMES)
    assert req["page_type"] == "overview" and req["market"] == "DE"
    bad = tmp_path / "bad.yaml"
    bad.write_text("programme: nope\nmarket: XX\n", encoding="utf-8")
    with pytest.raises(ValueError) as e:
        R.load_request(bad, pt, PROGRAMMES)
    assert "programme" in str(e.value) and "market" in str(e.value)


def test_request_id_and_output_dir(pt, tmp_path):
    req = mk(pt)
    assert R.request_id(req) == "testprogramm__overview"
    assert R.output_dir(req, tmp_path) == tmp_path / "data/pages/testprogramm"

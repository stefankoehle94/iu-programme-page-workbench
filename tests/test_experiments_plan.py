"""Phase 8: experiment plan (pipeline/experiments/plan.py). Written before the code.

Planted errors: tests/planted_errors/experiments/spec_*.py and freeze_*.py.
"""
import copy
import json
import math
import runpy
from pathlib import Path
from statistics import NormalDist

import pytest

from pipeline.experiments.plan import REQUIRED, freeze, load_plan, sample_size, validate_spec
from tests.planted_errors.experiments import fixtures as fx

PLANTS = Path(__file__).resolve().parent / "planted_errors" / "experiments"
SPEC_PLANTS = sorted(PLANTS.glob("spec_*.py"))
FREEZE_PLANTS = sorted(PLANTS.glob("freeze_*.py"))


def formula(baseline, mde, alpha, power):
    z = NormalDist().inv_cdf
    p1, p2 = baseline, baseline + mde
    pbar = (p1 + p2) / 2
    top = (z(1 - alpha / 2) * math.sqrt(2 * pbar * (1 - pbar))
           + z(power) * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2)))
    return math.ceil(top ** 2 / mde ** 2)


# ---------- sample_size ----------

def test_sample_size_example_is_about_750():
    assert 700 <= sample_size(0.03, 0.03, 0.05, 0.8) <= 800


@pytest.mark.parametrize("args", [(0.03, 0.03, 0.05, 0.8), (0.05, 0.2, 0.05, 0.8),
                                  (0.2, 0.05, 0.01, 0.9), (0.5, 0.1, 0.1, 0.7)])
def test_sample_size_equals_the_formula(args):
    assert sample_size(*args) == formula(*args)


def test_sample_size_is_a_whole_number():
    assert isinstance(sample_size(0.05, 0.2, 0.05, 0.8), int)


def test_sample_size_grows_when_the_effect_gets_smaller():
    assert sample_size(0.05, 0.01, 0.05, 0.8) > sample_size(0.05, 0.05, 0.05, 0.8)


def test_sample_size_grows_with_power():
    assert sample_size(0.05, 0.05, 0.05, 0.9) > sample_size(0.05, 0.05, 0.05, 0.8)


@pytest.mark.parametrize("baseline,mde", [(0.05, 0), (0.05, -0.01), (0, 0.1), (1, 0.1),
                                          (-0.1, 0.1), (1.5, 0.1), (0.9, 0.1), (0.95, 0.1)])
def test_sample_size_rejects_impossible_input(baseline, mde):
    with pytest.raises(ValueError):
        sample_size(baseline, mde, 0.05, 0.8)


# ---------- validate_spec ----------

def test_known_good_spec_has_no_problems():
    assert validate_spec(fx.spec(), fx.rule()) == []


def test_problems_are_plain_strings():
    problems = validate_spec(fx.spec(hypothesis=""), fx.rule())
    assert problems and all(isinstance(p, str) and p.strip() for p in problems)


def test_required_keys_are_the_ten_from_the_handover():
    assert set(REQUIRED) == {"id", "slug", "hypothesis", "arms", "split", "primary_metric",
                             "guardrails", "baseline_rate", "mde", "seed"}


@pytest.mark.parametrize("key", REQUIRED)
def test_missing_required_key_is_a_problem_naming_it(key):
    spec = fx.spec()
    del spec[key]
    assert any(key in p for p in validate_spec(spec, fx.rule()))


@pytest.mark.parametrize("key", ["id", "slug", "hypothesis", "arms", "split", "primary_metric",
                                 "guardrails"])
@pytest.mark.parametrize("empty", [None, "", [], {}])
def test_empty_required_value_is_a_problem_naming_it(key, empty):
    assert any(key in p for p in validate_spec(fx.spec(**{key: empty}), fx.rule()))


def test_empty_spec_reports_every_required_key():
    problems = " | ".join(validate_spec({}, fx.rule()))
    assert all(key in problems for key in REQUIRED)


@pytest.mark.parametrize("plant", SPEC_PLANTS, ids=lambda p: p.stem)
def test_planted_spec_error_is_rejected(plant):
    ns = runpy.run_path(str(plant))
    spec, rule = ns["plant"](fx.spec(), fx.rule())
    problems = validate_spec(spec, rule)
    assert problems, f"{plant.name}: nothing was reported"
    assert any(ns["EXPECT"] in p for p in problems), f"{plant.name}: {problems}"


@pytest.mark.parametrize("plant", SPEC_PLANTS, ids=lambda p: p.stem)
def test_planted_spec_error_differs_from_the_known_good_one(plant):
    ns = runpy.run_path(str(plant))
    assert ns["plant"](fx.spec(), fx.rule()) != (fx.spec(), fx.rule())


def test_planted_spec_error_files_have_header_and_cover_the_handover_list():
    names = {p.stem for p in SPEC_PLANTS}
    for needed in ["spec_missing_hypothesis", "spec_split_not_one", "spec_split_wrong_keys",
                   "spec_arms_malformed", "spec_no_guardrails", "spec_unknown_primary_metric",
                   "spec_unknown_guardrail", "spec_rule_missing_alpha"]:
        assert needed in names
    for p in SPEC_PLANTS + FREEZE_PLANTS:
        text = p.read_text(encoding="utf-8")
        assert text.startswith("# PLANTS:"), p.name
        assert "Must" in text.split("\n\n")[0], p.name


@pytest.mark.parametrize("metric", ["cta_rate", "bounce_rate", "read_to_end_rate"])
def test_every_known_metric_is_ok_as_primary(metric):
    assert validate_spec(fx.spec(primary_metric=metric, guardrails=["bounce_rate"]), fx.rule()) == []


def test_split_that_is_off_by_a_little_is_still_a_problem():
    spec = fx.spec(split={fx.CURRENT: 0.5, fx.CHALLENGER: 0.51})
    assert any("split" in p for p in validate_spec(spec, fx.rule()))


def test_uneven_split_that_adds_up_to_one_is_ok():
    spec = fx.spec(split={fx.CURRENT: 0.7, fx.CHALLENGER: 0.3})
    assert validate_spec(spec, fx.rule()) == []


def test_empty_rule_reports_all_three_missing_keys():
    problems = " | ".join(validate_spec(fx.spec(), {}))
    assert all(k in problems for k in ("alpha", "power", "guardrail_tolerance"))


# ---------- freeze ----------

def frozen(tmp_path, **kw):
    return freeze(fx.spec(), fx.rule(), tmp_path, **kw)


def test_freeze_writes_plan_json_under_the_experiment_id(tmp_path):
    frozen(tmp_path)
    assert (tmp_path / "exp-cta-1" / "plan.json").is_file()


def test_freeze_plan_has_the_agreed_keys(tmp_path):
    plan = frozen(tmp_path)
    assert set(plan) == {"spec", "rule", "min_per_arm", "visits", "hash", "frozen_at"}


def test_freeze_file_matches_the_returned_plan(tmp_path):
    plan = frozen(tmp_path)
    on_disk = json.loads((tmp_path / "exp-cta-1" / "plan.json").read_text(encoding="utf-8"))
    assert on_disk == plan


def test_freeze_stores_spec_and_rule_unchanged(tmp_path):
    plan = frozen(tmp_path)
    assert plan["spec"] == fx.spec() and plan["rule"] == fx.rule()


def test_freeze_min_per_arm_comes_from_sample_size(tmp_path):
    plan = frozen(tmp_path)
    assert plan["min_per_arm"] == sample_size(0.05, 0.2, 0.05, 0.8)


def test_freeze_visits_cover_the_smaller_arm_plus_ten_percent(tmp_path):
    plan = frozen(tmp_path)
    assert plan["visits"] == math.ceil(plan["min_per_arm"] / 0.5 * 1.1)


def test_freeze_visits_grow_when_the_split_is_uneven(tmp_path):
    spec = fx.spec(split={fx.CURRENT: 0.8, fx.CHALLENGER: 0.2})
    plan = freeze(spec, fx.rule(), tmp_path)
    assert plan["visits"] == math.ceil(plan["min_per_arm"] / 0.2 * 1.1)


def test_freeze_hash_is_sha256_hex(tmp_path):
    h = frozen(tmp_path)["hash"]
    assert len(h) == 64 and set(h) <= set("0123456789abcdef")


def test_freeze_hash_is_the_same_for_the_same_spec_in_another_dir(tmp_path):
    a = freeze(fx.spec(), fx.rule(), tmp_path / "a")["hash"]
    b = freeze(fx.spec(), fx.rule(), tmp_path / "b")["hash"]
    assert a == b


def test_freeze_hash_ignores_key_order(tmp_path):
    reordered = dict(reversed(list(fx.spec().items())))
    a = freeze(fx.spec(), fx.rule(), tmp_path / "a")["hash"]
    b = freeze(reordered, dict(reversed(list(fx.rule().items()))), tmp_path / "b")["hash"]
    assert a == b


def test_freeze_hash_changes_when_spec_changes(tmp_path):
    a = freeze(fx.spec(), fx.rule(), tmp_path / "a")["hash"]
    b = freeze(fx.spec(seed=8), fx.rule(), tmp_path / "b")["hash"]
    assert a != b


def test_freeze_hash_changes_when_rule_changes(tmp_path):
    a = freeze(fx.spec(), fx.rule(), tmp_path / "a")["hash"]
    b = freeze(fx.spec(), fx.rule(alpha=0.01), tmp_path / "b")["hash"]
    assert a != b


def test_freeze_stores_the_given_time(tmp_path):
    assert frozen(tmp_path, at="2026-12-02T10:00:00Z")["frozen_at"] == "2026-12-02T10:00:00Z"


def test_freeze_does_not_change_the_callers_spec(tmp_path):
    spec, rule = fx.spec(), fx.rule()
    before = copy.deepcopy((spec, rule))
    freeze(spec, rule, tmp_path)
    assert (spec, rule) == before


def test_freeze_invalid_spec_raises_and_writes_nothing(tmp_path):
    with pytest.raises(ValueError, match="hypothesis"):
        freeze(fx.spec(hypothesis=""), fx.rule(), tmp_path / "exp")
    assert not (tmp_path / "exp").exists() or list((tmp_path / "exp").rglob("*.json")) == []


def test_freeze_rule_without_alpha_raises(tmp_path):
    with pytest.raises(ValueError, match="alpha"):
        freeze(fx.spec(), {"power": 0.8, "guardrail_tolerance": 0.02}, tmp_path)


def test_freeze_same_plan_again_returns_the_existing_one(tmp_path):
    first = frozen(tmp_path, at="2026-12-02T10:00:00Z")
    again = frozen(tmp_path, at="2026-12-09T10:00:00Z")
    assert again == first


def test_freeze_same_plan_again_leaves_the_file_untouched(tmp_path):
    frozen(tmp_path, at="2026-12-02T10:00:00Z")
    path = tmp_path / "exp-cta-1" / "plan.json"
    before = path.read_bytes()
    frozen(tmp_path, at="2026-12-09T10:00:00Z")
    assert path.read_bytes() == before


@pytest.mark.parametrize("plant", FREEZE_PLANTS, ids=lambda p: p.stem)
def test_planted_change_after_freeze_is_refused(plant, tmp_path):
    frozen(tmp_path)
    spec, rule = runpy.run_path(str(plant))["plant"](fx.spec(), fx.rule())
    with pytest.raises(ValueError, match="plan changed after freeze"):
        freeze(spec, rule, tmp_path)


@pytest.mark.parametrize("plant", FREEZE_PLANTS, ids=lambda p: p.stem)
def test_planted_change_after_freeze_does_not_overwrite(plant, tmp_path):
    first = frozen(tmp_path)
    spec, rule = runpy.run_path(str(plant))["plant"](fx.spec(), fx.rule())
    with pytest.raises(ValueError):
        freeze(spec, rule, tmp_path)
    assert load_plan(tmp_path, "exp-cta-1") == first


# ---------- load_plan ----------

def test_load_plan_returns_what_freeze_wrote(tmp_path):
    plan = frozen(tmp_path)
    assert load_plan(tmp_path, "exp-cta-1") == plan


def test_load_plan_of_an_unfrozen_experiment_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_plan(tmp_path, "exp-cta-1")


def test_load_plan_of_another_id_raises(tmp_path):
    frozen(tmp_path)
    with pytest.raises(FileNotFoundError):
        load_plan(tmp_path, "exp-other")


# ---------- code review 2026-12-02: rule values in range ----------

@pytest.mark.parametrize("override", [{"alpha": 1.5}, {"alpha": 0}, {"power": 1.0},
                                      {"power": -0.1}, {"guardrail_tolerance": -0.01},
                                      {"alpha": "x"}])
def test_rule_value_out_of_range_is_a_problem(override):
    assert validate_spec(fx.spec(), fx.rule(**override))


def test_non_numeric_split_is_a_problem_not_a_crash():
    assert any("split" in p for p in validate_spec(
        fx.spec(split={"control": "half", "default": "half"}), fx.rule()))

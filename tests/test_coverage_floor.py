"""The coverage floor checker (config/coverage.yaml): planted low total, no data. Per-module
floors were dropped (the user 2026-12-06, simplify job): one weak module alone passes."""
from tests.coverage_floor import below

CFG = {"total_min": 90, "areas": ["pipeline/build"]}


def rep(**files):
    return {"files": {f: {"summary": {"num_statements": n, "covered_lines": c,
                                      "percent_covered": 100.0 * c / n}} for f, (n, c) in files.items()}}


def test_known_good_all_floors_met():
    assert below(rep(**{"pipeline/build/a.py": (100, 95), "pipeline/other.py": (10, 0)}), CFG) == []


def test_one_weak_module_passes_while_the_total_holds():
    assert below(rep(**{"pipeline/build/a.py": (1000, 990), "pipeline/build/b.py": (10, 6)}), CFG) == []


def test_plant_the_total_below_its_floor():
    out = below(rep(**{"pipeline/build/a.py": (100, 80), "pipeline/build/b.py": (100, 85)}), CFG)
    assert out == ["total: 82.5% < 90%"]


def test_plant_no_data_is_not_run_never_a_pass():
    assert "not run" in below({"files": {}}, CFG)[0]

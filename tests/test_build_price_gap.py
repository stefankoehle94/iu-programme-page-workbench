"""Decision (c), 2026-12-02: a missing price is a top-fact gap, not a blocking "not run".
Offline, FakeRunner. Tests first: the code does not exist yet.

Contracts pinned (from the brief):
  config/build.yaml `not_run_when_gap: {price_label: [price]}`: a required check that is not_run
    does not block when every field listed for it is a top-fact gap (open or accepted by the user).
  decision.status "exception", decision.top_fact_gaps has "price", reason contains
    "top facts are gaps" and "price", never starts "not run:".
  decision.not_run still lists price_label; decision["excused_not_run"] ==
    [{"check": "price_label", "fields": ["price"], "because": "top-fact gap"}].
  Accepted by the user -> auto_released, reason mentions "accepted by the user" and "price".
  compare.status_of(report of the open-price-gap page) == "exception: price".
Planted errors: tests/planted_errors/build_price_gap/*.py; each defines scenario() -> kwargs for
  fpg.run and must stay an exception whose reason starts "not run:"
  (or, with EXPECT = "open_gap": reason "top facts are gaps", price still open).
"""
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.compare import status_of
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_price_gap as fpg

ROOT = fx.ROOT
PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "build_price_gap"
PLANTS = sorted(PLANT_DIR.glob("*.py"))
EXCUSED = [{"check": "price_label", "fields": ["price"], "because": "top-fact gap"}]


def test_real_build_yaml_has_the_excuse():
    cfg = yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))
    assert cfg["not_run_when_gap"] == {"price_label": ["price"]}
    assert "price" in yaml.safe_load((ROOT / "config" / "settings.yaml").read_text())["top_facts"]


def test_open_price_gap_is_a_top_fact_gap_exception(tmp_path):
    r = fpg.run(tmp_path, decisions=[])
    dec = r["report"]["decision"]
    assert dec["status"] == "exception" and r["status"] == "exception"
    assert "price" in dec["top_fact_gaps"]
    assert "top facts are gaps" in dec["reason"] and "price" in dec["reason"]
    assert not dec["reason"].startswith("not run:")


def test_the_not_run_stays_honest_and_the_excuse_is_listed(tmp_path):
    dec = fpg.run(tmp_path, decisions=[])["report"]["decision"]
    assert "price_label" in dec["not_run"]
    assert dec["excused_not_run"] == EXCUSED


def test_status_of_names_the_price_gap(tmp_path):
    r = fpg.run(tmp_path, decisions=[])
    assert status_of({**r["report"], "status": r["status"]}) == "exception: price"


def test_user_accepted_price_gap_releases_the_page(tmp_path):
    r = fpg.run(tmp_path, decisions=[fpg.exc(), fpg.resolve()])
    dec = r["report"]["decision"]
    assert r["status"] == "auto_released", dec
    assert "accepted by the user" in dec["reason"] and "price" in dec["reason"]
    assert [a["field"] for a in r["report"]["accepted_gaps"]] == ["price"]
    assert dec["excused_not_run"] == EXCUSED and "price_label" in dec["not_run"]


def test_without_the_config_entry_the_gap_page_is_blocked(tmp_path):
    # known-good contrast for the plants: the very same page, no excuse configured
    r = fpg.run(tmp_path, decisions=[], cfg=fpg.cfg_with(None))
    assert r["status"] == "exception" and r["report"]["decision"]["reason"].startswith("not run:")


@pytest.mark.parametrize("path", PLANTS, ids=lambda p: p.stem)
def test_planted_errors_stay_blocked(path, tmp_path):
    plant = runpy.run_path(str(path))
    r = fpg.run(tmp_path, **plant["scenario"]())
    dec = r["report"]["decision"]
    assert r["status"] == "exception", (path.name, dec)
    if plant.get("EXPECT") == "open_gap":      # the excuse applies, the gap is just not accepted
        assert "price" in dec["top_fact_gaps"] and r["report"]["accepted_gaps"] == []
        assert "top facts are gaps" in dec["reason"], dec["reason"]
    else:
        assert dec["reason"].startswith("not run:"), (path.name, dec["reason"])


def test_plants_exist_and_say_what_they_plant():
    assert len(PLANTS) >= 5
    for p in PLANTS:
        first = p.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("# PLANTS:") and "Must" in first, p.name


# ===== code review 2026-12-02: the excuse needs a real "no price shown", and a structured status =====

def accepted():
    return [fpg.exc(), fpg.resolve()]


def test_missing_price_label_config_is_never_excused_even_after_an_accept(tmp_path):
    """not_run because the check has no config is not 'the page shows no price'."""
    cfg = fpg.cfg_with()
    cfg.pop("price_label", None)
    r = fpg.run(tmp_path, decisions=accepted(), cfg=cfg)
    assert r["status"] == "exception"
    assert r["report"]["decision"]["reason"].startswith("not run:")
    assert not r["report"]["decision"].get("excused_not_run")


def test_a_made_up_price_amount_never_releases_with_an_accepted_price_gap(tmp_path):
    """With the price a gap, a sentence 'kostet 49 € im Monat' has no fact to stand on."""
    out = fpg.writer_without_price()
    cost = next(s for s in out["sections"] if s["key"] == "cost")
    cost["sentences"] = [fx._s("Das Studium kostet regulär 49 € im Monat.")]
    r = fpg.run(tmp_path, decisions=accepted(), writer=out)
    assert r["status"] == "exception"


def test_decision_says_what_blocked_it(tmp_path):
    assert fpg.run(tmp_path / "a", decisions=[])["report"]["decision"]["blocked_by"] == "top_fact_gap"
    cfg = fpg.cfg_with(None)
    assert fpg.run(tmp_path / "b", decisions=[], cfg=cfg)["report"]["decision"]["blocked_by"] == "not_run"
    assert fpg.run(tmp_path / "c", decisions=accepted())["report"]["decision"].get("blocked_by") is None


def test_status_of_uses_blocked_by_not_the_reason_text():
    rep = {"status": "exception", "passed_round": 1,
           "decision": {"status": "exception", "reason": "reworded text", "blocked_by": "top_fact_gap",
                        "top_fact_gaps": ["price"], "not_run": ["price_label"]}}
    assert status_of(rep) == "exception: price"
    rep["decision"]["blocked_by"] = "not_run"
    assert status_of(rep) == "exception: reworded text"


def test_real_config_not_run_when_gap_maps_checks_to_lists_of_fields():
    import yaml
    cfg = yaml.safe_load((fx.ROOT / "config/build.yaml").read_text(encoding="utf-8"))
    for check, fields in cfg["not_run_when_gap"].items():
        assert isinstance(fields, list) and fields and all(isinstance(f, str) for f in fields), check


def test_every_short_name_in_programmes_yaml_is_text():
    """YAML reads `short_name: no` as False; a short name must be quoted text."""
    import yaml
    progs = yaml.safe_load((fx.ROOT / "config/programmes.yaml").read_text(encoding="utf-8"))
    for p in progs["programmes"]:
        if "short_name" in p:
            assert isinstance(p["short_name"], str) and p["short_name"].strip(), p["slug"]

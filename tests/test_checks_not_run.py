"""Tests: no check may pass without its input; every check is explained in plain words.

Written before the code exists. Planted inputs: tests/planted_errors/checks_not_run.py.
"""
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "planted_errors"))
import checks_not_run as planted  # noqa: E402

from pipeline.checks.text import (  # noqa: E402
    CheckResult, check_du, check_glossary, check_keywords, check_pressure,
    check_readability, check_seo, explain, load_glossary, load_rules, run_text_checks,
)

ROOT = Path(__file__).resolve().parents[1]
EXPLANATIONS = ROOT / "config" / "check_explanations.yaml"
GOOD_PAGE = (ROOT / "tests" / "planted_errors" / "text" / "known_good.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def assert_not_run(r, missing_word=None):
    assert r.status == "not_run"
    assert r.passed is False
    not_run_issues = [i for i in r.issues if i.startswith("not run:")]
    assert not_run_issues
    if missing_word:
        assert any(missing_word in i.lower() for i in not_run_issues)
    assert isinstance(r.input, dict) and r.input


# ---- CheckResult shape ------------------------------------------------------

def test_status_derived_from_passed_when_not_given():
    assert CheckResult("x", "gate", True).status == "pass"
    assert CheckResult("x", "gate", False, None, ["boom"]).status == "fail"


def test_input_defaults_to_dict():
    assert isinstance(CheckResult("x", "gate", True).input, dict)


def test_explicit_not_run_status_kept():
    r = CheckResult("x", "gate", False, None, ["not run: nothing"], status="not_run")
    assert r.status == "not_run" and r.passed is False


# ---- planted errors: missing input -> not_run -----------------------------------

def test_empty_keyword_map_is_not_run():
    r = check_keywords(GOOD_PAGE, planted.EMPTY_KEYWORDS)
    assert_not_run(r, "keyword")
    assert r.input["keywords"] == 0


def test_empty_glossary_is_not_run():
    assert_not_run(check_glossary(GOOD_PAGE, planted.EMPTY_GLOSSARY), "glossary")


def test_empty_formal_address_list_is_not_run(rules):
    r = check_du(GOOD_PAGE, {**rules, **planted.EMPTY_FORMAL_ADDRESS})
    assert_not_run(r, "formal_address")


def test_empty_pressure_lists_is_not_run(rules):
    r = check_pressure(GOOD_PAGE, {**rules, **planted.EMPTY_PRESSURE_LISTS})
    assert_not_run(r)


def test_pressure_with_only_one_list_still_runs(rules):
    r = check_pressure(GOOD_PAGE, {**rules, "pressure_phrases": [], "banned_phrases": ["absolut krisensicher"]})
    assert r.status in ("pass", "fail")


def test_readability_without_text_is_not_run(rules):
    r = check_readability(planted.EMPTY_PAGE, rules)
    assert_not_run(r, "text")


def test_seo_on_empty_page_is_not_run(rules):
    assert_not_run(check_seo(planted.NO_HEAD_NO_BODY_PAGE, rules))


# ---- known good: real inputs never give not_run -----------------------------------

def test_real_inputs_never_not_run(rules):
    results = run_text_checks(GOOD_PAGE, rules)
    results.append(check_glossary(GOOD_PAGE, load_glossary()))
    results.append(check_keywords(GOOD_PAGE, ["Studium"]))
    for r in results:
        assert r.status in ("pass", "fail"), r.name
        assert r.input and isinstance(r.input, dict), r.name
        assert r.status == ("pass" if r.passed else "fail")


def test_real_fail_stays_fail_not_not_run(rules):
    html = ('<html lang="de"><head><title>Dein Studium</title></head><body><h1>T</h1>'
            "<p>Wir freuen uns, dass Sie bei uns studieren.</p></body></html>")
    r = check_du(html, rules)
    assert r.status == "fail" and not r.passed


def test_keywords_input_counts_keywords(rules):
    r = check_keywords(GOOD_PAGE, ["Studium", "Fernstudium"])
    assert r.input["keywords"] == 2


# ---- explanations ---------------------------------------------------------------

def _entries():
    return yaml.safe_load(EXPLANATIONS.read_text(encoding="utf-8"))


def test_explanations_file_covers_every_check(rules):
    entries = _entries()
    names = {r.name for r in run_text_checks(GOOD_PAGE, rules)} | {"glossary", "keywords"}
    for name in names:
        assert name in entries, f"no explanation for {name}"
        for key in ("label", "what", "how", "threshold"):
            assert str(entries[name].get(key, "")).strip(), f"{name}.{key} empty"


def test_explain_returns_all_keys(rules):
    for r in run_text_checks(GOOD_PAGE, rules):
        e = explain(r, rules)
        assert set(e) >= {"label", "what", "how", "threshold", "numbers", "missing"}
        assert e["label"] and e["what"] and e["how"] and e["threshold"]
        assert e["missing"] in ("", None)


def test_no_label_is_the_raw_name(rules):
    names = {r.name for r in run_text_checks(GOOD_PAGE, rules)} | {"glossary", "keywords"}
    for name in names:
        label = explain(CheckResult(name, "gate", True), rules)["label"]
        assert label != name and label.strip()


def test_readability_label_names_the_method(rules):
    r = CheckResult("readability", "score", True, 70.0)
    assert "Flesch-Amstad" in explain(r, rules)["label"]


def test_threshold_names_config_file(rules):
    r = CheckResult("readability", "score", True, 70.0)
    assert "config/text_rules.yaml" in explain(r, rules)["threshold"]


def test_check_without_explanation_raises(rules):
    r = CheckResult(planted.UNEXPLAINED_CHECK_NAME, "gate", True)
    with pytest.raises((KeyError, ValueError)):
        explain(r, rules)


def test_not_run_keywords_explains_what_is_missing(rules):
    e = explain(check_keywords(GOOD_PAGE, []), rules)
    assert "keyword" in e["missing"].lower()


def test_readability_numbers_show_score_and_target(rules):
    r = CheckResult("readability", "score", False, 42.84, ["readability 42.8 below target 60"])
    e = explain(r, rules)
    assert "42.8" in e["numbers"]
    assert str(rules["readability"]["target_min"]) in e["numbers"]


# ---- review 2026-12-02: an empty page must never pass a text check ----

EMPTY_PAGES = ["", "<html><head></head><body></body></html>",
               "<html><body><script>var x=1</script></body></html>"]


@pytest.mark.parametrize("html", EMPTY_PAGES)
@pytest.mark.parametrize("name", ["du", "no_pressure"])
def test_plant_empty_page_text_gates_not_run(html, name):
    from pipeline.checks.text import check_du, check_pressure, load_rules, status
    fn = {"du": check_du, "no_pressure": check_pressure}[name]
    r = fn(html, load_rules())
    assert status(r) == "not_run" and r.passed is False
    assert "no text" in r.issues[0]


@pytest.mark.parametrize("html", EMPTY_PAGES)
def test_plant_empty_page_glossary_not_run(html):
    from pipeline.checks.text import check_glossary, load_glossary, status
    r = check_glossary(html, load_glossary())
    assert status(r) == "not_run" and "no text" in r.issues[0]


@pytest.mark.parametrize("key,fn_name", [("seo", "check_seo"),
                                         ("readability", "check_readability")])
def test_plant_missing_rule_block_is_not_run_not_a_crash(key, fn_name):
    import pipeline.checks.text as t
    rules = {k: v for k, v in t.load_rules().items() if k != key}
    html = "<html lang='de'><head><title>T</title></head><body><h1>H</h1><p>Du lernst.</p></body></html>"
    r = getattr(t, fn_name)(html, rules)
    assert t.status(r) == "not_run" and key in r.issues[0]


def test_title_only_page_still_checked_for_du():
    """Text in the title alone is text: the du check runs (and fails on 'Sie')."""
    from pipeline.checks.text import check_du, load_rules, status
    r = check_du("<html><head><title>Wir beraten Sie gern</title></head><body></body></html>",
                 load_rules())
    assert status(r) == "fail"


def test_malformed_glossary_entry_is_skipped_not_a_crash():
    from pipeline.checks.text import check_glossary, status
    g = {"forbidden": [{"term": "Fernuni", "use_instead": "IU"}, {"no_term": "x"}, "junk"]}
    r = check_glossary("<html><body><p>Die Fernuni ist gut.</p></body></html>", g)
    assert status(r) == "fail"


def test_readability_target_zero_is_a_real_target():
    from pipeline.checks.text import check_readability, load_rules, status
    rules = load_rules()
    rules["readability"] = {**rules["readability"], "target_min": 0}
    assert status(check_readability("<html><body><p>Du lernst.</p></body></html>", rules)) == "pass"

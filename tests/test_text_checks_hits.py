"""CheckResult.hits: exact text fragments to highlight in the workbench."""
from dataclasses import fields

import pytest

from pipeline.checks.text import CheckResult, check_du, check_pressure, load_rules


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def wrap(body):
    return ('<html lang="de"><head><title>Dein Studium</title></head>'
            f"<body><h1>Titel</h1>{body}</body></html>")


def test_hits_field_with_empty_default():
    """hits stays a positional field after warnings (status/input/checked come after it)."""
    names = [f.name for f in fields(CheckResult)]
    assert names.index("hits") == names.index("warnings") + 1
    assert CheckResult("x", "gate", True).hits == []


def test_hits_default_is_not_shared():
    a, b = CheckResult("x", "gate", True), CheckResult("y", "gate", True)
    a.hits.append("z")
    assert b.hits == []


def test_du_hits_hold_formal_word(rules):
    """PLANT: formal 'Sie' mid-sentence must appear in hits."""
    r = check_du(wrap("<p>Wir beraten Sie gern.</p>"), rules)
    assert not r.passed
    assert r.hits == ["Sie"]


def test_du_hits_empty_when_clean(rules):
    r = check_du(wrap("<p>Wir beraten Dich gern.</p>"), rules)
    assert r.passed and r.hits == []


def test_du_sentence_start_is_not_a_hit(rules):
    r = check_du(wrap("<p>Es ist spät. Sie kommen morgen.</p>"), rules)
    assert r.passed and "Sie" not in r.hits


def test_pressure_hit_keeps_page_case(rules):
    """PLANT: pressure phrase; hit has the page's capitalisation, not the config's."""
    r = check_pressure(wrap("<p>Begrenzte Plätze für alle.</p>"), rules)
    assert not r.passed
    assert "Begrenzte Plätze" in r.hits


def test_pressure_warning_phrase_is_a_hit(rules):
    r = check_pressure(wrap("<p>Das ist Garantiert gut.</p>"), rules)
    assert r.passed and r.warnings
    assert "Garantiert" in r.hits


def test_pressure_hits_empty_when_clean(rules):
    r = check_pressure(wrap("<p>Bewirb Dich, wann Du willst.</p>"), rules)
    assert r.hits == []


def test_pressure_hits_have_no_duplicates(rules):
    """The same phrase twice on a page is one hit."""
    from pipeline.checks.text import check_pressure
    html = "<html><body><p>Absolut krisensicher.</p><p>Absolut krisensicher.</p></body></html>"
    assert check_pressure(html, rules).hits == ["Absolut krisensicher"]

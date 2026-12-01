"""Every example in tests/rule_examples.yaml must behave as its 'expect' says."""
from pathlib import Path

import pytest
import yaml

from pipeline.checks.text import check_du, check_glossary, check_pressure, load_glossary, load_rules

EXAMPLES = yaml.safe_load((Path(__file__).parent / "rule_examples.yaml").read_text(encoding="utf-8")) or []


def run(check, html):
    if check == "du":
        return check_du(html, load_rules())
    if check == "no_pressure":
        return check_pressure(html, load_rules())
    if check == "glossary":
        return check_glossary(html, load_glossary())
    raise AssertionError(f"unknown check {check}")


def test_examples_file_has_seed_examples():
    assert len(EXAMPLES) >= 3


@pytest.mark.parametrize("ex", EXAMPLES, ids=lambda e: f"{e['check']}-{e['expect']}-{e['text'][:25]}")
def test_example(ex):
    html = ('<html lang="de"><head><title>Dein Studium</title></head>'
            f"<body><h1>Titel</h1><p>{ex['text']}</p></body></html>")
    r = run(ex["check"], html)
    if ex["expect"] == "fail":
        assert not r.passed
    elif ex["expect"] == "pass":
        assert r.passed and not r.warnings
    else:
        assert r.passed and r.warnings

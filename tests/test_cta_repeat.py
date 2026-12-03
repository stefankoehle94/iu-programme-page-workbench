"""Phase B (the user via Control, 2026-12-03: "Yes, same CTA up to 3×"): the one primary CTA may
repeat at up to 3 places (hero, after cost, end) with ONE label and ONE target; never two
different primary actions. Tests written before the code."""
import pytest

from pipeline.checks.text import check_one_primary_cta, load_rules
from pipeline.images.reuse import page_design_problems

BTN = '<a class="cta" data-cta="primary" href="{href}">{label}</a>'
LABEL = "Studienbroschüre anfordern"


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def wrap(body):
    return f'<html lang="de"><head><title>x</title></head><body><h1>T</h1>{body}</body></html>'


def btns(n, label=LABEL, href="#"):
    return "".join(BTN.format(label=label, href=href) for _ in range(n))


@pytest.mark.parametrize("n", [1, 2, 3])
def test_same_cta_up_to_three_times_passes(rules, n):
    r = check_one_primary_cta(wrap(btns(n)), rules)
    assert r.passed, r.issues


def test_plant_four_identical_fails(rules):
    r = check_one_primary_cta(wrap(btns(4)), rules)
    assert not r.passed and "at most 3" in " ".join(r.issues)


def test_plant_second_label_fails(rules):
    r = check_one_primary_cta(wrap(btns(1) + btns(1, label="Jetzt bewerben")), rules)
    assert not r.passed and "label" in " ".join(r.issues)


def test_plant_second_target_fails(rules):
    r = check_one_primary_cta(wrap(btns(1) + btns(1, href="/bewerben")), rules)
    assert not r.passed and "target" in " ".join(r.issues)


def test_plant_none_fails(rules):
    assert not check_one_primary_cta(wrap("<p>x</p>"), rules).passed


def test_max_comes_from_config(rules):
    assert rules["cta"]["max_primary"] == 3


def test_header_button_follows_repeated_primary():
    html = ('<html><body><header><a class="cta cta-secondary" data-cta="secondary" href="#">'
            f'{LABEL}</a></header>' + btns(3) + '<section data-section="hero">'
            '<div class="frame no-photo"></div></section></body></html>')
    assert page_design_problems(html) == []


def test_plant_header_button_other_target_with_repeated_primary():
    html = ('<html><body><header><a class="cta cta-secondary" data-cta="secondary" href="/x">'
            f'{LABEL}</a></header>' + btns(3) + '</body></html>')
    assert any("same target" in p for p in page_design_problems(html))

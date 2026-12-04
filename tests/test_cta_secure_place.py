"""The user's decision (Control question card, 2026-12-03): the overview's primary CTA is
„Studienplatz sichern" (hero, cost, next_step; href "#" until the thank-you page). The brochure
stays as a visible SECONDARY outline button in the hero and at the end. Gate one_primary_cta is
unchanged: one primary label, one target. The CTA label itself is never pressure."""
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.checks.text import check_one_primary_cta, check_pressure, load_rules
from tests.planted_errors.build import fixtures as fx

REPO = Path(__file__).resolve().parent.parent
BUILD = yaml.safe_load((REPO / "config/build.yaml").read_text(encoding="utf-8"))
TYPES = yaml.safe_load((REPO / "config/page_types.yaml").read_text(encoding="utf-8"))
PRIMARY, SECONDARY = "Studienplatz sichern", "Studienbroschüre anfordern"


def _html():
    from pipeline.build.render import render
    page = fx.good_page()
    legacy = fx.legacy_build_cfg()          # the fixture page has the legacy sections
    cfg = {**legacy, "cta": {**BUILD["cta"], "places": legacy["cta"]["places"],
                             "secondary": legacy["cta"]["secondary"]}}
    page["cta"] = dict(cfg["cta"])
    return render(page, fx.facts_by_id(), {s: m["url"] for s, m in fx.SOURCE_META.items()},
                  fx.source_info(), cfg)


def test_config_primary_is_secure_place_and_brochure_is_secondary():
    assert BUILD["cta"]["label"] == PRIMARY and BUILD["cta"]["href"] == "#"
    assert BUILD["cta"]["places"] == ["hero", "cost_time", "contact"]       # overview basics 2026-12-04
    sec = BUILD["cta"]["secondary"]
    assert sec["label"] == SECONDARY and sec["places"] == ["hero", "lead"]
    assert TYPES["next_steps"]["secure_place"]["label"] == PRIMARY


def test_rendered_page_has_one_primary_label_and_the_brochure_as_outline():
    soup = BeautifulSoup(_html(), "html.parser")
    primary = soup.find_all(attrs={"data-cta": "primary"})
    assert primary and {" ".join(a.get_text().split()) for a in primary} == {PRIMARY}
    brochure = [a for a in soup.find_all("a") if " ".join(a.get_text().split()) == SECONDARY]
    assert len(brochure) >= 2                                    # hero and end
    assert all(a.get("data-cta") == "secondary" and "cta-secondary" in a.get("class", [])
               for a in brochure)
    hero = soup.find(attrs={"data-section": "hero"}) or soup
    assert any(" ".join(a.get_text().split()) == SECONDARY for a in hero.find_all("a"))
    assert check_one_primary_cta(_html(), load_rules()).status == "pass"


def test_plant_two_different_primary_labels_still_fails():
    html = _html().replace(f'data-cta="secondary" href="#">{SECONDARY}',
                           f'data-cta="primary" href="#">{SECONDARY}', 1)
    assert html != _html()
    r = check_one_primary_cta(html, load_rules())
    assert r.status == "fail" and any("different labels" in i for i in r.issues)


def test_the_cta_label_is_not_pressure():
    assert check_pressure(_html(), load_rules()).status in ("pass", "not_run")
    assert "sichern" not in " ".join(load_rules().get("pressure_phrases") or []).lower().split()


def test_judge_prompt_tells_the_tone_judge_to_leave_the_cta_label_alone():
    text = (REPO / "prompts/judge.md").read_text(encoding="utf-8")
    assert PRIMARY in text and "pressure" in text.lower()

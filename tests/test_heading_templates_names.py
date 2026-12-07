"""A programme name is a name (the user 2026-12-07): the heading templates read correctly with
the name exactly as given, so no preposition sits right before {programme} (it would need a
case: "in Soziale Arbeit"), and each template is still used (its words are plain)."""
import re

import pytest

from pipeline.build.inputs import heading_for
from tests.planted_errors.build import fixtures as fx

CFG = fx.real_build_cfg()
NAMES = ["Soziale Arbeit", "Angewandte Ethik", "Psychologie"]
CASE_WORDS = r"(?:in|im|mit|an|am|von|vom|zu|zum|zur|bei|beim|für|über|aus|auf|nach|gegen|durch|ohne|um)"
TEMPLATES = [(s["key"], s["heading_template"]) for s in CFG["sections"] if s.get("heading_template")]


@pytest.mark.parametrize("key,tpl", TEMPLATES)
def test_plant_no_template_puts_a_preposition_right_before_the_name(key, tpl):
    assert not re.search(rf"\b{CASE_WORDS}\s+\{{programme\}}", tpl, re.I), tpl


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("sec", [s for s in CFG["sections"] if s.get("heading_template")],
                         ids=lambda s: s["key"])
def test_every_template_is_used_and_keeps_the_name_verbatim(sec, name):
    heading, used, why = heading_for(sec, name, None, CFG)
    assert used, why
    assert name in heading and "{" not in heading


def test_the_planted_old_wording_is_what_the_check_catches():
    assert re.search(rf"\b{CASE_WORDS}\s+\{{programme\}}", "Was lernst Du in {programme}?", re.I)


def test_the_check_catalogue_and_why_text_show_the_readability_target_from_config():
    from pipeline.checks.text import load_rules
    from pipeline.util import read_yaml
    from tests.planted_errors.build.fixtures import ROOT
    target = str(load_rules()["readability"]["target_min"])
    assert target in read_yaml(ROOT / "config" / "check_why.yaml")["readability"]
    assert target in CFG["checks"]["readability"]["threshold"]

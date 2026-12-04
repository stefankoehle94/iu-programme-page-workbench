"""Overview page basics, Task B1 (spec docs/superpowers/specs/2026-12-04-overview-page-basics-design.md
§4, §10a.3; the user approved 2026-12-04): the section order, top facts if present, no fact box."""
from pathlib import Path

import yaml

from tests.planted_errors.build import fixtures as fx

ROOT = Path(__file__).resolve().parent.parent
ORDER = ["hero", "why", "why_iu", "models", "cost_time", "admission", "content", "recognition",
         "lead", "faq", "contact"]


def _yaml(p):
    return yaml.safe_load((ROOT / p).read_text(encoding="utf-8"))


def test_overview_section_order():
    pt = _yaml("config/page_types.yaml")["page_types"]["overview"]
    assert pt["sections"] == ORDER
    assert pt["interactive"] == "finder"
    keys = [s["key"] for s in _yaml("config/build.yaml")["sections"]]
    assert set(ORDER) <= set(keys)
    from pipeline.build.request import blueprint, load_page_types, make_request
    from pipeline.build.inputs import load_build_config
    req = make_request(fx.PROGRAMME["slug"])
    assert [s["key"] for s in blueprint(req, load_page_types(), load_build_config())] == ORDER


def test_deciding_questions_and_cta_places_use_the_new_keys():
    cfg = _yaml("config/build.yaml")
    keys = {s["key"] for s in cfg["sections"]}
    assert set(cfg["cta"]["places"]) <= keys and set(cfg["cta"]["secondary"]["places"]) <= keys
    dq = _yaml("config/page_types.yaml")["request_defaults"]["deciding_questions"]
    questions = {s["key"] for s in cfg["sections"] if s.get("question")}
    assert set(dq) <= questions


def test_saved_keyword_sections_map_to_the_new_keys():
    aliases = _yaml("config/build.yaml")["section_aliases"]
    assert aliases == {"cost": "cost_time", "time_model": "cost_time", "career": "why",
                       "next_step": "contact"}
    from pipeline.build.inputs import section_key
    assert section_key("cost") == "cost_time" and section_key("admission") == "admission"


def test_settings_name_top_facts_if_present():
    assert _yaml("config/settings.yaml")["top_facts_if_present"] == ["professional_recognition"]


def _fact(fid, field, status="auto_accepted"):
    return {"id": fid, "field": field, "value": "x", "quote": "x", "status": status}


def test_top_facts_if_present_absent_is_pass():
    from pipeline.build.loop import top_facts_check
    r = top_facts_check(["degree"], ["professional_recognition"],
                        usable_fields={"degree"}, all_fields={"degree"})
    assert r.passed and not r.issues


def test_top_facts_if_present_missing_fails():
    from pipeline.build.loop import top_facts_check
    r = top_facts_check(["degree"], ["professional_recognition"], usable_fields={"degree"},
                        all_fields={"degree", "professional_recognition"})
    assert not r.passed and "professional_recognition" in " ".join(r.issues)


def test_top_facts_if_present_usable_passes():
    from pipeline.build.loop import top_facts_check
    r = top_facts_check(["degree"], ["professional_recognition"],
                        usable_fields={"degree", "professional_recognition"},
                        all_fields={"degree", "professional_recognition"})
    assert r.passed


def test_no_fact_box_section_rendered():
    from pipeline.build.render import render
    page = fx.good_page()
    page["fact_box"] = [{"field": "degree", "label": "Abschluss", "value": "B.A.", "fact_id": "f_deg"}]
    html = render(page, build_cfg=fx.real_build_cfg())
    assert 'data-section="fact_box"' not in html and ">Kurz und knapp<" not in html

"""Phase B (the user via Control, 2026-12-03, "Yes"): overview order = hero → fact box → cost →
deciding questions → "Was lernst Du?" → career → FAQ → next step (docs/page_blueprint.md Part 2)."""
import yaml
from bs4 import BeautifulSoup

from pipeline.build.inputs import load_build_config
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx

# overview basics (the user approved 2026-12-04); the legacy order keeps its rendering test
ORDER = ["hero", "why", "why_iu", "models", "cost_time", "admission", "content", "recognition",
         "lead", "faq", "contact"]
LEGACY = [s["key"] for s in fx.legacy_cfg()["sections"]]


def test_build_config_order():
    assert [s["key"] for s in load_build_config()["sections"]] == ORDER


def test_page_type_order_matches():
    cfg = yaml.safe_load(open("config/page_types.yaml", encoding="utf-8"))
    assert cfg["page_types"]["overview"]["sections"] == ORDER


def test_rendered_order_follows_config_with_fact_box_after_hero():
    page = fx.good_page_with_fact_box()
    want = [k for k in LEGACY if k in {s["key"] for s in page["sections"]} or k == "next_step"]
    order = {k: i for i, k in enumerate(LEGACY)}
    page["sections"] = sorted(page["sections"], key=lambda s: order[s["key"]])
    soup = BeautifulSoup(render(page, build_cfg=fx.legacy_build_cfg()), "html.parser")
    got = [s["data-section"] for s in soup.find_all("section")]
    assert got[0] == "hero" and got[1] == "fact_box"
    assert got[2:] == [k for k in want if k != "hero"]

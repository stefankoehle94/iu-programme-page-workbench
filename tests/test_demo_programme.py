"""The made-up programme builds its overview end to end offline (tests/fixtures/demo_root.py),
and a guard keeps every programme name (real and demo) out of app/ and pipeline/.
Scope reduced 2026-12-02: one page per programme, the overview."""
import json

import pytest

from pipeline import registry
from pipeline.build import command
from tests.fixtures import demo_root as demo
from tests.test_phase5_offline import EchoRunner
from tests.test_programme_agnostic import ROOT, find_programme_mentions, programme_terms

OV = f"{demo.SLUG}__overview"


@pytest.fixture(scope="module")
def droot(tmp_path_factory):
    return demo.build_demo_root(tmp_path_factory.mktemp("demo") / "root")


def _report(root):
    return json.loads((root / f"data/pages/{demo.SLUG}/report.json").read_text(encoding="utf-8"))


def test_the_demo_root_holds_only_the_made_up_programme(droot):
    assert [p["slug"] for p in registry.programmes(droot)] == [demo.SLUG]


def test_one_overview_page_is_built_and_released(droot):
    pages = registry.pages(demo.SLUG, root=droot)
    assert [p["id"] for p in pages] == [OV]
    assert pages[0]["build"]["status"] == "auto_released"
    assert (droot / pages[0]["build"]["path"]).is_file()
    assert registry.children(OV, root=droot) == []
    assert not (droot / f"data/pages/{demo.SLUG}/tree.json").exists()


def test_the_overview_is_brief_only(droot):
    e = registry.get(OV, root=droot)
    assert e["origin"] == {"kind": "request", "url": None}
    assert registry.programmes(droot)[0]["origin"] == "request"


def test_the_h1_is_the_primary_keyword_and_the_subline_the_degree(droot):
    page = json.loads((droot / f"data/pages/{demo.SLUG}/page.json").read_text(encoding="utf-8"))
    assert page["h1"].lower() == "klangökologie studieren"          # the primary, exact
    assert page["h1_subline"] == "Bachelor · B.Sc."


# ---------- facts come only from the brief; the rest is a gap ----------

def quotes_not_in_brief(fact_doc: dict, brief_text: str) -> list[str]:
    return [f["id"] for f in fact_doc["facts"] if f["quote"] not in brief_text
            or f["source_id"] != demo.SRC]


def test_every_fact_is_a_sentence_of_the_brief(droot):
    text = (droot / "data/sources" / demo.SRC / "text.txt").read_text(encoding="utf-8")
    doc = json.loads((droot / f"data/facts/{demo.SLUG}.json").read_text(encoding="utf-8"))
    assert quotes_not_in_brief(doc, text) == []


def test_plant_an_invented_fact_is_caught():
    """Plant: a fact whose quote the brief never says (a made-up price)."""
    doc = {"facts": demo.facts() + [{**demo.facts()[0], "id": "f_bad",
                                     "quote": "Regulär kostet es 199 € im Monat."}]}
    assert quotes_not_in_brief(doc, "\n".join(demo.SENTENCES.values())) == ["f_bad"]


def test_what_the_brief_does_not_say_is_a_gap_on_the_page(droot):
    assert "trial_month" in {g["field"] for g in _report(droot)["gaps"]}
    html = (droot / f"data/pages/{demo.SLUG}/default.html").read_text(encoding="utf-8")
    assert "Probemonat" not in html                # a gap is hidden, never filled in


def test_plant_an_unframed_career_role_blocks_the_page(tmp_path, monkeypatch):
    """Plant: the brief's career sentence without "laut Studienschwerpunkt": iu_framing fails
    and the page is not released."""
    monkeypatch.setitem(demo.SENTENCES, "career_roles",
                        "Du misst Lärm in Städten und planst ruhigere Orte.")
    root = demo.build_demo_root(tmp_path / "root")
    rep = _report(root)
    assert rep["status"] == "exception" and "iu_framing" in rep["decision"]["reason"]


# ---------- the one-page commands work on it ----------

def test_recheck_and_rebuild_work_on_the_demo(droot):
    out = command.recheck_page(OV, root=droot, lighthouse=False)
    assert out["request_id"] == OV and out["checks"] and out["failed"] == []
    code, summary = command.rebuild_page(OV, EchoRunner(), root=droot)
    assert OV in summary and code == 0


# ---------- guard: no programme name (real or demo) in app/ or pipeline/ ----------

def all_terms():
    return programme_terms() + [demo.SLUG, demo.NAME]


def test_no_real_or_demo_programme_name_in_app_or_pipeline():
    files = [f for base in (ROOT / "app", ROOT / "pipeline") if base.exists()
             for f in base.rglob("*") if f.is_file() and f.suffix in (".py", ".yaml", ".yml",
                                                                       ".json", ".md", ".j2")]
    assert find_programme_mentions(files, all_terms()) == []


@pytest.mark.parametrize("text", [
    'def page(slug="klangoekologie"):\n    return slug\n',
    "DEFAULT_PROGRAMME = 'Klangökologie'\n",
    "programme: soziale-arbeit\n",
])
def test_plant_a_programme_default_is_caught(tmp_path, text):
    f = tmp_path / "defaults.py"
    f.write_text(text, encoding="utf-8")
    assert find_programme_mentions([f], all_terms())

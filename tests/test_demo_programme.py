"""STEP 3: the made-up 6th programme builds end to end offline (tests/fixtures/demo_root.py),
and a guard keeps every programme name (real and demo) out of app/ and pipeline/.

Pinned states (IU · 1–3 renders every screen with this root):
  overview, vollzeit: exception, blocked by iu_framing (the fake writer says the career role
    without "laut Studienschwerpunkt"; the real gate catching it)
  study model fernstudium: exception, top_fact_gap (no price/duration at its own scope)
  duales-studium (added by request): auto_released
  teilzeit: switched off · kompakt: waits (discovered after the first sync)
"""
import json
from pathlib import Path

import pytest

from pipeline import registry
from pipeline.build import command
from tests.fixtures import demo_root as demo
from tests.test_phase5_offline import EchoRunner
from tests.test_programme_agnostic import ROOT, find_programme_mentions, programme_terms

OV = f"{demo.SLUG}__overview"
FERN = f"{demo.SLUG}__study_model__fernstudium"
VOLL = f"{demo.SLUG}__variant__fernstudium--vollzeit"
TEIL = f"{demo.SLUG}__variant__fernstudium--teilzeit"
KOMP = f"{demo.SLUG}__variant__fernstudium--kompakt"
DUAL = f"{demo.SLUG}__study_model__duales-studium"


@pytest.fixture(scope="module")
def droot(tmp_path_factory):
    return demo.build_demo_root(tmp_path_factory.mktemp("demo") / "root")


def _entry(root, pid):
    e = registry.get(pid, root=root)
    assert e is not None, pid
    return e


# ---------- it builds, with every state a screen needs ----------

def test_the_demo_root_holds_only_the_made_up_programme(droot):
    assert [p["slug"] for p in registry.programmes(droot)] == [demo.SLUG]


def test_every_page_has_the_pinned_switch_and_status(droot):
    want = {OV: ("on", "exception"), FERN: ("on", "exception"), VOLL: ("on", "exception"),
            DUAL: ("on", "auto_released"), TEIL: ("off", None), KOMP: ("waits", None)}
    got = {e["id"]: (e["switch"]["build"], (e["build"] or {}).get("status"))
           for e in registry.pages(demo.SLUG, root=droot)}
    assert got == want


def test_the_exceptions_have_their_real_reasons(droot):
    def decision(pid):
        b = _entry(droot, pid)["build"]
        return json.loads((droot / b["report_path"]).read_text(encoding="utf-8"))["decision"]
    assert decision(FERN)["blocked_by"] == "top_fact_gap"
    assert "iu_framing" in decision(VOLL)["reason"] and "iu_framing" in decision(OV)["reason"]


def test_origins_parents_and_intake(droot):
    assert registry.programmes(droot)[0]["origin"] == "request"         # no iu.de pages
    assert all(e["origin"]["kind"] == "request" and e["origin"]["url"] is None
               for e in registry.pages(demo.SLUG, root=droot))
    assert _entry(droot, DUAL)["added_by"] == "intake" and _entry(droot, DUAL)["parent"] == OV
    assert {e["id"] for e in registry.children(FERN, root=droot)} == {VOLL, TEIL, KOMP}


def test_tree_json_and_html_exist_for_every_built_page(droot):
    tree = json.loads((droot / f"data/pages/{demo.SLUG}/tree.json").read_text(encoding="utf-8"))
    assert {p["request_id"] for p in tree["pages"]} == {OV, FERN, VOLL, TEIL, KOMP, DUAL}
    for e in registry.pages(demo.SLUG, root=droot):
        if e["build"]:
            assert (droot / e["build"]["path"]).is_file()


def test_the_variant_h1_names_its_label_and_leads_with_its_own_facts(droot):
    page = json.loads((droot / Path(_entry(droot, VOLL)["build"]["path"]).parent / "page.json")
                      .read_text(encoding="utf-8"))
    assert "Vollzeit" in page["h1"] and demo.NAME in page["h1"]
    cited = {i for sec in page["sections"] for s in sec["sentences"] for i in s["fact_ids"]}
    assert "f_p_voll" in cited and "f_p_teil" not in cited and "f_p_dual" not in cited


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
    rep = json.loads((droot / _entry(droot, OV)["build"]["report_path"]).read_text(encoding="utf-8"))
    assert "trial_month" in {g["field"] for g in rep["gaps"]}
    html = (droot / _entry(droot, OV)["build"]["path"]).read_text(encoding="utf-8")
    assert "Probemonat" not in html                # a gap is hidden, never filled in


# ---------- the one-page commands work on it ----------

def test_recheck_and_rebuild_work_on_the_demo(droot):
    out = command.recheck_page(DUAL, root=droot, lighthouse=False)
    assert out["request_id"] == DUAL and out["checks"]
    code, summary = command.rebuild_page(DUAL, EchoRunner(), root=droot)
    assert DUAL in summary and code == 0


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

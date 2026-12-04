"""Reset (the user, 2026-12-02; docs/reset_checklist.md items 4-5), written BEFORE the code.

Item 4: facts only for the one overview page, about 30-40 per programme, never hundreds.
  - no module lists and no career roles read from page sections (the module reader is gone);
  - a variant page is read only for price, duration, ECTS and trial month, and only one variant
    page per study model is fetched;
  - each field keeps at most `overview_max` live facts (config/fact_fields.yaml); the rest are
    rejected with a logged reason, never silently dropped.
Item 5: no programme name in the fact-checking config or the extractor prompts.
Fixtures only: no repo data is read.
"""
import importlib.util
import json
from pathlib import Path

import httpx
import pytest
import yaml

from pipeline.fact_decide import auto_decide
from pipeline.facts import fields_for_source, load_fields
from pipeline.fetch import fetch_all, write_snapshot
from tests.test_programme_agnostic import ROOT, find_programme_mentions, programme_terms

VARIANT_FIELDS = {"price", "duration", "ects", "trial_month"}


# ---------------- module and career-role reader removed ----------------

def test_page_section_reader_is_gone():
    assert importlib.util.find_spec("pipeline.page_sections") is None


def test_career_roles_field_and_section_rules_are_gone():
    """career_roles came back on 2026-12-04 (overview basics, approved by the user) as a
    structured field read by rule only, never by the LLM extractor; page_sections stay gone."""
    roles = next(f for f in load_fields() if f["key"] == "career_roles")
    assert roles["value_shape"] == "role" and roles["authority"] == "iu"
    cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    assert not cfg.get("page_sections")


# ---------------- variant pages: four fields only ----------------

@pytest.fixture
def sources_cfg():
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))


def test_variant_page_is_asked_only_for_price_duration_ects_trial(sources_cfg):
    meta = {"role": "variant", "programme": "x", "model": "fernstudium", "variant": "180-ects",
            "url": "https://www.iu.de/bachelor/x/fernstudium/180-ects/"}
    keys = {f["key"] for f in fields_for_source(meta, load_fields(), sources_cfg)}
    assert keys == VARIANT_FIELDS


@pytest.mark.parametrize("role", ["hub", "model"])
def test_hub_and_model_pages_still_get_every_iu_field(sources_cfg, role):
    meta = {"role": role, "programme": "x", "model": "fernstudium",
            "url": "https://www.iu.de/bachelor/x/fernstudium/"}
    keys = {f["key"] for f in fields_for_source(meta, load_fields(), sources_cfg)}
    assert VARIANT_FIELDS < keys and "contents" in keys


def test_planted_variant_fields_switched_off_gives_every_field(sources_cfg):
    """Switch-off proof: the limit comes from config, not from a hidden default."""
    cfg = {**sources_cfg, "layers": {**sources_cfg["layers"], "variant_fields": None}}
    meta = {"role": "variant", "url": "https://www.iu.de/bachelor/x/fernstudium/180-ects/"}
    keys = {f["key"] for f in fields_for_source(meta, load_fields(), cfg)}
    assert "contents" in keys


HUB = "https://www.iu.de/bachelor/x/"
MODEL = "https://www.iu.de/bachelor/x/fernstudium/"
V1 = "https://www.iu.de/bachelor/x/fernstudium/180-ects-de/"
V2 = "https://www.iu.de/bachelor/x/fernstudium/240-ects-de/"


def _crawl(tmp_path, layers):
    pages = {HUB: f'<p>a</p><a href="{MODEL}">m</a>',
             MODEL: f'<p>b</p><a href="{V1}">1</a><a href="{V2}">2</a>', V1: "<p>c</p>",
             V2: "<p>d</p>"}
    calls = []

    def handler(request):
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        calls.append(url)
        return httpx.Response(200, text=f"<html><body>{pages[url]}</body></html>") \
            if url in pages else httpx.Response(404, text="nope")

    cfg = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []},
           "layers": layers}
    m = fetch_all([{"slug": "x", "hub_url": HUB}], [], cfg, tmp_path,
                  transport=httpx.MockTransport(handler), pause_seconds=0, backoff_seconds=0)
    return m, calls


def test_one_variant_page_per_study_model(tmp_path):
    m, calls = _crawl(tmp_path, {"max_depth": 3, "variants_per_model": 1})
    assert list(m["programmes"]["x"]["variants"]["fernstudium"]) == ["180-ects-de"]
    assert V2 not in calls


def test_planted_no_variant_limit_fetches_every_variant(tmp_path):
    m, calls = _crawl(tmp_path, {"max_depth": 3})
    assert set(m["programmes"]["x"]["variants"]["fernstudium"]) == {"180-ects-de",
                                                                  "240-ects-de"}


def test_repo_config_limits_variants_to_one(sources_cfg):
    assert sources_cfg["layers"]["variants_per_model"] == 1
    assert set(sources_cfg["layers"]["variant_fields"]) == VARIANT_FIELDS


# ---------------- overview limit per field ----------------

def _doc(tmp_path, n):
    sid = write_snapshot(tmp_path, HUB, "<html><body>" + "".join(
        f"<p>Grundlagen Teil {i} im Studium</p>" for i in range(n)) + "</body></html>",
        "2026-12-02T00:00:00Z", 1, {"programme": "x", "role": "hub"}).name
    facts = [{"id": f"contents-{i}", "field": "contents", "value": f"Grundlagen Teil {i} im Studium",
              "quote": f"Grundlagen Teil {i} im Studium", "source_id": sid, "model": None,
              "status": "pending"} for i in range(n)]
    return {"facts": facts, "rejected": []}


def _decide(tmp_path, doc, fields):
    return auto_decide(doc, fields, tmp_path, "bachelor", [])


def _contents_field(limit):
    f = next(f for f in load_fields() if f["key"] == "contents")
    return [{**f, "overview_max": limit}] if limit is not None else \
        [{k: v for k, v in f.items() if k != "overview_max"}]


def test_field_keeps_at_most_overview_max_facts(tmp_path):
    doc, decisions = _decide(tmp_path, _doc(tmp_path, 9), _contents_field(4))
    live = [f for f in doc["facts"] if f["status"] == "auto_accepted"]
    assert len(live) == 4
    limited = [d for d in decisions if d["action"] == "limit"]
    assert len(limited) == 5
    assert all("at most 4" in d["reason"] for d in limited)       # the reason says why


def test_limit_keeps_the_first_facts_in_page_order(tmp_path):
    doc, _ = _decide(tmp_path, _doc(tmp_path, 6), _contents_field(2))
    live = sorted(f["id"] for f in doc["facts"] if f["status"] == "auto_accepted")
    assert live == ["contents-0", "contents-1"]


def test_planted_no_limit_keeps_every_fact(tmp_path):
    doc, decisions = _decide(tmp_path, _doc(tmp_path, 9), _contents_field(None))
    assert sum(f["status"] == "auto_accepted" for f in doc["facts"]) == 9
    assert not [d for d in decisions if d["action"] == "limit"]


def test_user_approved_fact_is_never_limited_away(tmp_path):
    doc = _doc(tmp_path, 3)
    for f in doc["facts"]:
        f.update(status="approved", decided_by="user")
    doc, _ = _decide(tmp_path, doc, _contents_field(1))
    assert all(f["status"] == "approved" for f in doc["facts"])


def test_every_list_field_has_an_overview_max():
    """Fields that can hold many values each carry a limit, so a programme stays near 30-40."""
    cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    assert list_fields_without_limit(cfg) == []


def list_fields_without_limit(cfg):
    keys = cfg["rules"]["option_list_fields"]
    assert keys
    fields = {f["key"]: f for f in cfg["fields"]}
    return [k for k in keys if k in fields and not isinstance(fields[k].get("overview_max"), int)]


def test_planted_list_field_without_limit_is_caught():
    cfg = {"rules": {"option_list_fields": ["contents"]},
           "fields": [{"key": "contents", "label": "Inhalte"}]}
    assert list_fields_without_limit(cfg) == ["contents"]


def test_user_fact_takes_a_slot_first(tmp_path):
    doc = _doc(tmp_path, 4)
    doc["facts"][3].update(status="approved", decided_by="user")
    doc, _ = _decide(tmp_path, doc, _contents_field(2))
    live = sorted(f["id"] for f in doc["facts"] if f["status"] in ("approved", "auto_accepted"))
    assert live == ["contents-0", "contents-3"]


def test_stronger_source_beats_page_order(tmp_path, monkeypatch):
    """Three facts from a weaker page come first; one from a stronger page comes last and wins."""
    import pipeline.fact_decide as fd
    doc = _doc(tmp_path, 3)                       # page order: contents-0..2 (weaker page)
    strong = write_snapshot(tmp_path, "https://www.iu.de/bachelor/x/fernstudium/",
                            "<html><body><p>Grundlagen Teil 9 im Studium</p></body></html>",
                            "2026-12-02T00:00:00Z", 1, {"programme": "x", "role": "model"}).name
    doc["facts"].append({**doc["facts"][0], "id": "contents-9", "source_id": strong,
                         "value": "Grundlagen Teil 9 im Studium",
                         "quote": "Grundlagen Teil 9 im Studium"})
    best, weak = list(fd.KIND_RANK)[0], list(fd.KIND_RANK)[1]
    monkeypatch.setattr(fd, "_kind", lambda f, d: best if f["source_id"] == strong else weak)
    doc, _ = _decide(tmp_path, doc, _contents_field(1))
    assert [f["id"] for f in doc["facts"] if f["status"] == "auto_accepted"] == ["contents-9"]


# ---------------- item 5: no programme name in fact-checking config ----------------

def test_no_programme_name_in_fact_config_or_extractor_prompts():
    files = [ROOT / "config" / n for n in ("fact_fields.yaml", "sources.yaml",
                                           "source_rules.yaml", "briefs.yaml",
                                           "iu_wide_pages.yaml")]
    files += sorted((ROOT / "prompts").glob("extractor*.md"))
    files = [f for f in files if f.exists()]
    assert files
    assert find_programme_mentions(files, programme_terms(), pattern="*") == []


def test_planted_programme_name_in_fact_config_is_caught(tmp_path):
    f = tmp_path / "sources.yaml"
    f.write_text("independent_pages:\n  - {programme: soziale-arbeit}\n", encoding="utf-8")
    assert find_programme_mentions([f], programme_terms(), pattern="*")

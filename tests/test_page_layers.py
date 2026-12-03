"""Page layers (the user, 2026-12-02), written BEFORE the code: the pipeline follows every iu.de
layer below the programme overview by rule: hub -> study model -> variant. Facts keep model AND
variant. SEA landing pages (iu-fernstudium.de) are baseline only, never a fact source.
Planted errors: tests/planted_errors/layers_*.py. Fake network: httpx.MockTransport.
Contract A-G: see the task text; names used here: sources.yaml layers / baseline_only_hosts /
baseline_pages, meta role variant|baseline, manifest programmes[slug]["variants"] and
manifest["baseline_missing"], fact["variant"] / fact["layer"], tier "baseline".
"""
import json
import runpy
from pathlib import Path

import httpx
import pytest

from pipeline import run
from pipeline.facts import (detect_conflicts, fields_for_source, load_fields, validate_fact)
from pipeline.fetch import fetch_all, tier_for, write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
HUB = "https://www.iu.de/bachelor/x/"
MODEL = "https://www.iu.de/bachelor/x/fernstudium/"
V180 = "https://www.iu.de/bachelor/x/fernstudium/180-ects-de/"
V240 = "https://www.iu.de/bachelor/x/fernstudium/240-ects-de/"
SEA = "https://iu-fernstudium.de/lp/bachelor/x/"
PROGS = [{"slug": "x", "hub_url": HUB}]


def cfg(max_depth=3, baseline=True):
    c = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["akkreditierungsrat.de"]}},
         "blocked": {"domains": []}, "brief_sources": {"scheme": "brief", "tier": 1},
         "independent_fields": {"akkreditierungsrat.de": ["accreditation"]},
         "layers": {"max_depth": max_depth}, "baseline_only_hosts": ["iu-fernstudium.de"]}
    if baseline:
        c["baseline_pages"] = [{"url_template": "https://iu-fernstudium.de/lp/bachelor/{slug}/"}]
    c["publishers"] = {"akkreditierungsrat.de": {"publisher": "Stiftung Akkreditierungsrat",
                                                 "licence": "Zitat mit Quellenangabe"}}
    return c


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def page(*links, text="Seite"):
    return "<html><body><p>%s</p>%s</body></html>" % (
        text, "".join(f'<a href="{u}">l</a>' for u in links))


def crawl(tmp_path, pages, sources=None, robots="User-agent: *\nAllow: /\n", **kw):
    """Run fetch_all over an in-memory web. Returns (manifest, [requested urls])."""
    calls = []

    def handler(request):
        url = str(request.url)
        calls.append(url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text=robots)
        if url in pages:
            return httpx.Response(200, text=pages[url])
        return httpx.Response(404, text="nope")

    m = fetch_all(PROGS, [], sources or cfg(), tmp_path,
                  transport=httpx.MockTransport(handler), pause_seconds=0, backoff_seconds=0, **kw)
    return m, [c for c in calls if not c.endswith("/robots.txt")]


def meta_of(tmp_path, sid):
    return json.loads((tmp_path / sid / "meta.json").read_text(encoding="utf-8"))


GOOD_PAGES = {HUB: page(MODEL), MODEL: page(V180, V240),
              V180: page(), V240: page(), SEA: page(text="Werbung")}


# ---------------- B: hub -> model -> variant ----------------

def test_good_variants_are_snapshotted_with_meta_and_manifest(tmp_path):
    m, calls = crawl(tmp_path, GOOD_PAGES)
    v = m["programmes"]["x"]["variants"]["fernstudium"]
    assert set(v) == {"180-ects-de", "240-ects-de"} and all(v.values())
    assert m["failures"] == []
    meta = meta_of(tmp_path, v["180-ects-de"])
    assert (meta["programme"], meta["role"], meta["model"], meta["variant"]) == (
        "x", "variant", "fernstudium", "180-ects-de")
    assert meta["url"] == V180 and meta["tier"] == 1
    assert calls.index(MODEL) < calls.index(V180)          # layer by layer


def test_max_depth_2_fetches_no_variant(tmp_path):
    m, calls = crawl(tmp_path, GOOD_PAGES, sources=cfg(max_depth=2))
    assert V180 not in calls and V240 not in calls
    assert m["programmes"]["x"]["models"]["fernstudium"]
    assert not m["programmes"]["x"].get("variants")


def test_max_depth_1_fetches_hub_only(tmp_path):
    m, calls = crawl(tmp_path, GOOD_PAGES, sources=cfg(max_depth=1))
    assert MODEL not in calls and V180 not in calls


def test_planted_fourth_layer_is_never_requested(tmp_path):
    p = planted("layers_depth_limit")
    m, calls = crawl(tmp_path, p["PAGES"], sources=cfg(baseline=False))
    assert p["VARIANT"] in calls                           # layer 3 is followed
    assert p["DEEP"] not in calls                          # layer 4 is not
    assert list(m["programmes"]["x"]["variants"]["fernstudium"]) == ["180-ects-de"]


def test_planted_other_programme_and_foreign_host_links_are_never_requested(tmp_path):
    p = planted("layers_other_programme_link")
    m, calls = crawl(tmp_path, p["PAGES"], sources=cfg(baseline=False))
    assert p["OTHER"] not in calls and p["FOREIGN"] not in calls
    assert calls.count(p["HUB"]) == 1 and calls.count(p["MODEL"]) == 1   # hub/model not re-followed
    assert list(m["programmes"]["x"]["variants"]["fernstudium"]) == ["180-ects-de"]


def test_variant_disallowed_by_robots_is_refused_not_saved(tmp_path):
    m, calls = crawl(tmp_path, GOOD_PAGES,
                     robots="User-agent: *\nDisallow: /bachelor/x/fernstudium/240-ects-de/\n")
    assert V240 not in calls
    assert any(f["url"] == V240 and "robots" in f["reason"] for f in m["failures"])
    assert m["programmes"]["x"]["variants"]["fernstudium"]["180-ects-de"]
    assert not m["programmes"]["x"]["variants"]["fernstudium"].get("240-ects-de")


# ---------------- C: baseline ----------------

def test_good_baseline_page_is_snapshotted_as_baseline(tmp_path):
    m, calls = crawl(tmp_path, GOOD_PAGES)
    assert SEA in calls
    meta = meta_of(tmp_path, "src_iu-fernstudium-de_lp_bachelor_x")
    assert (meta["baseline_for"], meta["role"], meta["tier"]) == ("x", "baseline", "baseline")
    assert m["failures"] == []


def test_tier_for_baseline_host_only_when_listed():
    assert tier_for(SEA, cfg()) == "baseline"
    unlisted = cfg()
    unlisted["baseline_only_hosts"] = []
    assert tier_for(SEA, unlisted) == "blocked"
    assert tier_for("https://iu-fernstudium.de.evil.com/lp/", cfg()) == "blocked"
    assert tier_for(HUB, cfg()) == 1


def test_baseline_404_is_logged_as_missing_not_as_failure(tmp_path):
    pages = {k: v for k, v in GOOD_PAGES.items() if k != SEA}
    m, _ = crawl(tmp_path, pages)
    assert SEA in json.dumps(m["baseline_missing"])
    assert not any(f["url"] == SEA for f in m["failures"])


def test_baseline_respects_robots(tmp_path):
    seen = []

    def handler(request):
        url = str(request.url)
        seen.append(url)
        if url == "https://iu-fernstudium.de/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /lp/\n")
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text=GOOD_PAGES.get(url, page()))

    m = fetch_all(PROGS, [], cfg(), tmp_path, transport=httpx.MockTransport(handler),
                  pause_seconds=0, backoff_seconds=0)
    assert SEA not in seen
    assert not (tmp_path / "src_iu-fernstudium-de_lp_bachelor_x").exists()


def test_no_baseline_pages_configured_means_no_request(tmp_path):
    _, calls = crawl(tmp_path, GOOD_PAGES, sources=cfg(baseline=False))
    assert not any("iu-fernstudium.de" in c for c in calls)


# ---------------- D: facts keep layer and variant ----------------

def snap(tmp_path, url, html, **meta):
    write_snapshot(tmp_path, url, html, "2026-12-02T00:00:00Z", tier_for(url, cfg()), meta)
    from pipeline.fetch import source_id
    return source_id(url)


QUOTE = "Im Fernstudium Vollzeit kostet das Studium 249 € im Monat."


@pytest.fixture
def fields():
    return load_fields()


def test_variant_fact_has_variant_layer_and_page_model(tmp_path, fields):
    sid = snap(tmp_path, V180, page(text=QUOTE), programme="x", role="variant",
               model="fernstudium", variant="180-ects-de")
    fact, probs = validate_fact({"field": "price", "value": "249 € im Monat", "quote": QUOTE,
                                 "source_id": sid}, fields, tmp_path, cfg(), "x")
    assert probs == [], probs
    assert fact["variant"] == "180-ects-de" and fact["layer"] == "variant"
    assert fact["scope"] == "fernstudium/180-ects-de"      # contract with the page builder
    assert fact["model"] == "Fernstudium"                  # from the page's model slug


def test_model_page_fact_has_no_variant(tmp_path, fields):
    sid = snap(tmp_path, MODEL, page(text=QUOTE), programme="x", role="model", model="fernstudium")
    fact, probs = validate_fact({"field": "price", "value": "249 € im Monat", "quote": QUOTE,
                                 "source_id": sid}, fields, tmp_path, cfg(), "x")
    assert probs == [], probs
    assert fact["layer"] == "study_model" and not fact.get("variant")
    assert fact["scope"] == "fernstudium"


DUR = "Das Studium dauert 36 Monate."


@pytest.mark.parametrize("role,url,extra,field,text,layer", [
    ("hub", HUB, {"programme": "x"}, "contents",                 # duration: model/variant pages
     "Das Studium vermittelt Grundlagen der Psychologie.", "programme"),
    ("iu_wide", "https://www.iu.de/pruefungen/", {}, "exam_format",
     "Die Prüfung ist eine Klausur online.", "programme"),
    ("independent", "https://akkreditierungsrat.de/a/", {"for_programme": "x"}, "accreditation",
     "Die IU Internationale Hochschule ist akkreditiert.", "programme"),
    ("brief", "brief://brief-x", {"programme": "x"}, "duration", DUR, "programme"),
])
def test_layer_comes_from_role(tmp_path, fields, role, url, extra, field, text, layer):
    from pipeline.fetch import source_id
    sid = source_id(url)
    write_snapshot(tmp_path, url, page(text=text), "2026-12-02T00:00:00Z",
                   1 if role != "independent" else 2, {"role": role, **extra})
    fact, probs = validate_fact({"field": field, "value": text, "quote": text, "source_id": sid},
                                fields, tmp_path, cfg(), "x")
    assert probs == [], probs
    assert fact["layer"] == layer and fact["scope"] == "" and not fact.get("variant")


# ---------------- E: conflicts per field + model + variant ----------------

def ids(conflicts):
    return [sorted(c["fact_ids"]) for c in conflicts]


def test_good_different_variants_are_no_conflict():
    assert detect_conflicts(planted("layers_price_180_vs_240")["DIFFERENT_VARIANTS"]) == []


def test_planted_same_variant_different_price_is_a_conflict():
    assert ids(detect_conflicts(planted("layers_price_180_vs_240")["SAME_VARIANT"])) == [["f_a", "f_c"]]


def test_model_page_fact_joins_every_variant_group():
    p = planted("layers_price_180_vs_240")
    out = detect_conflicts([*p["DIFFERENT_VARIANTS"], p["MODEL_PAGE_FACT"]])
    assert ids(out) == [["f_b", "f_m"]]                    # only the variant that differs; 180 agrees


def test_fact_without_model_joins_every_group_of_its_field():
    p = planted("layers_price_180_vs_240")
    anyone = {"id": "f_all", "field": "price", "value": "249 € im Monat", "model": None,
              "variant": None}
    assert ids(detect_conflicts([*p["DIFFERENT_VARIANTS"], anyone])) == [["f_all", "f_b"]]


# ---------------- F: baseline never proves ----------------

def test_baseline_gives_no_fields_to_extract(fields):
    assert fields_for_source({"role": "baseline", "programme": "x", "url": SEA}, fields, cfg()) == []


def test_planted_sea_fact_is_rejected_with_authority_problem(tmp_path, fields):
    p = planted("layers_sea_fact")
    assert tier_for(p["URL"], cfg()) == "baseline"         # allowed to snapshot, not to prove
    sid = snap(tmp_path, p["URL"], p["HTML"], **p["META"])
    fact, probs = validate_fact({**p["RAW"], "source_id": sid}, fields, tmp_path, cfg(), "x")
    assert fact is None and any("authority" in q for q in probs)


def test_sources_for_never_lists_a_baseline_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "SOURCES_DIR", tmp_path)
    hub = snap(tmp_path, HUB, page(), programme="x", role="hub")
    var = snap(tmp_path, V180, page(), programme="x", role="variant", model="fernstudium",
               variant="180-ects-de")
    snap(tmp_path, SEA, page(), programme="x", role="baseline")
    assert sorted(run._sources_for("x")) == sorted([hub, var])


# ---------------- code-review round (2026-12-02) ----------------

def test_plant_variant_fact_without_model_is_not_compared_across_variants():
    """PLANT: programme-scope facts from two variant pages (no model) must not conflict."""
    a = {"id": "f_v180", "field": "duration", "value": "36 Monate", "model": None,
         "variant": "180-ects-de"}
    b = {"id": "f_v240", "field": "duration", "value": "48 Monate", "model": None,
         "variant": "240-ects-de"}
    assert detect_conflicts([a, b]) == []
    c = {**b, "id": "f_v180b", "variant": "180-ects-de"}
    assert ids(detect_conflicts([a, c])) == [["f_v180", "f_v180b"]]


def test_wording_variants_carry_the_variant():
    from pipeline.facts import find_variants
    a = {"id": "f_1", "field": "duration", "value": "36 Monate", "model": "Fernstudium",
         "variant": "180-ects-de"}
    b = {**a, "id": "f_2", "value": "36 Monate Regelstudienzeit"}
    out = find_variants([a, b])
    assert out and out[0]["variant"] == "180-ects-de"


def test_plant_baseline_meta_is_not_the_programmes_own_page(tmp_path):
    """PLANT: a baseline snapshot carrying `programme` would be read as the programme's own
    page by readers that do not know the role (refresh, keywords). It uses baseline_for."""
    crawl(tmp_path, GOOD_PAGES)
    meta = meta_of(tmp_path, "src_iu-fernstudium-de_lp_bachelor_x")
    assert "programme" not in meta and meta["baseline_for"] == "x"


def test_plant_baseline_robots_block_stays_a_failure(tmp_path):
    """PLANT: only a 404 is 'baseline missing'; a robots block is a real failure."""
    def handler(request):
        url = str(request.url)
        if url == "https://iu-fernstudium.de/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /lp/\n")
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text=GOOD_PAGES.get(url, page()))
    m = fetch_all(PROGS, [], cfg(), tmp_path, transport=httpx.MockTransport(handler),
                  pause_seconds=0, backoff_seconds=0)
    assert any(f["url"] == SEA and "robots" in f["reason"] for f in m["failures"])
    assert not any(SEA in json.dumps(x) for x in m["baseline_missing"])


def test_baseline_host_does_not_count_as_fetched_independent(tmp_path):
    from pipeline.facts import independent_unfetched
    crawl(tmp_path, GOOD_PAGES)
    c = {**cfg(), "independent_fields": {"iu-fernstudium.de": ["accreditation"]}}
    assert "accreditation" in independent_unfetched("x", tmp_path, c)


# ---------------- layers list for the page builder ----------------

def test_layers_list_per_programme(tmp_path):
    """Contract with the page builder: data/sources/layers_<slug>.json = one entry per page
    layer found ({layer, scope, url, model}); the build makes one page request per entry."""
    from pipeline.facts import layers_for
    crawl(tmp_path, GOOD_PAGES)
    got = layers_for("x", tmp_path)
    assert got == [
        {"layer": "programme", "scope": "", "url": HUB, "model": None, "label": "x"},
        {"layer": "study_model", "scope": "fernstudium", "url": MODEL, "model": "Fernstudium",
         "label": "fernstudium"},
        {"layer": "variant", "scope": "fernstudium/180-ects-de", "url": V180,
         "model": "Fernstudium", "label": "180-ects-de"},
        {"layer": "variant", "scope": "fernstudium/240-ects-de", "url": V240,
         "model": "Fernstudium", "label": "240-ects-de"}]


# ---------------- readable labels (the user, 2026-12-02) ----------------

def _labels(tmp_path, pages):
    from pipeline.facts import layers_for
    crawl(tmp_path, pages, sources=cfg(baseline=False))
    return {x["scope"]: x["label"] for x in layers_for("x", tmp_path)}


def test_label_comes_from_the_pages_h1_without_degree(tmp_path):
    pages = {**GOOD_PAGES,
             V180: "<html><head><title>T</title></head><body>"
                   "<h1>Duales myStudium Bachelor Testlehre (B.A.)</h1></body></html>"}
    assert _labels(tmp_path, pages)["fernstudium/180-ects-de"] == \
        "Duales myStudium Bachelor Testlehre"


def test_plant_no_h1_falls_back_to_title_then_code(tmp_path):
    """PLANT: a page without H1 (title only) and one without both never get an empty label."""
    pages = {**GOOD_PAGES,
             V180: "<html><head><title>IU Fernstudium | Bachelor Testlehre</title></head>"
                   "<body><p>x</p></body></html>",
             V240: "<html><body><p>x</p></body></html>"}
    got = _labels(tmp_path, pages)
    assert got["fernstudium/180-ects-de"] == "IU Fernstudium | Bachelor Testlehre"
    assert got["fernstudium/240-ects-de"] == "240-ects-de"


def test_plant_label_is_never_hand_written_per_programme():
    """PLANT: no programme-specific label text in code or config."""
    text = (Path(__file__).resolve().parent.parent / "pipeline" / "facts.py").read_text(
        encoding="utf-8")
    assert "Duales myStudium Bachelor" not in text and "label_map" not in text

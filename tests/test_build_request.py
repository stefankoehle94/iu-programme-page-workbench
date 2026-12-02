"""One page per layer from a page request (the user 2026-12-02): adapt(), render tracking ids,
build(slug, runner, request=...). Tests first: the code (pipeline/build/request.adapt, render
meta attributes, command.build(request=...)) is not written yet. Offline, fake runners only.

Assumptions: the tmp programme's facts carry "scope" (slash path of URL slugs, "" = programme-wide)
and "model"; the Fernstudium layer is scope "fernstudium", model "Fernstudium".
"""
import copy
import importlib
import json
import re
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

from pipeline.build.command import build
from pipeline.build.inputs import load_build_config
from pipeline.build.render import render
from pipeline.build.request import (blueprint, facts_for_scope, load_page_types, make_request,
                                    next_step, output_dir, request_id, requests_for)
from tests.planted_errors.build import fixtures as fx
from tests.test_phase5_offline import FAKE, EchoRunner, make_root

ROOT = Path(__file__).resolve().parent.parent


def plant(name):
    return importlib.import_module(f"tests.planted_errors.build_request.{name}")


def adapt(*a, **kw):
    """Imported late so a missing function fails each test, not the whole file's collection."""
    from pipeline.build.request import adapt as _adapt
    return _adapt(*a, **kw)


# ---------- a made-up programme in a tmp root ----------

SLUG = "testwissenschaft"
PROG = {"slug": SLUG, "name": "Testwissenschaft", "degree": "B.A.",
        "hub_url": "https://www.iu.de/bachelor/testwissenschaft/"}
SRC = "src_iu-de_bachelor_testwissenschaft"
FERN, DUAL = "Fernstudium", "Duales Studium"


def _fact(fid, field, value, quote, model=None, scope="", **extra):
    return {"id": fid, "field": field, "value": value, "quote": quote, "source_id": SRC,
            "model": model, "scope": scope, "status": "auto_accepted", "tier": 1, "risk": "high",
            "authority": "iu", "programme": SLUG, **extra}


def fact_doc():
    return {"programme": SLUG, "facts": [
        _fact("f_deg", "degree", "Bachelor of Arts (B.A.)",
              "Du schließt mit dem Bachelor of Arts (B.A.) ab."),
        _fact("f_recog", "state_recognition", "staatlich anerkannt",
              "Der Abschluss ist staatlich anerkannt."),
        _fact("f_abitur", "admission_abitur", "Abitur oder Fachabitur",
              "Zugang mit Abitur oder Fachabitur."),
        _fact("f_price_fern", "price", "359 €", "Regulär kostet das Fernstudium 359 € im Monat.",
              FERN, "fernstudium", evidence={"price_kind": "regular", "markup": "<s>359 €</s>"}),
        _fact("f_dur_fern", "duration", "36 Monate", "Das Fernstudium dauert 36 Monate.",
              FERN, "fernstudium"),
        _fact("f_price_dual", "price", "699 €", "Im Dualen Studium zahlst Du 699 € im Monat.",
              DUAL, "duales-studium", evidence={"price_kind": "regular", "markup": "<s>699 €</s>"}),
        _fact("f_dur_dual", "duration", "48 Monate", "Das Duale Studium dauert 48 Monate.",
              DUAL, "duales-studium"),
    ], "gaps": [], "rejected": []}


@pytest.fixture
def root(tmp_path):
    r = make_root(tmp_path, [], extra_programme=PROG)
    (r / f"data/facts/{SLUG}.json").write_text(json.dumps(fact_doc()), encoding="utf-8")
    (r / "data/sources" / SRC).mkdir(parents=True)
    (r / "data/sources" / SRC / "meta.json").write_text(json.dumps(
        {"id": SRC, "url": PROG["hub_url"], "tier": 1, "fetched_at": "2026-12-02T00:00:00Z"}),
        encoding="utf-8")
    return r


def study_model_request(model=FERN, scope="fernstudium"):
    req = make_request(SLUG, "study_model", scope=scope)
    req["model"] = model
    return req


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def final_gates(report):
    n = report.get("passed_round") or report.get("kept_round") or len(report["rounds"])
    return {g["name"]: g["status"] for g in report["rounds"][n - 1]["gates"]}


# ---------- 1. adapt() ----------

@pytest.fixture(scope="module")
def cfg0():
    return load_build_config()


@pytest.fixture(scope="module")
def pt0():
    return load_page_types()


def test_adapt_overview_default_keeps_todays_config_and_all_facts(cfg0, pt0):
    doc = fact_doc()
    req = make_request(SLUG, "overview")
    cfg, new_doc, meta = adapt(req, cfg0, doc, pt0)
    assert cfg == cfg0                                   # incl. cta: same label and href
    assert new_doc["facts"] == doc["facts"]
    assert new_doc["programme"] == doc["programme"]


def test_adapt_meta_has_the_six_keys(cfg0, pt0):
    req = study_model_request()
    _, _, meta = adapt(req, cfg0, fact_doc(), pt0)
    assert meta == {"page_type": "study_model", "shape": "layered", "scope": "fernstudium",
                    "model": FERN, "request_id": request_id(req),
                    "next_step": next_step(req, pt0)["key"]}


def test_adapt_overview_meta_has_no_model_and_the_brochure_step(cfg0, pt0):
    _, _, meta = adapt(make_request(SLUG, "overview"), cfg0, fact_doc(), pt0)
    assert meta["model"] in (None, "") and meta["next_step"] == "brochure"
    assert meta["scope"] == "" and meta["page_type"] == "overview"


def test_adapt_sets_blueprint_and_cta_from_the_request(cfg0, pt0):
    req = make_request(SLUG, "study_model", scope="fernstudium", journey_stage="comparing")
    req["model"] = FERN
    cfg, _, meta = adapt(req, cfg0, fact_doc(), pt0)
    assert cfg["sections"] == blueprint(req, pt0, cfg0)
    step = next_step(req, pt0)
    assert cfg["cta"] == {"label": step["label"], "href": step["href"]}
    assert meta["next_step"] == "advisor"
    assert cfg["cta"] != cfg0["cta"]


def test_adapt_filters_facts_to_the_layer_scope(cfg0, pt0):
    p = plant("adapt_leaks_sibling_scope")
    doc = {"programme": SLUG, "facts": copy.deepcopy(p.FACTS), "gaps": ["kept"]}
    req = study_model_request()
    # with variant pages switched ON, a variant's fact lives on its own page, not here
    pt_variants = {**copy.deepcopy(pt0), "layer_pages": ["study_model", "variant"]}
    _, new_doc, _ = adapt(req, cfg0, doc, pt_variants)
    ids = [f["id"] for f in new_doc["facts"]]
    assert ids == [f["id"] for f in facts_for_scope(p.FACTS, "fernstudium", FERN)]
    assert p.DUAL not in ids and p.VARIANT not in ids and {"f_general", p.FERN} <= set(ids)
    assert new_doc["gaps"] == ["kept"]                   # other keys kept
    # with variant pages switched OFF ("study models only"), variants show on this page
    pt_sm = {**copy.deepcopy(pt0), "layer_pages": ["study_model"]}
    _, real_doc, _ = adapt(req, cfg0, doc, pt_sm)
    real_ids = [f["id"] for f in real_doc["facts"]]
    assert p.VARIANT in real_ids and p.DUAL not in real_ids


def test_adapt_never_mutates_its_inputs(cfg0, pt0):
    doc, req = fact_doc(), study_model_request()
    before = copy.deepcopy((cfg0, pt0, doc, req))
    cfg, new_doc, _ = adapt(req, cfg0, doc, pt0)
    cfg["sections"].append({"key": "x"})
    cfg["cta"]["label"] = "changed"
    new_doc["facts"].clear()
    assert (cfg0, pt0, doc, req) == before


def test_adapt_page_type_h1_templates_replace_the_build_ones(cfg0):
    pt = copy.deepcopy(load_page_types())
    pt["page_types"]["study_model"].update(
        h1="{name} {model} studieren", h1_with_degree="{name} ({degree}) {model} studieren")
    cfg, _, _ = adapt(study_model_request(), cfg0, fact_doc(), pt)
    assert cfg["h1"] == "{name} {model} studieren"
    assert cfg["h1_with_degree"] == "{name} ({degree}) {model} studieren"
    assert cfg["h1_short"] == cfg0["h1_short"]           # not given: build.yaml's stays
    assert cfg["h1_short_no_degree"] == cfg0["h1_short_no_degree"]


def test_adapt_short_h1_templates_are_replaced_too(cfg0):
    pt = copy.deepcopy(load_page_types())
    pt["page_types"]["study_model"].update(h1_short="{short} {model}: {name} ({degree})",
                                           h1_short_no_degree="{short} {model}: {name}")
    cfg, _, _ = adapt(study_model_request(), cfg0, fact_doc(), pt)
    assert cfg["h1_short"] == "{short} {model}: {name} ({degree})"
    assert cfg["h1_short_no_degree"] == "{short} {model}: {name}"


def test_adapt_overview_without_h1_in_page_types_keeps_build_h1(cfg0, pt0):
    cfg, _, _ = adapt(make_request(SLUG, "overview"), cfg0, fact_doc(), pt0)
    assert cfg["h1"] == cfg0["h1"] and cfg["h1_with_degree"] == cfg0["h1_with_degree"]


# ---------- 2. the real config/page_types.yaml ----------

@pytest.mark.parametrize("page_type", ["study_model", "variant"])
@pytest.mark.parametrize("key", ["h1", "h1_with_degree"])
def test_real_page_types_layers_define_an_h1_with_name_studieren_and_model(page_type, key):
    pt = yaml.safe_load((ROOT / "config/page_types.yaml").read_text(encoding="utf-8"))
    tpl = pt["page_types"][page_type].get(key)
    assert tpl, f"{page_type} has no {key}"
    # a variant names its own label (tests/test_variant_pages.py, 2026-12-02); a study model its model
    assert "{name}" in tpl and "studieren" in tpl and ("{label}" if page_type == "variant" else "{model}") in tpl


# ---------- 3. render(): tracking ids ----------

def page_with_meta(next_step="brochure", shape="layered", page_type="study_model"):
    page = fx.good_page()
    page["meta"] = {"page_type": page_type, "shape": shape, "scope": "fernstudium",
                    "model": FERN, "request_id": f"x__{page_type}__fernstudium",
                    "next_step": next_step}
    return page


def html_of(page):
    return render(page, build_cfg=fx.build_cfg())


def test_render_meta_sets_page_attributes_on_main():
    page = page_with_meta()
    main = BeautifulSoup(html_of(page), "html.parser").find("main")
    assert main["data-page-type"] == "study_model" and main["data-shape"] == "layered"
    assert main["data-request-id"] == page["meta"]["request_id"]


def test_render_every_section_gets_a_block_id_equal_to_its_key():
    soup = BeautifulSoup(html_of(page_with_meta()), "html.parser")
    secs = soup.select("[data-section]")
    assert len(secs) >= 3
    assert all(s["data-block-id"] == s["data-section"] for s in secs)


def test_render_primary_cta_carries_the_next_step_id():
    soup = BeautifulSoup(html_of(page_with_meta()), "html.parser")
    prim = soup.select('[data-cta="primary"]')
    assert len(prim) == 1 and prim[0]["data-cta-id"] == "brochure"


def test_render_cta_id_follows_the_meta_next_step():
    soup = BeautifulSoup(html_of(page_with_meta(next_step=plant("cta_id_hardcoded").NEXT_STEP)),
                         "html.parser")
    assert soup.select_one('[data-cta="primary"]')["data-cta-id"] == "advisor"
    assert not soup.select('[data-cta="secondary"][data-cta-id="brochure"]')


def test_render_dynamic_shape_is_marked_dynamic():
    soup = BeautifulSoup(html_of(page_with_meta(shape="dynamic", page_type="overview")), "html.parser")
    assert soup.find("main")["data-shape"] == "dynamic"


def test_render_without_meta_has_none_of_the_tracking_attributes():
    html = html_of(fx.good_page())
    for attr in ("data-page-type", "data-shape", "data-request-id", "data-block-id", "data-cta-id"):
        assert attr not in html


def test_render_without_meta_is_todays_html_and_meta_only_adds_attributes():
    plain, tracked = html_of(fx.good_page()), html_of(page_with_meta())
    stripped = re.sub(r' data-(page-type|shape|request-id|block-id|cta-id)="[^"]*"', "", tracked)
    assert stripped == plain


# ---------- 4. build(): request=None ----------

def test_build_without_request_writes_todays_files_and_the_default_request(root):
    code, summary = build(SLUG, EchoRunner(), root=root)
    out = root / "data/pages" / SLUG
    assert code in (0, 1), summary
    for name in ("default.html", "page.json", "report.json", "rationale.json", "rationale.md"):
        assert (out / name).exists(), name
    assert read(out / "report.json")["request"] == make_request(SLUG, "overview")
    assert "meta" not in read(out / "page.json")
    assert not (out / "dynamic").exists()


# ---------- 5. build(): with a request ----------

def test_study_model_build_writes_to_its_output_dir_with_meta_and_request(root):
    req = study_model_request()
    code, summary = build(SLUG, EchoRunner(), root=root, request=req)
    out = output_dir(req, root)
    assert code in (0, 1), summary
    assert out != root / "data/pages" / SLUG
    for name in ("default.html", "page.json", "report.json", "rationale.json", "rationale.md"):
        assert (out / name).exists(), name
    page, report = read(out / "page.json"), read(out / "report.json")
    meta = page["meta"]
    assert meta["page_type"] == "study_model" and meta["model"] == FERN
    assert meta["request_id"] == request_id(req) and meta["scope"] == "fernstudium"
    assert report["request"] == req and report["meta"] == meta
    assert report["request"]["model"] == FERN


def test_study_model_html_carries_the_tracking_ids(root):
    req = study_model_request()
    build(SLUG, EchoRunner(), root=root, request=req)
    soup = BeautifulSoup((output_dir(req, root) / "default.html").read_text(encoding="utf-8"),
                         "html.parser")
    main = soup.find("main")
    assert main["data-page-type"] == "study_model" and main["data-shape"] == "layered"
    assert main["data-request-id"] == request_id(req)
    assert soup.select_one('[data-cta="primary"]')["data-cta-id"] == "brochure"
    assert all(s["data-block-id"] == s["data-section"] for s in soup.select("[data-section]"))


def test_study_model_h1_names_the_model_and_keeps_programme_studieren(root):
    req = study_model_request()
    build(SLUG, EchoRunner(), root=root, request=req)
    h1 = read(output_dir(req, root) / "page.json")["h1"]
    assert "Testwissenschaft" in h1 and "studieren" in h1 and FERN in h1


def test_study_model_page_follows_its_blueprint(root, pt0):
    req = study_model_request()
    build(SLUG, EchoRunner(), root=root, request=req)
    keys = [s["key"] for s in read(output_dir(req, root) / "page.json")["sections"]]
    want = pt0["page_types"]["study_model"]["sections"]
    assert keys == [k for k in want if k in keys] and "career" not in keys and "faq" not in keys


def test_study_model_build_leaves_the_overview_files_untouched(root):
    build(SLUG, EchoRunner(), root=root)
    out = root / "data/pages" / SLUG
    before = {n: (out / n).read_bytes() for n in ("default.html", "page.json", "report.json")}
    build(SLUG, EchoRunner(), root=root, request=study_model_request())
    assert {n: (out / n).read_bytes() for n in before} == before


def test_planted_study_model_build_must_not_overwrite_the_overview(root):
    files = plant("study_model_overwrites_overview").OVERVIEW_FILES
    out = root / "data/pages" / SLUG
    out.mkdir(parents=True)
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8")
    build(SLUG, EchoRunner(), root=root, request=study_model_request())
    for name, text in files.items():
        assert (out / name).read_text(encoding="utf-8") == text, name


def test_same_gates_for_a_study_model_page_as_for_the_overview(root):
    build(SLUG, EchoRunner(), root=root)
    ov = read(root / "data/pages" / SLUG / "report.json")
    req = study_model_request()
    build(SLUG, EchoRunner(), root=root, request=req)
    sm = read(output_dir(req, root) / "report.json")
    assert ov["rounds"] and sm["rounds"]
    assert set(final_gates(sm)) == set(final_gates(ov))
    assert [g["name"] for g in sm["rounds"][0]["gates"]] == [g["name"] for g in ov["rounds"][0]["gates"]]


# ---------- 6. scope: no sibling-model facts ----------

def cited_ids(page):
    ids = [e["fact_id"] for e in page.get("fact_box") or []] + list(page.get("h1_fact_ids") or [])
    for sec in page.get("sections") or []:
        ids += [i for s in sec.get("sentences") or [] for i in s.get("fact_ids") or []]
        ids += [r["fact_id"] for r in sec.get("table") or []]
    return set(ids)


class Recording(EchoRunner):
    def __init__(self):
        super().__init__()
        self.writer_payloads = []

    def __call__(self, *, system, user, schema, model):
        if model == FAKE["writer"]:
            self.writer_payloads.append(user)
        return super().__call__(system=system, user=user, schema=schema, model=model)


def test_a_fernstudium_page_never_cites_a_duales_studium_fact(root):
    req = study_model_request()
    runner = Recording()
    build(SLUG, runner, root=root, request=req)
    page = read(output_dir(req, root) / "page.json")
    ids = cited_ids(page)
    assert "f_price_fern" in ids                         # the layer's own facts are used
    assert not ids & {"f_price_dual", "f_dur_dual"}
    assert all(m in (None, FERN) for m in (e.get("model") for e in page.get("fact_box") or []))
    assert runner.writer_payloads
    for payload in runner.writer_payloads:
        assert "f_price_dual" not in payload and "f_dur_dual" not in payload


def test_the_overview_still_offers_every_study_models_facts(root):
    runner = Recording()
    build(SLUG, runner, root=root)
    assert "f_price_dual" in runner.writer_payloads[0] and "f_price_fern" in runner.writer_payloads[0]


class CitesSibling(Recording):
    """The planted writer: its first fact sentence cites the sibling model's fact."""

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if model != FAKE["writer"]:
            return out
        bad = plant("sibling_model_fact_cited").SIBLING_FACT_ID
        for sec in out["sections"]:
            for s in sec["sentences"]:
                if s["type"] == "fact":
                    s["fact_ids"] = [bad]
                    s["text"] = "Im Dualen Studium zahlst Du 699 € im Monat."
                    self.out = json.loads(json.dumps(out))
                    return out
        raise AssertionError("no fact sentence to plant into")


def test_planted_sibling_fact_citation_is_stopped(root):
    bad = plant("sibling_model_fact_cited").SIBLING_FACT_ID
    req = study_model_request()
    runner = CitesSibling()
    build(SLUG, runner, root=root, request=req)
    assert all(bad not in p for p in runner.writer_payloads)       # never offered
    out = output_dir(req, root)
    report = read(out / "report.json")
    first = {g["name"]: g["status"] for g in report["rounds"][0]["gates"]}
    assert first["facts_allowed"] != "pass" or first["claims_cited"] != "pass"
    # Builder call (2026-12-02): the saved page stays exactly what the gates checked (no text
    # removed after the check). So the guarantee is: never released, and the kept round fails.
    assert report["status"] == "exception"
    if (out / "page.json").exists() and bad in cited_ids(read(out / "page.json")):
        n = report.get("passed_round") or report.get("kept_round") or len(report["rounds"])
        kept = {g["name"]: g["status"] for g in report["rounds"][n - 1]["gates"]}
        assert kept["facts_allowed"] != "pass"


# ---------- 7. the dynamic shape ----------

def test_dynamic_request_writes_to_the_dynamic_dir_marked_dynamic(root):
    req = requests_for(SLUG, None, shape=plant("dynamic_page_in_layered_place").SHAPE)[0]
    code, summary = build(SLUG, EchoRunner(), root=root, request=req)
    base = root / "data/pages" / SLUG
    assert code in (0, 1), summary
    assert output_dir(req, root) == base / "dynamic"
    for name in ("default.html", "page.json", "report.json"):
        assert (base / "dynamic" / name).exists(), name
    assert not (base / "default.html").exists()          # nothing in the layered overview's place
    main = BeautifulSoup((base / "dynamic/default.html").read_text(encoding="utf-8"),
                         "html.parser").find("main")
    assert main["data-shape"] == "dynamic" and main["data-page-type"] == "overview"
    assert main["data-request-id"] == request_id(req)
    assert read(base / "dynamic/report.json")["request"]["shape"] == "dynamic"


def test_dynamic_and_layered_pages_use_the_same_gates(root):
    build(SLUG, EchoRunner(), root=root)
    dyn = requests_for(SLUG, None, shape="dynamic")[0]
    build(SLUG, EchoRunner(), root=root, request=dyn)
    a = read(root / "data/pages" / SLUG / "report.json")
    b = read(root / "data/pages" / SLUG / "dynamic/report.json")
    assert set(final_gates(a)) == set(final_gates(b))

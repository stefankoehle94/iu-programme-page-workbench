"""Code-review findings on layer pages (pipeline/build/request.py, command.py, loop.py, render.py),
tests first. Seven pinned contracts: model required on layer pages, model_gaps scoped,
decision log per page, scope safety, dynamic shape, request-file shape, tracking ids.
Offline. Plants: tests/planted_errors/build_request_review/*.py ("# PLANTS: ... Must ...").
"""
import copy
import importlib
import json

import pytest
import yaml

from pipeline.build import command, render
from pipeline.build.command import build
from pipeline.build.loop import build_page
from pipeline.build.request import (REQUEST_INPUTS, facts_for_scope, load_page_types, load_request,
                                    make_request, request_id, validate)
from pipeline.decisions import load_decisions
from tests.planted_errors.build import fixtures as fx
from tests.test_build_accepted_gaps import exc, gap_doc, resolve, writer_without_recog
from tests.test_build_loop import FakeRunner, M
from tests.test_build_request import (DUAL, FERN, PROG, SLUG, adapt, cfg0, fact_doc, output_dir,  # noqa: F401
                                      pt0, read, root, study_model_request)
from tests.test_phase5_offline import EchoRunner

PT = load_page_types()
PROGRAMMES = [{"slug": SLUG, "name": "Testwissenschaft", "degree": "B.A."}]


def plant(name):
    return importlib.import_module(f"tests.planted_errors.build_request_review.{name}")


def errors(req, build_cfg=None):
    return validate(req, PT, PROGRAMMES, build_cfg) if build_cfg else validate(req, PT, PROGRAMMES)


def layer_req(page_type="study_model", scope=None, model=FERN):
    scope = scope or ("fernstudium" if page_type == "study_model" else "fernstudium/180-ects-de")
    req = make_request(SLUG, page_type, scope=scope, page_types=PT)
    if model is not None:
        req["model"] = model
    return req


# ---------- 1. a layer page needs its model ----------

@pytest.mark.parametrize("page_type", ["study_model", "variant"])
def test_layer_request_with_a_model_is_valid(page_type):
    assert errors(layer_req(page_type)) == []


def test_overview_needs_no_model():
    assert errors(make_request(SLUG, "overview", page_types=PT)) == []


@pytest.mark.parametrize("page_type", ["study_model", "variant"])
@pytest.mark.parametrize("case,bad", plant("layer_page_without_model").BAD_MODELS)
def test_planted_layer_request_without_a_usable_model_is_invalid(page_type, case, bad):
    req = layer_req(page_type, model=None)
    if case != "missing":
        req["model"] = bad
    assert any("model" in e for e in errors(req)), (case, errors(req))


def test_planted_page_wildcard_for_a_layer_scope_raises():
    p = plant("wildcard_page_model")
    with pytest.raises(ValueError):
        facts_for_scope(p.FACTS, p.SCOPE, p.MODEL)


def test_overview_scope_without_model_still_returns_every_fact():
    facts = [{"id": "a"}, {"id": "b", "model": FERN, "scope": "fernstudium"}]
    assert [f["id"] for f in facts_for_scope(facts, "", None)] == ["a", "b"]


def test_a_fact_without_model_stays_a_wildcard_on_a_layer_page():
    facts = [{"id": "w", "model": None, "scope": ""}, {"id": "n", "scope": "fernstudium"},
             {"id": "f", "model": FERN, "scope": "fernstudium"},
             {"id": "d", "model": DUAL, "scope": ""},
             # changed 2026-12-02 (variant pages fix): the scope decides, the model filter only
             # applies to programme-wide facts; a scoped fact of a time model stays
             {"id": "t", "model": "Fernstudium Vollzeit", "scope": "fernstudium"}]
    assert [f["id"] for f in facts_for_scope(facts, "fernstudium", FERN)] == ["w", "n", "f", "t"]


# ---------- 2. model_gaps follow the page's model ----------

def doc_with_gaps():
    doc = fact_doc()
    doc["model_gaps"] = copy.deepcopy(plant("model_gaps_sibling_leak").MODEL_GAPS)
    return doc


def test_adapt_filters_model_gaps_for_a_layer_page(cfg0, pt0):
    p = plant("model_gaps_sibling_leak")
    doc = doc_with_gaps()
    _, new_doc, _ = adapt(study_model_request(), cfg0, doc, pt0)
    assert p.SIBLING not in new_doc["model_gaps"]
    assert new_doc["model_gaps"] == [g for g in p.MODEL_GAPS if g.get("model") in (None, FERN)]
    assert {"field": "ects"} in new_doc["model_gaps"]           # entry without model kept
    assert doc["model_gaps"] == p.MODEL_GAPS                      # input untouched


def test_adapt_overview_keeps_every_model_gap(cfg0, pt0):
    _, new_doc, _ = adapt(make_request(SLUG, "overview", page_types=pt0), cfg0, doc_with_gaps(), pt0)
    assert new_doc["model_gaps"] == plant("model_gaps_sibling_leak").MODEL_GAPS


def test_adapt_layer_page_without_model_gaps_key_adds_none(cfg0, pt0):
    _, new_doc, _ = adapt(study_model_request(), cfg0, fact_doc(), pt0)
    assert not new_doc.get("model_gaps")


def test_planted_rationale_input_is_the_adapted_doc(root, monkeypatch):
    p = plant("rationale_gets_unadapted_doc")
    doc = fact_doc()
    doc["model_gaps"] = copy.deepcopy(p.MODEL_GAPS)
    (root / f"data/facts/{SLUG}.json").write_text(json.dumps(doc), encoding="utf-8")
    seen = []
    real = command.build_rationale

    def spy(slug, report, page, fact_doc_, *a, **kw):
        seen.append(copy.deepcopy(fact_doc_))
        return real(slug, report, page, fact_doc_, *a, **kw)
    monkeypatch.setattr(command, "build_rationale", spy)
    req = study_model_request()
    build(SLUG, EchoRunner(), root=root, request=req)
    assert len(seen) == 1
    ids = {f["id"] for f in seen[0]["facts"]}
    assert not ids & p.SIBLING_FACT_IDS and "f_price_fern" in ids
    assert seen[0]["model_gaps"] == [g for g in p.MODEL_GAPS if g["model"] == FERN]
    text = (output_dir(req, root) / "rationale.json").read_text(encoding="utf-8")
    assert not any(v in text for v in p.SIBLING_VALUES)


def test_overview_rationale_still_gets_every_fact(root, monkeypatch):
    seen = []
    real = command.build_rationale
    monkeypatch.setattr(command, "build_rationale",
                        lambda slug, report, page, d, *a, **kw: (seen.append(d), real(slug, report, page, d, *a, **kw))[1])
    build(SLUG, EchoRunner(), root=root)
    assert {"f_price_fern", "f_price_dual"} <= {f["id"] for f in seen[0]["facts"]}


# ---------- 3a. the decision log names the page ----------

def fake_build_page(diagnosis):
    def _fake(programme, fact_doc_, runner, **kw):
        rnd = {"round": 1, "diagnosis": diagnosis, "failed": ["x"], "gates": [],
               "score": {"total": 50}}
        report = {"programme": programme["slug"], "models": {}, "gaps": [], "usable_facts": 1,
                  "rounds": [rnd], "decision": {"status": "exception", "reason": "fake",
                                                "top_fact_gaps": [], "not_run": [], "note": "",
                                                "blocked_by": "gates", "diagnosis": diagnosis},
                  "reason": "fake", "accepted_gaps": []}
        return {"status": "exception", "page": None, "html": None, "report": report}
    return _fake


def diagnoses(root):
    return [d for d in load_decisions(root / "data" / "decisions", SLUG) if d["action"] == "diagnose"]


def test_diagnosis_evidence_names_the_overview_request_id(root, monkeypatch):
    monkeypatch.setattr(command, "build_page", fake_build_page(plant("diagnosis_deduped_across_pages").DIAGNOSIS))
    build(SLUG, EchoRunner(), root=root)
    (d,) = diagnoses(root)
    assert d["evidence"]["request_id"] == request_id(make_request(SLUG, "overview", page_types=PT))
    assert d["evidence"]["items"]                                 # existing evidence kept


def test_planted_same_diagnosis_on_another_page_is_still_logged(root, monkeypatch):
    monkeypatch.setattr(command, "build_page", fake_build_page(plant("diagnosis_deduped_across_pages").DIAGNOSIS))
    req = study_model_request()
    build(SLUG, EchoRunner(), root=root)
    build(SLUG, EchoRunner(), root=root, request=req)
    ids = [d["evidence"]["request_id"] for d in diagnoses(root)]
    assert ids == [request_id(make_request(SLUG, "overview", page_types=PT)), request_id(req)]


def test_same_diagnosis_on_the_same_page_is_logged_once(root, monkeypatch):
    monkeypatch.setattr(command, "build_page", fake_build_page(plant("diagnosis_deduped_across_pages").DIAGNOSIS))
    req = study_model_request()
    for _ in range(2):
        build(SLUG, EchoRunner(), root=root, request=req)
    assert len(diagnoses(root)) == 1


def test_a_changed_diagnosis_on_the_same_page_is_logged_again(root, monkeypatch):
    req = study_model_request()
    for cause in ("first cause", "second cause"):
        monkeypatch.setattr(command, "build_page",
                            fake_build_page([{"name": "n", "cause": cause}]))
        build(SLUG, EchoRunner(), root=root, request=req)
    assert len(diagnoses(root)) == 2


# ---------- 3b. an accepted gap counts for its own model only ----------

def model_exc(model=None, **kw):
    e = exc(**kw)
    if model is not None:
        e["evidence"] = {**e["evidence"], "model": model}
    return e


def run_page(tmp_path, decisions, model=None):
    cfg = fx.build_cfg()
    if model is not None:
        cfg["page_meta"] = {"page_type": "study_model", "shape": "layered", "scope": "fernstudium",
                            "model": model, "request_id": "x", "next_step": "brochure"}
    return build_page(fx.PROGRAMME, gap_doc(), FakeRunner(writer_outputs=[writer_without_recog()]),
                      settings=fx.settings(), build_cfg=cfg, models=M,
                      source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                      keyword_map=fx.keyword_map_primary(), decisions=decisions)


def test_planted_accept_for_another_model_does_not_release_a_layer_page(tmp_path):
    p = plant("accept_for_other_model")
    r = run_page(tmp_path, [model_exc(p.EVIDENCE_MODEL), resolve()], model=p.PAGE_MODEL)
    assert r["status"] == "exception" and r["report"]["accepted_gaps"] == []


def test_accept_for_the_pages_own_model_releases_it(tmp_path):
    r = run_page(tmp_path, [model_exc(FERN), resolve()], model=FERN)
    assert r["status"] == "auto_released", r["report"]["decision"]
    assert [a["field"] for a in r["report"]["accepted_gaps"]] == ["state_recognition"]


def test_programme_wide_accept_releases_a_layer_page(tmp_path):
    r = run_page(tmp_path, [exc(), resolve()], model=FERN)
    assert r["status"] == "auto_released", r["report"]["decision"]


def test_overview_keeps_todays_behaviour_whatever_the_evidence_model(tmp_path):
    r = run_page(tmp_path, [model_exc(DUAL), resolve()])
    assert r["status"] == "auto_released", r["report"]["decision"]


# ---------- 4. scope safety ----------

@pytest.mark.parametrize("page_type,scope", plant("scope_traversal").CASES)
def test_planted_unsafe_scope_is_rejected(page_type, scope):
    req = layer_req(page_type, scope=scope)
    assert any("scope" in e for e in errors(req)), (scope, errors(req))


@pytest.mark.parametrize("page_type,scope", [("study_model", "fernstudium"),
                                             ("study_model", "duales-studium"),
                                             ("study_model", "a1-b2"),
                                             ("variant", "fernstudium/180-ects-de")])
def test_safe_scopes_are_valid(page_type, scope):
    assert errors(layer_req(page_type, scope=scope)) == []


# ---------- 5. dynamic is one overview page ----------

@pytest.mark.parametrize("page_type,scope", plant("dynamic_not_overview").CASES)
def test_planted_dynamic_request_that_is_not_the_overview_is_invalid(page_type, scope):
    req = layer_req(page_type, scope=scope or "x") if page_type in ("study_model", "variant") \
        else make_request(SLUG, page_type, scope=scope, page_types=PT)
    req["shape"] = "dynamic"
    assert any("shape" in e for e in errors(req)), (page_type, scope, errors(req))


def test_dynamic_overview_at_scope_empty_is_valid():
    assert errors(make_request(SLUG, "overview", page_types=PT, shape="dynamic")) == []


# ---------- 6. request files ----------

def write_req(tmp_path, text):
    p = tmp_path / "req.yaml"
    p.write_text(text, encoding="utf-8")
    return p


@pytest.mark.parametrize("name", list(plant("request_file_not_mapping").CONTENTS))
def test_planted_request_file_without_a_mapping_root_raises_value_error(tmp_path, name):
    path = write_req(tmp_path, plant("request_file_not_mapping").CONTENTS[name])
    with pytest.raises(ValueError):
        load_request(path, PT, PROGRAMMES)


def test_a_valid_study_model_request_file_loads_with_its_model(tmp_path):
    path = write_req(tmp_path, yaml.safe_dump({"programme": SLUG, "page_type": "study_model",
                                               "scope": "fernstudium", "model": FERN}))
    req = load_request(path, PT, PROGRAMMES)
    assert req["model"] == FERN and req["scope"] == "fernstudium"


def test_a_layer_request_file_without_model_is_rejected(tmp_path):
    path = write_req(tmp_path, yaml.safe_dump({"programme": SLUG, "page_type": "study_model",
                                               "scope": "fernstudium"}))
    with pytest.raises(ValueError, match="model"):
        load_request(path, PT, PROGRAMMES)


@pytest.mark.parametrize("key", list(plant("request_unknown_key").KEYS))
def test_planted_unknown_key_is_a_validation_error_naming_it(tmp_path, key):
    val = plant("request_unknown_key").KEYS[key]
    req = make_request(SLUG, "overview", page_types=PT)
    req[key] = val
    assert any(key in e for e in errors(req)), errors(req)
    path = write_req(tmp_path, yaml.safe_dump({"programme": SLUG, "page_type": "overview",
                                               "scope": "", key: val}))
    with pytest.raises(ValueError, match=key):
        load_request(path, PT, PROGRAMMES)


def test_every_request_input_and_model_are_known_keys():
    req = layer_req()
    assert set(req) <= set(REQUEST_INPUTS) | {"model"} and errors(req) == []


# ---------- 7. tracking ids only touch real tags ----------

META = {"page_type": "study_model", "shape": "layered", "request_id": "r1", "next_step": "brochure"}


def test_planted_comment_and_css_stay_unchanged_real_tags_get_ids():
    p = plant("tracking_ids_in_comment_and_css")
    out = render._tracking_ids(p.HTML, META)
    assert p.COMMENT in out and p.CSS in out
    assert out.count("data-page-type=") == 1
    assert '<main data-page-type="study_model"' in out and 'class="page"' in out
    assert out.count("data-block-id=") == 2
    assert '<section data-section="hero" data-block-id="hero">' in out
    assert '<section data-section="faq" data-block-id="faq">' in out


def test_planted_comment_with_main_does_not_steal_the_page_attributes_from_body():
    p = plant("tracking_ids_in_comment_and_css")
    out = render._tracking_ids(p.HTML_NO_MAIN, META)
    assert p.COMMENT in out and p.CSS in out
    assert out.count("data-page-type=") == 1
    assert '<body data-page-type="study_model"' in out
    assert out.count("data-block-id=") == 1


def test_clean_html_still_gets_the_ids():
    html = '<body><main><section data-section="hero"></section><a data-cta="primary">x</a></main></body>'
    out = render._tracking_ids(html, META)
    assert 'data-block-id="hero"' in out and 'data-cta-id="brochure"' in out

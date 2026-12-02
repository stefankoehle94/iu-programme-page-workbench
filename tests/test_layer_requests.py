"""One page per layer (the user, 2026-12-02). Tests first: load_layers, requests_for and
facts_for_scope in pipeline/build/request.py do not exist yet. Offline.
Plants: tests/planted_errors/layer_requests/*.py (first line '# PLANTS: ... Must ...').
Fact fields are named in one place below, so a rename is one line in code and here.
"""
import json
import runpy
from pathlib import Path

import pytest

from pipeline.build import request as R

ROOT = Path(__file__).resolve().parents[1]
PLANT_DIR = ROOT / "tests" / "planted_errors" / "layer_requests"
SLUG = "testprogramm"
PROGRAMMES = [{"slug": SLUG, "name": "Testprogramm", "degree": "B.A."}]
PT = R.load_page_types()
# changed 2026-12-02 (page tree): the real config now has layer_pages [study_model, variant] and
# extra_pages []. These tests pin the old shapes, so they use copies: PT_S = study models only +
# sea_landing, PT_V = study models + variants + sea_landing.
PT_S = {**PT, "layer_pages": ["study_model"], "extra_pages": ["sea_landing"]}
PT_V = {**PT_S, "layer_pages": ["study_model", "variant"]}


def _plant(name):
    return runpy.run_path(str(PLANT_DIR / f"{name}.py"))


def _layers_file(root, entries):
    p = Path(root) / R.LAYERS_FILE.format(slug=SLUG)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(entries), encoding="utf-8")


FERN = {"layer": "study_model", "scope": "fernstudium", "url": "https://x.test/fern/", "model": "Fernstudium"}
DUAL = {"layer": "study_model", "scope": "duales-studium", "url": "https://x.test/dual/", "model": "Duales Studium"}
VAR = {"layer": "variant", "scope": "fernstudium/180-ects-de", "url": "https://x.test/v/", "model": None}
PROG = {"layer": "programme", "scope": "", "url": "https://x.test/", "model": None}


# ---- plants are well formed ----

@pytest.mark.parametrize("path", sorted(PLANT_DIR.glob("*.py")), ids=lambda p: p.stem)
def test_plant_files_say_what_they_plant(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and "Must" in first


# ---- 1. load_layers ----

def test_load_layers_missing_file_is_none_not_empty(tmp_path):
    assert R.load_layers(SLUG, root=tmp_path) is None


def test_load_layers_reads_entries_in_order(tmp_path):
    _layers_file(tmp_path, [PROG, FERN, VAR])
    assert R.load_layers(SLUG, root=tmp_path) == [PROG, FERN, VAR]


def test_load_layers_empty_file_list_stays_a_list(tmp_path):
    _layers_file(tmp_path, [])
    assert R.load_layers(SLUG, root=tmp_path) == []        # discovery ran, found nothing


def test_layers_file_pattern():
    assert R.LAYERS_FILE == "data/sources/layers_{slug}.json"


# ---- 2. requests_for ----

def _ids(reqs):
    return [R.request_id(r) for r in reqs]


def test_layered_order_overview_layers_sea():
    reqs = R.requests_for(SLUG, [PROG, FERN, DUAL, VAR], PT_V)
    assert [(r["page_type"], r["scope"]) for r in reqs] == [
        ("overview", ""), ("study_model", "fernstudium"), ("study_model", "duales-studium"),
        ("variant", "fernstudium/180-ects-de"), ("sea_landing", "")]


def test_layers_follow_the_files_order_not_sorted():
    reqs = R.requests_for(SLUG, [VAR, DUAL, FERN], PT_V)
    assert [r["scope"] for r in reqs][1:-1] == [VAR["scope"], DUAL["scope"], FERN["scope"]]


@pytest.mark.parametrize("name", ["programme_layer_adds_page", "duplicate_scope"])
def test_plants_layer_list(name):
    layers = _plant(name)["LAYERS"]
    reqs = R.requests_for(SLUG, layers, PT_S)
    scopes = [(r["page_type"], r["scope"]) for r in reqs]
    assert len(scopes) == len(set(scopes))
    if name == "programme_layer_adds_page":
        assert [r["page_type"] for r in reqs] == ["overview", "sea_landing"]
    else:
        assert [r["page_type"] for r in reqs] == ["overview", "study_model", "sea_landing"]


def test_layers_none_gives_overview_and_sea_only():
    reqs = R.requests_for(SLUG, None, PT_S)
    assert [r["page_type"] for r in reqs] == ["overview", "sea_landing"]
    assert all(r["scope"] == "" for r in reqs)


def test_empty_layers_list_also_overview_and_sea():
    reqs = R.requests_for(SLUG, [], PT_S)
    assert [r["page_type"] for r in reqs] == ["overview", "sea_landing"]


def test_dynamic_is_one_overview_request():
    reqs = R.requests_for(SLUG, [PROG, FERN, VAR], PT_S, shape="dynamic")
    assert len(reqs) == 1
    assert (reqs[0]["page_type"], reqs[0]["shape"], reqs[0]["scope"]) == ("overview", "dynamic", "")


@pytest.mark.parametrize("layers,shape", [([PROG, FERN, DUAL, VAR], "layered"), (None, "layered"),
                                          ([FERN], "dynamic")])
def test_every_request_validates_and_ids_unique(layers, shape):
    # a variant layer needs a model now (code review 2026-12-02): give VAR the study model's
    layers = [dict(l, model="Fernstudium") if l["layer"] == "variant" else l for l in layers or []] \
        if layers is not None else None
    reqs = R.requests_for(SLUG, layers, PT_S, shape=shape)
    for r in reqs:
        assert R.validate(r, PT, PROGRAMMES) == [], r
        assert r["programme"] == SLUG
    ids = _ids(reqs)
    assert len(ids) == len(set(ids))


def test_layer_request_carries_model_as_extra_key():
    reqs = R.requests_for(SLUG, [FERN, VAR], PT_V)
    by_scope = {r["scope"]: r for r in reqs}
    assert by_scope["fernstudium"]["model"] == "Fernstudium"
    assert "model" in by_scope["fernstudium/180-ects-de"]
    # changed 2026-12-02: a variant entry without a model inherits its study model's
    assert by_scope["fernstudium/180-ects-de"]["model"] == "Fernstudium"
    assert "model" not in R.REQUEST_INPUTS


def test_requests_for_does_not_mutate_layers():
    layers = [dict(PROG), dict(FERN)]
    before = json.dumps(layers)
    R.requests_for(SLUG, layers, PT_S)
    assert json.dumps(layers) == before


# ---- 3. facts_for_scope ----

def test_overview_keeps_every_fact_in_order():
    facts = [{"id": "a"}, {"id": "b", "model": "Fernstudium"}, {"id": "c", "scope": "x/y", "model": "Z"}]
    out = R.facts_for_scope(facts, "", None)
    assert [f["id"] for f in out] == ["a", "b", "c"]


def test_missing_scope_counts_as_programme_wide():
    facts = [{"id": "a"}, {"id": "b", "model": None}]
    assert [f["id"] for f in R.facts_for_scope(facts, "fernstudium/180-ects-de", "Fernstudium")] == ["a", "b"]


def test_parent_scopes_are_inherited_in_order():
    facts = [{"id": "v", "scope": "fernstudium/180-ects-de"}, {"id": "p", "scope": ""},
             {"id": "m", "scope": "fernstudium"}, {"id": "s", "scope": "duales-studium"}]
    out = R.facts_for_scope(facts, "fernstudium/180-ects-de", "Fernstudium")   # model now required
    assert [f["id"] for f in out] == ["v", "p", "m"]


def test_model_none_on_a_fact_is_wildcard_and_a_layer_page_needs_a_model():
    # Changed 2026-12-02 (code review): a page model None is a wildcard only for the overview
    # (scope ""); for a layer scope facts_for_scope raises. A fact with model None stays a wildcard.
    facts = [{"id": "a", "model": None}, {"id": "b", "model": "Fernstudium"}]
    assert len(R.facts_for_scope(facts, "fernstudium", "Fernstudium")) == 2
    with pytest.raises(ValueError):
        R.facts_for_scope(facts, "fernstudium", None)
    assert len(R.facts_for_scope(facts, "", None)) == 2


@pytest.mark.parametrize("name", ["sibling_model_scope", "model_mismatch_no_scope",
                                  "child_scope_on_parent", "prefix_not_segment"])
def test_plants_facts_dropped(name):
    p = _plant(name)
    out = R.facts_for_scope(p["FACTS"], p["SCOPE"], p["MODEL"] or "Fernstudium")  # model required
    ids = {f["id"] for f in out}
    assert not (ids & p["FORBIDDEN"])
    assert "ok" in ids                                   # the known-good fact stays


def test_facts_for_scope_never_alters_or_adds():
    facts = [{"id": "a", "scope": "", "value": "1"}, {"id": "b", "scope": "fernstudium", "value": "2"}]
    snap = json.dumps(facts)
    out = R.facts_for_scope(facts, "fernstudium", "Fernstudium")
    assert json.dumps(facts) == snap
    assert all(f in facts for f in out) and len(out) <= len(facts)

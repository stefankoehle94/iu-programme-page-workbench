"""Variant pages must differ (real tree run 2026-12-02: the 8 Psychologie variant pages were
90-99 % identical). Tests first; the code does not exist yet. Offline, fake runners only.

Cause: a variant's own price/duration facts carry time-model names ("Fernstudium Vollzeit")
while the page model is "Fernstudium", so the model filter dropped them; the variant blueprint
has no content section; every variant H1 was the same.

Pinned contracts (document for the coder):
 1. facts_for_scope(facts, scope, model, children=...): the scope decides. The model filter
    applies ONLY to facts whose scope is "" (programme-wide). A fact with a non-empty scope that
    is the page's scope, a parent (or, with children=True, a child) is kept whatever its model.
    Sibling and other-model scopes are still dropped. A layer page without a model still raises.
 2a. config/page_types.yaml variant sections == [hero, content, cost, time_model, recognition,
     career, next_step].
 2b. variant h1 and h1_with_degree contain "{label}" (and keep "{name}" and "studieren").
     requests_for puts the layers entry's `label` on the request as the extra key "label";
     no/blank label -> last scope segment with "-" replaced by " ". validate() accepts "label".
     adapt() puts it in meta["label"]; the build fills {label} in the H1 like {model}.
     (The page <title> is NOT pinned here: the writer writes it. See the report.)
 2c. The writer payload marks the page's own facts: for a layer page every brief fact has
     "own": true when fact scope == page scope, else false. The overview payload has no "own".
Plants: tests/planted_errors/variant_pages/*.py (first line '# PLANTS: ... Must ...').
"""
import copy
import json
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build import request as R
from pipeline.build.request import request_id
from tests.planted_errors.build import fixtures as fx
from tests.test_page_tree import (PROG, TFERN, TSLUG, TREE_LAYERS, V1, V2, _layers_file,
                                  _read, troot)          # noqa: F401  (troot is a fixture)
from tests.test_phase5_offline import FAKE, EchoRunner

ROOT = Path(__file__).resolve().parents[1]
PLANT_DIR = ROOT / "tests" / "planted_errors" / "variant_pages"
PT = R.load_page_types()
PROGRAMMES = [{"slug": "psychologie", "name": "Psychologie", "degree": "B.A."}]
VARIANT_SECTIONS = ["hero", "content", "cost", "time_model", "recognition", "career", "next_step"]


def _plant(name):
    return runpy.run_path(str(PLANT_DIR / f"{name}.py"))


def _ids(facts):
    return {f["id"] for f in facts}


@pytest.mark.parametrize("path", sorted(PLANT_DIR.glob("*.py")), ids=lambda p: p.stem)
def test_plant_files_say_what_they_plant(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# PLANTS:") and "Must" in " ".join(lines[:2])


# ---------- 1. facts_for_scope: the scope decides ----------

@pytest.mark.parametrize("name", ["own_time_model_fact_dropped", "parent_time_model_fact_dropped",
                                  "programme_wide_other_model_leaks", "sibling_variant_fact_leaks"])
@pytest.mark.parametrize("children", [False, True])
def test_plants_facts_for_scope(name, children):
    p = _plant(name)
    got = _ids(R.facts_for_scope(p["FACTS"], p["SCOPE"], p["MODEL"], children=children))
    assert p["KEPT"] <= got, f"dropped: {sorted(p['KEPT'] - got)}"
    assert not (got & p["FORBIDDEN"]), f"leaked: {sorted(got & p['FORBIDDEN'])}"


def test_known_good_every_scoped_fact_of_the_page_family_is_kept_whatever_its_model():
    facts = [{"id": "prog_all", "scope": "", "model": None},
             {"id": "prog_same", "scope": "", "model": "Fernstudium"},
             {"id": "model_page", "scope": "fernstudium", "model": "Fernstudium"},
             {"id": "model_time", "scope": "fernstudium", "model": "Fernstudium Vollzeit"},
             {"id": "own", "scope": "fernstudium/180-ects-de", "model": "Fernstudium Vollzeit"}]
    got = R.facts_for_scope(facts, "fernstudium/180-ects-de", "Fernstudium")
    assert [f["id"] for f in got] == [f["id"] for f in facts]


def test_a_study_model_page_with_children_keeps_its_variants_facts_of_any_model_name():
    facts = [{"id": "child_time", "scope": "fernstudium/180-ects-de", "model": "Fernstudium Vollzeit"},
             {"id": "other_child", "scope": "duales-studium/dms", "model": "Fernstudium"},
             {"id": "own", "scope": "fernstudium", "model": "Fernstudium"}]
    kept = _ids(R.facts_for_scope(facts, "fernstudium", "Fernstudium", children=True))
    assert kept == {"child_time", "own"}
    assert _ids(R.facts_for_scope(facts, "fernstudium", "Fernstudium")) == {"own"}


def test_overview_and_missing_model_contract_unchanged():
    facts = [{"id": "a"}, {"id": "b", "model": "Fernstudium", "scope": "fernstudium"}]
    assert _ids(R.facts_for_scope(facts, "", None)) == {"a", "b"}
    with pytest.raises(ValueError):
        R.facts_for_scope(facts, "fernstudium/180-ects-de", None)


def test_facts_for_scope_never_alters_or_adds():
    p = _plant("own_time_model_fact_dropped")
    snap = json.dumps(p["FACTS"])
    out = R.facts_for_scope(p["FACTS"], p["SCOPE"], p["MODEL"])
    assert json.dumps(p["FACTS"]) == snap and all(f in p["FACTS"] for f in out)


def test_adapt_gives_the_variant_page_its_own_time_model_facts():
    from pipeline.build.request import adapt
    p = _plant("own_time_model_fact_dropped")
    leak = _plant("programme_wide_other_model_leaks")
    sib = _plant("sibling_variant_fact_leaks")
    facts = (copy.deepcopy(p["FACTS"]) + [{**f, "id": "p_" + f["id"]} for f in leak["FACTS"]]
             + [{**f, "id": "s_" + f["id"]} for f in sib["FACTS"] if f["id"].startswith("bad")])
    req = R.make_request("x", "variant", scope=p["SCOPE"], page_types=PT, model="Fernstudium")
    _, doc, _ = adapt(req, fx.real_build_cfg(), {"programme": "x", "facts": facts}, PT)
    got = _ids(doc["facts"])
    assert {"own_price", "own_duration"} <= got
    assert "p_bad" not in got and not any(i.startswith("s_bad") for i in got)


# ---------- 2a. the blueprint ----------

def test_real_config_variant_sections_hold_content_and_career():
    assert PT["page_types"]["variant"]["sections"] == VARIANT_SECTIONS


def test_plant_the_old_blueprint_lacks_what_the_real_config_has():
    old = _plant("variant_blueprint_without_content")["OLD_SECTIONS"]
    assert old != PT["page_types"]["variant"]["sections"]
    assert {"content", "career"} <= set(PT["page_types"]["variant"]["sections"]) - set(old)


def test_variant_blueprint_function_returns_the_new_sections():
    req = R.make_request("x", "variant", scope="fernstudium/a", page_types=PT, model="F")
    assert [s["key"] for s in R.blueprint(req, PT, fx.real_build_cfg())] == VARIANT_SECTIONS


# ---------- 2b. the label ----------

def test_real_config_variant_h1_templates_name_the_label_and_keep_the_keyword():
    v = PT["page_types"]["variant"]
    for key in ("h1", "h1_with_degree"):
        assert "{label}" in v[key] and "{name}" in v[key] and "studieren" in v[key], key


def test_study_model_h1_templates_unchanged():
    sm = PT["page_types"]["study_model"]
    assert sm["h1"] == "{name} studieren – {model}"


def test_requests_for_puts_the_layers_label_on_each_variant_request():
    layers = _plant("same_h1_for_two_variants")["LAYERS"]
    labels = _plant("same_h1_for_two_variants")["LABELS"]
    reqs = {r["scope"]: r for r in R.requests_for("psychologie", layers, PT)
            if r["page_type"] == "variant"}
    assert {s: r["label"] for s, r in reqs.items()} == labels


@pytest.mark.parametrize("label", [None, "", "   "])
def test_blank_or_missing_label_falls_back_to_the_last_scope_segment(label):
    layers = [dict(l) for l in _plant("same_h1_for_two_variants")["LAYERS"]]
    layers[1]["label"] = label
    req = next(r for r in R.requests_for("psychologie", layers, PT)
               if r["scope"] == "fernstudium/180-ects-de")
    assert req["label"] == "180 ects de"


def test_validate_accepts_label_but_still_rejects_unknown_keys():
    layers = _plant("same_h1_for_two_variants")["LAYERS"]
    for r in R.requests_for("psychologie", layers, PT):
        assert R.validate(r, PT, PROGRAMMES) == [], r
    bad = dict(R.requests_for("psychologie", layers, PT)[-1], colour="red")
    assert any("colour" in e for e in R.validate(bad, PT, PROGRAMMES))


def test_label_is_not_added_to_the_overview_request_id():
    layers = _plant("same_h1_for_two_variants")["LAYERS"]
    ids = [request_id(r) for r in R.requests_for("psychologie", layers, PT)]
    assert len(ids) == len(set(ids)) and not any("Vollzeit" in i for i in ids)


def test_adapt_puts_the_label_in_the_page_meta():
    from pipeline.build.request import adapt
    req = R.make_request("x", "variant", scope="fernstudium/180-ects-de", page_types=PT,
                         model="Fernstudium", label="Fernstudium Vollzeit (180 ECTS)")
    cfg, _, meta = adapt(req, fx.real_build_cfg(), {"programme": "x", "facts": []}, PT)
    assert meta["label"] == "Fernstudium Vollzeit (180 ECTS)"
    assert "{label}" in cfg["h1"]


# ---------- end to end: a tree of two variants ----------

LABEL_V1 = "Fernstudium Vollzeit (180 ECTS)"


@pytest.fixture
def vtree(troot):
    """TREE_LAYERS with a label on V1 only; the variants' own facts carry time-model names."""
    from pipeline.build.command import build_tree
    layers = copy.deepcopy(TREE_LAYERS)
    next(l for l in layers if l["scope"] == V1)["label"] = LABEL_V1
    _layers_file(troot, TSLUG, layers)
    path = troot / f"data/facts/{TSLUG}.json"
    doc = _read(path)
    for f in doc["facts"]:
        if f["scope"] == V1:
            f["model"] = "Fernstudium Vollzeit"
        if f["scope"] == V2:
            f["model"] = "Fernstudium Teilzeit I"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return troot, build_tree(TSLUG, EchoRunner(), root=troot)


def _variant(root, scope):
    req = next(r for r in R.requests_for(TSLUG, TREE_LAYERS, PT) if r["scope"] == scope)
    return R.output_dir(req, root)


def test_variant_pages_get_their_own_time_model_facts(vtree):
    root, _ = vtree
    html1 = (_variant(root, V1) / "default.html").read_text(encoding="utf-8")
    html2 = (_variant(root, V2) / "default.html").read_text(encoding="utf-8")
    assert "f_p_v1" in html1 and "f_p_v2" not in html1
    assert "f_p_v2" in html2 and "f_p_v1" not in html2


def test_variant_page_has_the_new_sections(vtree):
    root, _ = vtree
    page = _read(_variant(root, V1) / "page.json")
    assert [s["key"] for s in page["sections"]] == VARIANT_SECTIONS


def test_two_variant_h1s_differ_and_name_their_variant(vtree):
    root, _ = vtree
    h1 = {s: _read(_variant(root, s) / "page.json")["h1"] for s in (V1, V2)}
    assert h1[V1] != h1[V2]
    assert LABEL_V1 in h1[V1]
    assert "120 ects de" in h1[V2]                 # no label: from the scope
    assert all("Baumtest" in h for h in h1.values())
    assert _read(_variant(root, V1) / "page.json")["meta"]["label"] == LABEL_V1


# ---------- 2c. the writer payload marks the page's own facts ----------

class Recorder(EchoRunner):
    def __init__(self):
        super().__init__()
        self.writer_users = []

    def __call__(self, *, system, user, schema, model):
        if {v: k for k, v in FAKE.items()}[model] == "writer":
            self.writer_users.append(json.loads(user))
        return super().__call__(system=system, user=user, schema=schema, model=model)


def _brief_facts(payload):
    return [f for s in payload["sections"] for f in s.get("facts") or []]


def own_problems(brief_facts, own_ids):
    """What is wrong with the 'own' marks of a writer payload (empty = correct)."""
    out = []
    for f in brief_facts:
        if "own" not in f:
            out.append(f"{f['id']}: no own mark")
        elif f["own"] is not (f["id"] in own_ids):
            out.append(f"{f['id']}: own={f['own']}")
    return out


@pytest.mark.parametrize("name", ["writer_brief_without_own_flag", "writer_brief_everything_own"])
def test_plant_wrong_own_marks_are_rejected_by_the_check(name):
    p = _plant(name)
    assert own_problems(p["BRIEF_FACTS"], p["OWN_IDS"])


def test_known_good_own_marks_pass_the_check():
    good = [{"id": "f_p_v1", "own": True}, {"id": "f_deg", "own": False}]
    assert own_problems(good, {"f_p_v1"}) == []


def _build_one(root, scope):
    from pipeline.build.command import build
    req = next(r for r in R.requests_for(TSLUG, TREE_LAYERS, PT) if r["scope"] == scope)
    rec = Recorder()
    build(TSLUG, rec, root=root, request=req)
    assert rec.writer_users
    return _brief_facts(rec.writer_users[0])


def test_variant_writer_payload_marks_exactly_its_own_scope_facts(troot):
    facts = _build_one(troot, V1)
    assert {"f_p_v1", "f_d_v1", "f_p_fern", "f_deg"} <= {f["id"] for f in facts}
    assert own_problems(facts, {"f_p_v1", "f_d_v1"}) == []


def test_study_model_writer_payload_marks_the_model_scope_facts_own(troot):
    facts = _build_one(troot, "fernstudium")
    assert {"f_p_fern", "f_d_fern", "f_deg"} <= {f["id"] for f in facts}
    assert own_problems(facts, {"f_p_fern", "f_d_fern"}) == []


def test_overview_writer_payload_has_no_own_key(troot):
    from pipeline.build.command import build
    rec = Recorder()
    build(TSLUG, rec, root=troot)
    facts = _brief_facts(rec.writer_users[0])
    assert facts and not any("own" in f for f in facts)

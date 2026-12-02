"""Distinct pages: a tree-level check after build_tree (real tree run 2026-12-02: 8 Psychologie
variant pages were 90-99 % the same text). Tests first; the code does not exist yet. Offline.

Pinned contracts (document for the coder):
 * config/build.yaml `distinct_pages: {max_similarity: 0.9}`.
 * command.check_distinct(slug, root, threshold=None) -> list[dict]: reads the BUILT pages of the
   tree (data/pages/<slug>/tree.json order, page.json sections) and writes nothing. threshold
   None = distinct_pages.max_similarity of <root>/config/build.yaml. Siblings = same page_type
   and (variants) the same first scope segment; all study_model pages are siblings; the overview
   has no sibling. Similarity = difflib.SequenceMatcher(None, a, b).quick_ratio() over the
   concatenated sentence texts of page.json sections. A pair is flagged when similarity is
   STRICTLY above the threshold AND their inputs differ: the source snapshots of their layer urls
   (data/sources/<source whose meta.json url == layer url>/text.txt) differ, or their own-scope
   fact sets differ. A missing snapshot equals a missing snapshot. Both pages of a flagged pair
   appear, as dicts with at least {"request_id", "near_duplicate_of"} (the other page's id).
 * build_tree calls it after the pages are built and, for each flagged page: the row gets
   "near_duplicate_of": <other request_id> and code 1; the page's report.json gets status
   "exception", decision {status: "exception", blocked_by: "near_duplicate", reason: "near-duplicate
   of <other> (<pct> % same text); own facts: <n>"} and report["reason"] the same text; tree.json
   status of the page is "exception". Pages not flagged are untouched.
Plants: tests/planted_errors/distinct_pages/*.py (first line '# PLANTS: ... Must ...').
"""
import copy
import difflib
import json
import re
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build import request as R
from pipeline.build.request import request_id
from tests.test_page_tree import (PROG, TFERN, TPROG, TSLUG, TSRC, TREE_LAYERS, V1, V2,
                                  _fact, _fact_doc, _layers_file, _read, troot)   # noqa: F401
from tests.test_phase5_offline import FAKE, EchoRunner

ROOT = Path(__file__).resolve().parents[1]
PLANT_DIR = ROOT / "tests" / "planted_errors" / "distinct_pages"
PT = R.load_page_types()
REASON = re.compile(r"near-duplicate of (\S+) \((\d+(?:[.,]\d+)?) % same text\); own facts: (\d+)")


def _plant(name):
    return runpy.run_path(str(PLANT_DIR / f"{name}.py"))


@pytest.mark.parametrize("path", sorted(PLANT_DIR.glob("*.py")), ids=lambda p: p.stem)
def test_plant_files_say_what_they_plant(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# PLANTS:") and "Must" in " ".join(lines[:2])


# ---------- fake writers ----------

class _TextRunner(EchoRunner):
    """EchoRunner whose writer text comes from sections_for(data)."""

    def sections_for(self, data):
        raise NotImplementedError

    def __call__(self, *, system, user, schema, model):
        if {v: k for k, v in FAKE.items()}[model] != "writer":
            return super().__call__(system=system, user=user, schema=schema, model=model)
        data = json.loads(user)
        self.calls.append("writer")
        self.out = {"title": f"{data['programme']} studieren",
                    "meta_description": f"Infos zum Studium {data['programme']}.",
                    "sections": self.sections_for(data), "faq": []}
        return json.loads(json.dumps(self.out))


class SameTextRunner(_TextRunner):
    """The writer ignores the facts: every section of every page says the same sentence."""

    def __init__(self, sentence):
        super().__init__()
        self.sentence = sentence

    def sections_for(self, data):
        return [{"key": s["key"], "sentences": [] if s["key"] == "faq" else
                 [{"text": self.sentence, "type": "framing", "fact_ids": []}]}
                for s in data["sections"]]


FILLERS = {"f_p_v1": "Wähle Deine Zeit, Deine Ruhe und Deinen Weg, wenn Du neu anfängst.",
           "f_p_v2": "Quarz, Jux, Vox und Zyklop: Fjord-Whisky blitzt kühn über Pfützen."}


class OwnTextRunner(_TextRunner):
    """The writer cites each section's facts and adds a filler that depends on the page's own
    facts, so sibling pages read differently."""

    def sections_for(self, data):
        ids = {f["id"] for s in data["sections"] for f in s.get("facts") or []}
        filler = next((t for k, t in FILLERS.items() if k in ids), "Schau Dir in Ruhe alles an.")
        out = []
        for s in data["sections"]:
            facts = s.get("facts") or []
            sents = [{"text": f["quote"], "type": "fact", "fact_ids": [f["id"]]} for f in facts[:2]]
            if s["key"] == "faq":
                sents = []
            elif facts or s["key"] == "next_step":
                sents.append({"text": filler, "type": "framing", "fact_ids": []})
            out.append({"key": s["key"], "sentences": sents})
        return out


# ---------- helpers ----------

def _build(root, runner, layers=None):
    from pipeline.build.command import build_tree
    _layers_file(root, TSLUG, layers if layers is not None else TREE_LAYERS)
    return build_tree(TSLUG, runner, root=root)


def _row(res, scope):
    return next(r for r in res if r["scope"] == scope and r["page_type"] != "overview")


def _flagged(res):
    return sorted(r["scope"] for r in res if r.get("near_duplicate_of"))


def _report(root, scope, layers=None):
    req = next(r for r in R.requests_for(TSLUG, layers or TREE_LAYERS, PT) if r["scope"] == scope
               and r["page_type"] != "overview")
    return _read(R.output_dir(req, root) / "report.json")


def _prose(root, scope, layers=None):
    req = next(r for r in R.requests_for(TSLUG, layers or TREE_LAYERS, PT) if r["scope"] == scope
               and r["page_type"] != "overview")
    page = _read(R.output_dir(req, root) / "page.json")
    return " ".join(s["text"] for sec in page["sections"] for s in sec["sentences"])


def _set_threshold(root, value):
    p = root / "config/build.yaml"
    cfg = yaml.safe_load(p.read_text(encoding="utf-8"))
    cfg["distinct_pages"] = {"max_similarity": value}
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _drop_own_facts(root, scopes):
    path = root / f"data/facts/{TSLUG}.json"
    doc = _read(path)
    doc["facts"] = [f for f in doc["facts"] if f["scope"] not in scopes]
    path.write_text(json.dumps(doc), encoding="utf-8")


def _snapshots(root, texts):
    for scope, text in texts.items():
        layer = next(l for l in TREE_LAYERS if l["scope"] == scope)
        d = root / "data/sources" / ("src_iu-de_" + scope.replace("/", "_"))
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps(
            {"id": d.name, "url": layer["url"], "tier": 1, "fetched_at": "2026-12-02T00:00:00Z"}),
            encoding="utf-8")
        (d / "text.txt").write_text(text, encoding="utf-8")


# ---------- 0. config ----------

def test_real_config_has_the_distinct_pages_threshold():
    cfg = yaml.safe_load((ROOT / "config/build.yaml").read_text(encoding="utf-8"))
    assert cfg["distinct_pages"]["max_similarity"] == 0.9


# ---------- 1. plants: identical text but different inputs -> flagged ----------

def test_plant_same_text_different_own_facts_flags_both_variants(troot):
    p = _plant("same_text_different_own_facts")
    res = _build(troot, SameTextRunner(p["SENTENCE"]))
    assert _flagged(res) == sorted(p["FLAGGED"])
    ids = {s: request_id(next(r for r in R.requests_for(TSLUG, TREE_LAYERS, PT)
                              if r["scope"] == s)) for s in (V1, V2)}
    assert _row(res, V1)["near_duplicate_of"] == ids[V2]
    assert _row(res, V2)["near_duplicate_of"] == ids[V1]
    assert _row(res, V1)["code"] == 1 and _row(res, V2)["code"] == 1


def test_plant_flagged_pages_become_exceptions_with_the_reason(troot):
    p = _plant("same_text_different_own_facts")
    res = _build(troot, SameTextRunner(p["SENTENCE"]))
    for scope, other in ((V1, V2), (V2, V1)):
        rep = _report(troot, scope)
        other_id = _row(res, scope)["near_duplicate_of"]
        assert rep["status"] == "exception"
        dec = rep["decision"]
        assert dec["status"] == "exception" and dec["blocked_by"] == "near_duplicate"
        m = REASON.fullmatch(dec["reason"])
        assert m, dec["reason"]
        assert m.group(1) == other_id and float(m.group(2).replace(",", ".")) > 90
        assert int(m.group(3)) == 2              # the variant's own facts: price + duration
        assert rep["reason"] == dec["reason"]


def test_plant_tree_json_marks_flagged_pages_exception_and_others_untouched(troot):
    p = _plant("same_text_different_own_facts")
    _build(troot, SameTextRunner(p["SENTENCE"]))
    pages = _read(troot / "data/pages" / TSLUG / "tree.json")["pages"]
    status = {pg["scope"]: pg["status"] for pg in pages if pg["page_type"] != "overview"}
    assert status[V1] == "exception" and status[V2] == "exception"
    assert "near_duplicate" not in json.dumps(_report(troot, "fernstudium").get("decision"))


def test_the_study_model_page_with_the_same_text_is_never_compared_to_a_variant(troot):
    p = _plant("same_text_different_own_facts")
    res = _build(troot, SameTextRunner(p["SENTENCE"]))
    assert not _row(res, "fernstudium").get("near_duplicate_of")
    assert not [r for r in res if r["page_type"] == "overview" and r.get("near_duplicate_of")]
    only = [l for l in TREE_LAYERS if l["scope"] != V2]            # one study model + one variant
    root2 = troot.parent / "root2"
    import shutil
    shutil.copytree(troot, root2)
    shutil.rmtree(root2 / "data/pages")
    res2 = _build(root2, SameTextRunner(p["SENTENCE"]), layers=only)
    assert _flagged(res2) == []


def test_plant_same_text_different_snapshots_flags_both(troot):
    p = _plant("same_text_different_snapshot")
    _drop_own_facts(troot, {V1, V2})          # only the sources tell them apart
    _snapshots(troot, p["SNAPSHOTS"])
    res = _build(troot, SameTextRunner(p["SENTENCE"]))
    assert _flagged(res) == sorted(p["FLAGGED"])
    m = REASON.fullmatch(_report(troot, V1)["decision"]["reason"])
    assert m and int(m.group(3)) == 0


def test_plant_sibling_study_models_with_the_same_text_are_flagged(troot):
    p = _plant("same_text_sibling_study_models")
    dual = "Duales Studium"
    layers = [PROG, TREE_LAYERS[1],
              {"layer": "study_model", "scope": "duales-studium",
               "url": "https://www.iu.de/bachelor/baumtest/duales-studium/", "model": dual},
              {"layer": "variant", "scope": "fernstudium/180-ects-de",
               "url": TREE_LAYERS[2]["url"], "model": None},
              {"layer": "variant", "scope": "duales-studium/dms",
               "url": "https://www.iu.de/bachelor/baumtest/duales-studium/dms/", "model": None}]
    path = troot / f"data/facts/{TSLUG}.json"
    doc = _read(path)
    doc["facts"] = [f for f in doc["facts"] if f["scope"] != V2]
    doc["facts"] += [
        _fact("f_p_dual", "price", "699 €", "Das Duale Studium kostet 699 € im Monat.", dual,
              "duales-studium", evidence={"price_kind": "regular", "markup": "<s>699 €</s>"}),
        _fact("f_d_dual", "duration", "48 Monate", "Das Duale Studium dauert 48 Monate.", dual,
              "duales-studium"),
        _fact("f_p_dms", "price", "599 €", "Das Duale Studium DMS kostet 599 € im Monat.",
              "Duales Studium Teilzeit", "duales-studium/dms",
              evidence={"price_kind": "regular", "markup": "<s>599 €</s>"})]
    path.write_text(json.dumps(doc), encoding="utf-8")
    res = _build(troot, SameTextRunner(p["SENTENCE"]), layers=layers)
    assert _flagged(res) == sorted(p["FLAGGED"])
    # the variants have identical text and different own facts but different parents: not compared
    assert not _row(res, "fernstudium/180-ects-de").get("near_duplicate_of")
    assert not _row(res, "duales-studium/dms").get("near_duplicate_of")


# ---------- 2. known good: nothing flagged ----------

def test_known_good_variants_with_different_text_are_not_flagged(troot):
    res = _build(troot, OwnTextRunner())
    a, b = _prose(troot, V1), _prose(troot, V2)
    assert difflib.SequenceMatcher(None, a, b).quick_ratio() <= 0.9, "fixture text too alike"
    assert _flagged(res) == []
    for scope in (V1, V2):
        dec = _report(troot, scope).get("decision") or {}
        assert dec.get("blocked_by") != "near_duplicate"
    from pipeline.build.command import check_distinct
    assert check_distinct(TSLUG, troot) == []


def test_pages_built_from_identical_inputs_are_not_flagged(troot):
    p = _plant("same_text_different_own_facts")
    _drop_own_facts(troot, {V1, V2})          # same (empty) own facts, no snapshots at all
    res = _build(troot, SameTextRunner(p["SENTENCE"]))
    assert _flagged(res) == []


def test_pages_with_identical_snapshots_and_facts_are_not_flagged(troot):
    p = _plant("same_text_different_snapshot")
    _drop_own_facts(troot, {V1, V2})
    same = p["SNAPSHOTS"][V1]
    _snapshots(troot, {V1: same, V2: same})
    assert _flagged(_build(troot, SameTextRunner(p["SENTENCE"]))) == []


def test_unflagged_pages_keep_their_reports_untouched(troot):
    res = _build(troot, OwnTextRunner())
    assert all("near_duplicate_of" not in r for r in res)
    for scope in (V1, V2, "fernstudium"):
        rep = _report(troot, scope)
        assert "near_duplicate" not in json.dumps(rep.get("decision") or {})


# ---------- 3. threshold ----------

def test_threshold_from_the_config_is_strictly_greater_than(troot):
    p = _plant("same_text_different_own_facts")
    _set_threshold(troot, 1.0)                 # identical text is 1.0, not above 1.0
    assert _flagged(_build(troot, SameTextRunner(p["SENTENCE"]))) == []


def test_check_distinct_threshold_argument_and_it_writes_nothing(troot):
    from pipeline.build.command import check_distinct
    p = _plant("same_text_different_own_facts")
    _set_threshold(troot, 1.0)
    _build(troot, SameTextRunner(p["SENTENCE"]))
    before = {f.name + str(f.parent): f.read_bytes()
              for f in (troot / "data/pages").rglob("*") if f.is_file()}
    assert check_distinct(TSLUG, troot) == []
    got = check_distinct(TSLUG, troot, threshold=0.5)
    ids = {request_id(r): r["scope"] for r in R.requests_for(TSLUG, TREE_LAYERS, PT)}
    assert sorted(ids[d["request_id"]] for d in got) == sorted(p["FLAGGED"])
    assert {d["near_duplicate_of"] for d in got} == {d["request_id"] for d in got}
    after = {f.name + str(f.parent): f.read_bytes()
             for f in (troot / "data/pages").rglob("*") if f.is_file()}
    assert before == after


def test_check_distinct_with_a_threshold_above_the_similarity_flags_nothing(troot):
    from pipeline.build.command import check_distinct
    _set_threshold(troot, 1.0)
    _build(troot, OwnTextRunner())
    assert check_distinct(TSLUG, troot, threshold=0.99999) == []

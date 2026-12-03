"""Fields per degree (the user, option A, 2026-12-02), written BEFORE the code.
Abitur admission fields apply to Bachelor only; admission_first_degree to Master only.
"complete" = every field that applies to this degree is a fact or a listed gap.
New in pipeline/facts.py: degree_level, fields_for_degree, top_facts_for.
Planted errors: tests/planted_errors/master_*.py (plain data).
"""
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline import facts
from pipeline.fact_decide import auto_decide
from pipeline.fetch import write_snapshot
from tests.test_facts_gates import KMK_ID, SOURCES_CFG

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors"
CFG_PATH = ROOT / "config" / "fact_fields.yaml"
NOW = "2026-12-01T10:00:00Z"
TOP = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))["top_facts"]


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def keys(fields):
    return [f["key"] for f in fields]


def all_fields():
    return facts.load_fields()


# ---------- 1. config ----------

def test_first_degree_field_has_contract_keys():
    f = next((x for x in all_fields() if x["key"] == "admission_first_degree"), None)
    assert f is not None, "field admission_first_degree is missing"
    assert f["question"] == "admission" and f["authority"] == "iu" and f["risk"] == "high"
    assert f["scope"] == "programme"
    assert f["label"] == "Zulassung mit erstem Hochschulabschluss"
    assert f["degrees"] == ["master"] and f["stands_in_for"] == "admission_abitur"
    hint = f["hint"]
    for word in ("Bachelor", "Diplom", "ECTS", "Fachrichtung"):
        assert word in hint, word


def test_abitur_fields_are_bachelor_only():
    by = {f["key"]: f for f in all_fields()}
    assert by["admission_abitur"]["degrees"] == ["bachelor"]
    assert by["admission_ohne_abitur"]["degrees"] == ["bachelor"]


def test_other_fields_apply_to_every_degree():
    for f in all_fields():
        if f["key"] not in ("admission_abitur", "admission_ohne_abitur", "admission_first_degree"):
            assert "degrees" not in f, f["key"]


def test_first_degree_owner_pages_and_degree_levels():
    cfg = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))
    f = next(f for f in cfg["fields"] if f["key"] == "admission_first_degree")
    assert set(f["owner_pages"]) == {"hub", "iu_wide"}     # programme page or IU-wide rule
    assert cfg["degree_levels"] == {"bachelor": ["B."], "master": ["M."]}


def test_real_config_still_loads():
    assert facts.load_rules()["quote_min_words"]
    assert len(all_fields()) > 20
    assert len(set(keys(all_fields()))) == len(all_fields())


def test_no_programme_names_in_fact_fields():
    text = CFG_PATH.read_text(encoding="utf-8").lower()
    progs = yaml.safe_load((ROOT / "config" / "programmes.yaml").read_text(encoding="utf-8"))["programmes"]
    for p in progs:
        for name in (p["slug"], p.get("name")):
            if name and len(name) > 3:
                assert name.lower() not in text, name


# ---------- 2. helpers ----------

@pytest.mark.parametrize("degree,level", [
    ("B.A.", "bachelor"), ("B.Sc.", "bachelor"), ("M.Sc.", "master"), ("M.A.", "master"),
    ("MBA", None), ("Diplom", None), ("", None), (None, None), ("b.a.", None)])
def test_degree_level(degree, level):
    assert facts.degree_level(degree) == level


def test_fields_for_degree_bachelor_and_master():
    f = all_fields()
    for d in ("B.A.", "B.Sc."):
        k = keys(facts.fields_for_degree(f, d))
        assert "admission_abitur" in k and "admission_ohne_abitur" in k
        assert "admission_first_degree" not in k
    for d in ("M.Sc.", "M.A."):
        k = keys(facts.fields_for_degree(f, d))
        assert "admission_first_degree" in k
        assert "admission_abitur" not in k and "admission_ohne_abitur" not in k
    # everything else is the same for both
    common = set(keys(f)) - {"admission_abitur", "admission_ohne_abitur", "admission_first_degree"}
    assert common <= set(keys(facts.fields_for_degree(f, "M.Sc."))) & set(keys(facts.fields_for_degree(f, "B.A.")))


@pytest.mark.parametrize("degree", ["MBA", "Diplom", "", None])
def test_fields_for_degree_unknown_level_gives_all(degree):
    f = all_fields()
    assert keys(facts.fields_for_degree(f, degree)) == keys(f)


def test_top_facts_for_bachelor_unchanged():
    f = all_fields()
    for d in ("B.A.", "B.Sc."):
        assert facts.top_facts_for(TOP, d, f) == TOP


def test_top_facts_for_master_swaps_admission():
    f = all_fields()
    got = facts.top_facts_for(TOP, "M.Sc.", f)
    assert got == [("admission_first_degree" if k == "admission_abitur" else k) for k in TOP]
    assert got[0] == "admission_first_degree"           # order kept


def test_top_facts_for_unknown_level_unchanged():
    f = all_fields()
    for d in ("MBA", "Diplom", "", None):
        assert facts.top_facts_for(TOP, d, f) == TOP


def test_top_fact_without_stand_in_is_dropped():
    fields = [{"key": "a", "degrees": ["bachelor"]}, {"key": "b"}]
    assert facts.top_facts_for(["a", "b"], "M.Sc.", fields) == ["b"]
    # a stand-in only counts if it applies to this degree
    fields = [{"key": "a", "degrees": ["bachelor"]},
              {"key": "c", "degrees": ["bachelor"], "stands_in_for": "a"}, {"key": "b"}]
    assert facts.top_facts_for(["a", "b"], "M.Sc.", fields) == ["b"]


def test_top_facts_for_does_not_change_its_input():
    top = list(TOP)
    facts.top_facts_for(top, "M.Sc.", all_fields())
    assert top == TOP


# ---------- 3-4. planted errors through the real build + decide code ----------

def run_case(name, tmp_path, extra_pages=()):
    p = planted(name)
    sd = tmp_path / "sources"
    write_snapshot(sd, p["PAGE_URL"], f"<html><body>{p['PAGE_HTML']}</body></html>", NOW, 1,
                   p["PAGE_META"])
    for url, html, meta in extra_pages:
        write_snapshot(sd, url, f"<html><body>{html}</body></html>", NOW, 1, meta)
    sid = next(d.name for d in sd.iterdir() if "iu-de" in d.name)
    raws = [{**r, "source_id": sid} for r in p["RAWS"]]
    fields = facts.fields_for_degree(all_fields(), p["DEGREE"])
    doc = facts.build_fact_file(p["SLUG"], raws, fields, sd, SOURCES_CFG)
    assert not doc["rejected"], doc["rejected"]
    tops = facts.top_facts_for(TOP, p["DEGREE"], all_fields())
    doc2, decisions = auto_decide(doc, fields, sd, p["DEGREE"], tops)
    return p, doc, doc2, decisions


def gap_keys(doc):
    return {g["field"] for g in doc["gaps"]}


def exceptions(decisions):
    return {d["subject"] for d in decisions
            if d["action"] == "exception" and d.get("exception_kind") == "top_fact_gap"}


def test_master_missing_first_degree_is_gap_and_exception(tmp_path):
    """PLANT: Master without admission facts -> first-degree gap, no Abitur gap."""
    p, doc, doc2, dec = run_case("master_missing_first_degree", tmp_path)
    assert p["EXPECT_GAP"] in gap_keys(doc)
    for k in p["EXPECT_NO_GAP"]:
        assert k not in gap_keys(doc) and k not in gap_keys(doc2)
    assert f"field:{p['EXPECT_GAP']}" in exceptions(dec)
    assert "field:admission_abitur" not in exceptions(dec)
    assert not any(d["subject"] == "field:admission_ohne_abitur" for d in dec)


def test_bachelor_never_gets_first_degree_gap(tmp_path):
    """PLANT: Bachelor without admission facts -> Abitur gaps, never a first-degree gap."""
    p, doc, doc2, dec = run_case("master_bachelor_no_first_degree_gap", tmp_path)
    for k in p["EXPECT_GAP"]:
        assert k in gap_keys(doc)
    assert p["EXPECT_NO_GAP"] not in gap_keys(doc) and p["EXPECT_NO_GAP"] not in gap_keys(doc2)
    assert not any(d["subject"] == f"field:{p['EXPECT_NO_GAP']}" for d in dec)
    assert "field:admission_abitur" in exceptions(dec)


# ---------- 5. known-good: authority for the new field ----------

QUOTE = "Voraussetzung ist ein erster Hochschulabschluss mit 180 ECTS."


def first_degree_raw(sid):
    return {"field": "admission_first_degree", "model": None, "source_id": sid,
            "value": "erster Hochschulabschluss mit 180 ECTS", "quote": QUOTE}


def test_first_degree_from_iu_programme_page_accepted(tmp_path):
    sd = tmp_path / "sources"
    sid = write_snapshot(sd, "https://www.iu.de/master/m/", f"<html><body><p>{QUOTE}</p></body></html>",
                         NOW, 1, {"programme": "m", "role": "programme"})
    sid = sid if isinstance(sid, str) else next(d.name for d in sd.iterdir())
    fields = facts.fields_for_degree(all_fields(), "M.Sc.")
    doc = facts.build_fact_file("m", [first_degree_raw(sid)], fields, sd, SOURCES_CFG)
    assert [f["field"] for f in doc["facts"]] == ["admission_first_degree"], doc["rejected"]
    assert doc["facts"][0]["authority"] == "iu"
    assert "admission_first_degree" not in gap_keys(doc)


def test_first_degree_from_independent_host_rejected(tmp_path):
    """PLANT: an independent host may not prove IU's own admission rule."""
    sd = tmp_path / "sources"
    write_snapshot(sd, "https://www.kmk.org/x/", f"<html><body><p>{QUOTE}</p></body></html>",
                   NOW, 2, {"role": "independent"})
    sid = next(d.name for d in sd.iterdir())
    fields = facts.fields_for_degree(all_fields(), "M.Sc.")
    doc = facts.build_fact_file("m", [first_degree_raw(sid)], fields, sd, SOURCES_CFG)
    assert not doc["facts"]
    assert any("authority" in pr for r in doc["rejected"] for pr in r["problems"])
    assert "admission_first_degree" in gap_keys(doc)


# ---------- 6. fallback ----------

def test_unknown_degree_falls_back_to_all_fields_without_crash(tmp_path):
    p = planted("master_missing_first_degree")
    sd = tmp_path / "sources"
    write_snapshot(sd, p["PAGE_URL"], f"<html><body>{p['PAGE_HTML']}</body></html>", NOW, 1,
                   p["PAGE_META"])
    sid = next(d.name for d in sd.iterdir())
    f = all_fields()
    fields = facts.fields_for_degree(f, "MBA")
    assert keys(fields) == keys(f)
    doc = facts.build_fact_file("m", [{**r, "source_id": sid} for r in p["RAWS"]], fields, sd,
                                SOURCES_CFG)
    tops = facts.top_facts_for(TOP, "MBA", f)
    assert tops == TOP
    _doc, dec = auto_decide(doc, fields, sd, "MBA", tops)
    assert {"admission_abitur", "admission_first_degree"} <= gap_keys(doc)
    assert "field:admission_abitur" in exceptions(dec)


# ---------- run._facts_one wiring (cheap source check) ----------

def test_facts_one_uses_the_degree_helpers():
    src = (ROOT / "pipeline" / "run.py").read_text(encoding="utf-8")
    body = src[src.index("def _facts_one"):]
    body = body[:body.index("\ndef ", 10)] if "\ndef " in body[10:] else body
    assert "fields_for_degree" in body and "top_facts_for" in body


# ---- code-review round (2026-12-02) ----

def test_plant_old_abitur_fact_on_master_is_dropped_with_a_clear_reason(tmp_path):
    """PLANT: an approved admission_abitur fact from before option A on a Master programme is
    dropped as 'does not apply to this degree', never as 'unknown field'."""
    fields = facts.load_fields()
    old = {"id": "f_old", "field": "admission_abitur", "value": "Abitur", "quote": "Abitur",
           "source_id": "src_x", "status": "approved", "decided_by": "user", "model": None}
    merged = facts.merge_with_previous({"facts": [], "rejected": []}, {"facts": [old]},
                                       facts.fields_for_degree(fields, "M.Sc."),
                                       sources_cfg=SOURCES_CFG, sources_dir=tmp_path)
    assert merged["facts"] == []
    why = [p for r in merged["rejected"] for p in r["problems"]]
    assert why and all("does not apply" in p for p in why)
    assert not any("unknown field" in p for p in why)


def test_summary_marks_fields_that_do_not_apply(tmp_path):
    import json
    (tmp_path / "m.json").write_text(json.dumps({"programme": "m", "degree": "M.Sc.",
                                                 "facts": [], "gaps": []}), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps({"programme": "b", "degree": "B.A.",
                                                 "facts": [], "gaps": []}), encoding="utf-8")
    text = facts.render_summary(["m", "b"], tmp_path)
    row = {ln.split("|")[1].strip(): [c.strip() for c in ln.split("|")[3:5]]
           for ln in text.splitlines() if ln.startswith("| admission_")}
    assert row["admission_abitur"] == ["n/a", "–"]
    assert row["admission_first_degree"] == ["–", "n/a"]


@pytest.mark.parametrize("degree,warns", [("B.A.", True), ("M.Sc.", False), ("MBA", False)])
def test_master_mention_warning_follows_degree_levels(degree, warns):
    from pipeline.fact_decide import warning_codes
    fact = {"value": "Du kannst einen Masterstudiengang anschließen",
            "quote": "Du kannst einen Masterstudiengang anschließen",
            "risk": "low", "authority": "iu"}
    assert any(c == "master" for c, _ in warning_codes(fact, degree)) is warns

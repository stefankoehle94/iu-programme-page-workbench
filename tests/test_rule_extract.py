"""Rule-based extraction of list items from independent pages (2026-12-02): BERUFENET lists
follow-on study subjects as lines "<Name> (weiterführend)", not as sentences, so the LLM
extractor only found a generic sentence that was the same for every programme."""
import runpy
from pathlib import Path

import yaml

import pipeline.facts as facts
from pipeline.discover import load_rules
from pipeline.facts import load_fields, validate_fact
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = ROOT / "tests" / "planted_errors"
NOW = "2026-12-02T10:00:00Z"
CFG = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
URL = "https://web.arbeitsagentur.de/berufenet/beruf/93692#perspektiven"
BODY = ("<p>Absolventen und Absolventinnen können ihr grundständiges Studium mit einem "
        "weiterführenden Studienfach fortsetzen.</p>"
        "<div>Klinische Psychologie (weiterführend)</div><div>Studienfach</div>"
        "<div>Kognitionswissenschaft (weiterführend)</div><div>Studienfach</div>"
        "<div>Psychologie (grundständig)</div>")


def snap(d, url=URL, body=BODY, meta=None):
    write_snapshot(d, url, f"<html><body>{body}</body></html>", NOW, 2,
                   meta or {"role": "independent", "for_programme": "x",
                            "rule": "berufenet_study_subject"})
    return next(p.name for p in d.iterdir() if p.is_dir())


def test_real_rule_declares_the_line_extraction():
    rule = {r["id"]: r for r in load_rules()}["berufenet_study_subject"]
    assert "next_degree" in rule["extract"]
    assert "(weiterführend)" in rule["extract"]["next_degree"]["line_pattern"].replace("\\", "")


def test_known_good_one_fact_per_listed_subject(tmp_path):
    sid = snap(tmp_path)
    raws = facts.rule_extract_raws("x", tmp_path, load_rules())
    assert [(r["field"], r["value"], r["quote"]) for r in raws] == [
        ("next_degree", "Klinische Psychologie", "Klinische Psychologie (weiterführend)"),
        ("next_degree", "Kognitionswissenschaft", "Kognitionswissenschaft (weiterführend)")]
    assert all(r["source_id"] == sid and r["proposed_by"] == "rule:berufenet_study_subject"
               for r in raws)
    fact, problems = validate_fact(raws[0], load_fields(), tmp_path, CFG, "x")
    assert problems == [] and fact["authority"] == "external"


def test_plant_other_programmes_page_is_not_used(tmp_path):
    """PLANT: a BERUFENET page found for another programme."""
    snap(tmp_path, meta={"role": "independent", "for_programme": "y",
                         "rule": "berufenet_study_subject"})
    assert facts.rule_extract_raws("x", tmp_path, load_rules()) == []


def test_plant_page_of_another_rule_is_not_used(tmp_path):
    """PLANT: the same lines on a page no extracting rule found (e.g. a search page)."""
    snap(tmp_path, meta={"role": "search", "for_programme": "x",
                         "rule": "berufenet_study_subject"})
    assert facts.rule_extract_raws("x", tmp_path, load_rules()) == []


def test_source_ids_filter(tmp_path):
    snap(tmp_path)
    assert facts.rule_extract_raws("x", tmp_path, load_rules(), source_ids=set()) == []


def test_llm_is_not_asked_for_rule_extracted_fields():
    """The extractor gets career_fields only for a BERUFENET page; next_degree comes by rule."""
    meta = {"role": "independent", "url": URL, "rule": "berufenet_study_subject"}
    own = facts.fields_for_source(meta, load_fields(), CFG)
    assert {f["key"] for f in own} == {"career_fields"}

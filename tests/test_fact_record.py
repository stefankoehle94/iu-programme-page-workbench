"""Phase B part 1 (docs/fact_model.md §1, the user approved Phase B 2026-12-03), written BEFORE
the code: every accepted fact is one clear statement + one source + where it is used.

New keys on each fact (today's flat keys stay, the page builder reads them):
  statement  one short German sentence; for an external fact it names publisher and date (Q1)
  source     {url, publisher, title, retrieved_at, data_as_of, licence, quote}
  used_in    overview sections that show the field (read from config/build.yaml, one blueprint)
  owner      the page role the fact was read from (hub, model, variant, iu_wide, independent, brief)
A statistics field (needs_data_as_of) without a "Stand" date on its page is rejected (§1
"Numbers carry their basis").
Fixtures only: no repo data is read.
"""
from pathlib import Path

import pytest
import yaml

from pipeline.fact_record import data_as_of, publisher_for, record_fields, used_in_for
from pipeline.facts import load_fields, validate_fact
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-03T10:00:00Z"
CFG = {
    "tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["www.kmk.org", "stat.example"]}},
    "blocked": {"domains": []},
    "independent_fields": {"www.kmk.org": ["next_degree"], "stat.example": ["next_degree"]},
    "publishers": {
        "www.iu.de": {"publisher": "IU Internationale Hochschule", "licence": "IU-eigene Angaben"},
        "www.kmk.org": {"publisher": "Kultusministerkonferenz", "licence": "Zitat mit Quellenangabe"},
    },
}
SECTIONS = [{"key": "hero", "fields": ["degree"]},
            {"key": "time_model", "fields": ["duration"]},
            {"key": "recognition", "fields": ["degree", "ects"]}]


def page(body, title="t"):
    return f"<html><head><title>{title}</title></head><body>{body}</body></html>"


def _snap(tmp_path, url, body, meta, title="t"):
    return write_snapshot(tmp_path, url, page(body, title), NOW, 1, meta).name


def _iu_fact(tmp_path):
    sid = _snap(tmp_path, "https://www.iu.de/bachelor/x/fernstudium/",
                "<p>Das Fernstudium dauert in Vollzeit 36 Monate.</p>",
                {"programme": "x", "role": "model", "model": "Fernstudium Vollzeit"},
                title="Fernstudium X")
    raw = {"field": "duration", "value": "36 Monate", "model": "Fernstudium Vollzeit",
           "quote": "Das Fernstudium dauert in Vollzeit 36 Monate.", "source_id": sid}
    return validate_fact(raw, load_fields(), tmp_path, CFG, programme="x", today="2026-12-03")


def _ext_fact(tmp_path, body, value="Master in 4 Semestern", host="www.kmk.org", stat=False):
    sid = _snap(tmp_path, f"https://{host}/a.html", body, {"role": "independent"})
    quote = body.split("</p>")[0].replace("<p>", "").strip()     # the first paragraph
    raw = {"field": "next_degree", "value": value, "quote": quote, "source_id": sid}
    fields = [{**f, "needs_data_as_of": True} if stat and f["key"] == "next_degree" else f
              for f in load_fields()]
    return validate_fact(raw, fields, tmp_path, CFG, programme="x", today="2026-12-03")


# ---------------- the record ----------------

def test_iu_fact_carries_statement_source_used_in_owner(tmp_path, monkeypatch):
    import pipeline.fact_record as fr
    monkeypatch.setattr(fr, "_sections", lambda: SECTIONS)
    fact, problems = _iu_fact(tmp_path)
    assert problems == []
    assert fact["statement"] == "36 Monate"
    src = fact["source"]
    assert set(src) == {"url", "publisher", "title", "retrieved_at", "data_as_of", "licence",
                        "quote"}
    assert src["publisher"] == "IU Internationale Hochschule"
    assert src["licence"] == "IU-eigene Angaben"
    assert src["title"] == "Fernstudium X"
    assert src["retrieved_at"] == NOW
    assert src["data_as_of"] == "2026-12-03"          # IU's offer: as of the day it was read
    assert src["quote"] == fact["quote"] and src["url"] == fact["url"]
    assert fact["used_in"] == ["time_model"]
    assert fact["owner"] == "model"
    # today's flat keys stay for the page builder
    for k in ("id", "field", "value", "quote", "source_id", "model", "url", "authority"):
        assert k in fact


def test_external_statement_names_publisher_and_date(tmp_path):
    fact, problems = _ext_fact(
        tmp_path, "<p>Ein Master dauert in der Regel 4 Semestern lang.</p><p>Stand: März 2025</p>",
        value="Master in 4 Semestern", stat=True)
    assert problems == [], problems
    assert fact["source"]["data_as_of"] == "März 2025"
    assert fact["source"]["publisher"] == "Kultusministerkonferenz"
    assert "laut Kultusministerkonferenz" in fact["statement"]
    assert "Stand März 2025" in fact["statement"]
    assert fact["owner"] == "independent"


def test_planted_statistic_without_date_is_rejected(tmp_path):
    fact, problems = _ext_fact(tmp_path, "<p>Ein Master dauert in der Regel 4 Semestern lang.</p>",
                               stat=True)
    assert fact is None
    assert any("data_as_of" in p for p in problems)


def test_planted_external_host_without_publisher_is_rejected(tmp_path):
    fact, problems = _ext_fact(
        tmp_path, "<p>Weiterführend ist ein Master in Psychologie möglich.</p>",
        value="Master in Psychologie", host="stat.example")
    assert fact is None
    assert any("publisher" in p for p in problems)


def test_external_fact_without_stand_claims_no_date(tmp_path):
    """No page date -> no 'Stand' in the sentence (the read day is not the data's date)."""
    fact, _ = _ext_fact(tmp_path, "<p>Weiterführend ist ein Master in Psychologie möglich.</p>",
                        value="Master in Psychologie")
    assert fact["source"]["data_as_of"] is None
    assert fact["statement"] == "Master in Psychologie (laut Kultusministerkonferenz)"
    assert fact["source"]["retrieved_at"] == NOW


def test_planted_stand_far_from_the_quote_does_not_count(tmp_path):
    far = "<p>" + "Andere Zeile. " * 80 + "</p><p>Stand: 2019</p>"
    fact, problems = _ext_fact(
        tmp_path, "<p>Ein Master dauert in der Regel 4 Semestern lang.</p>" + far, stat=True)
    assert fact is None and any("data_as_of" in p for p in problems)


# ---------------- helpers ----------------

@pytest.mark.parametrize("text,expected", [
    ("Stand: März 2025", "März 2025"),
    ("Daten Stand 31.12.2024 laut Statistik", "31.12.2024"),
    ("Stand: 2025", "2025"),
    ("Datenstand: 06/2025", "06/2025"),
    ("Kein Datum hier, nur 2025 als Zahl", None),
])
def test_data_as_of_reads_the_stand_line(text, expected):
    assert data_as_of(text) == expected


def test_used_in_reads_build_sections():
    assert used_in_for("degree", SECTIONS) == ["hero", "recognition"]
    assert used_in_for("nothing", SECTIONS) == []


def test_used_in_default_reads_repo_blueprint():
    """used_in comes from config/build.yaml, so the page builder and the facts agree."""
    cfg = yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))
    expected = [s["key"] for s in cfg["sections"] if "duration" in (s.get("fields") or [])]
    assert used_in_for("duration") == expected and expected


def test_brief_owner_and_publisher():
    pub = publisher_for("brief://brief-x", CFG)
    assert pub["publisher"] and pub["licence"]


def test_repo_config_names_a_publisher_for_every_tier_1_and_2_host():
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    assert hosts_without_publisher(cfg) == []


def hosts_without_publisher(cfg):
    hosts = [h for t in (1, 2) for h in (cfg["tiers"][t].get("domains") or [])]
    pubs = cfg.get("publishers") or {}
    return [h for h in hosts if not (pubs.get(h) or {}).get("publisher")
            or not (pubs.get(h) or {}).get("licence")]


def test_planted_host_without_publisher_is_caught():
    cfg = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["new.example"]}},
           "publishers": {"www.iu.de": {"publisher": "IU", "licence": "x"}}}
    assert hosts_without_publisher(cfg) == ["new.example"]


def test_record_fields_switched_off_proof(tmp_path):
    """record_fields is what adds the keys: without it, no statement (the test above is real)."""
    meta = {"role": "model", "url": "https://www.iu.de/a/", "fetched_at": NOW}
    out, problems = record_fields({"field": "duration", "value": "36 Monate", "quote": "q q q",
                                   "url": meta["url"], "authority": "iu"}, meta, "", CFG,
                                  sections=SECTIONS)
    assert problems == [] and out["statement"] == "36 Monate"

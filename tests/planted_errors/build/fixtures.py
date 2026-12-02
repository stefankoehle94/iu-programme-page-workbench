"""Shared fixtures for the Phase 4 page-build tests (tests/test_build_*.py).

Made-up programme "testprogramm", made-up facts, no network, no model calls.
Every helper returns fresh copies, so tests and planted errors can change them freely.
"""
import copy
import json
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[3]

PROGRAMME = {"slug": "testprogramm", "name": "Testprogramm", "degree": "B.A."}
ALLOWED = {"approved", "auto_accepted"}

GOOD_SRC = "src_iu-de_bachelor_testprogramm"
BLOCKED_SRC = "src_blog-example_x"
SOURCE_META = {
    GOOD_SRC: {"id": GOOD_SRC, "url": "https://www.iu.de/bachelor/testprogramm/", "tier": 1},
    # meta.json claims tier 1, but the host is blocked: the gate must go by the URL.
    BLOCKED_SRC: {"id": BLOCKED_SRC, "url": "https://blog.example/x/", "tier": 1},
}
SOURCES_CFG = {
    "tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": []}, 3: {"domains": []}},
    "blocked": {"domains": ["blog.example"]},
}
EMPTY_GLOSSARY = {"preferred": [], "forbidden": []}

QUESTION_SECTIONS = ["admission", "cost", "time_model", "recognition", "career"]

# Models given to build_page. The fake runner tells the agents apart by these names.
MODELS = {"writer": "fake-writer", "judge": "fake-judge", "reviser": "fake-reviser"}


def _fact(fid, field, value, quote, status, model=None, source_id=GOOD_SRC):
    return {"id": fid, "field": field, "value": value, "quote": quote, "source_id": source_id,
            "model": model, "risk": "high", "tier": 1, "programme": "testprogramm",
            "status": status}


def fact_doc() -> dict:
    """One fact per status, plus one approved fact from a blocked host."""
    return {"programme": "testprogramm", "facts": [
        _fact("f_deg", "degree", "B.A.",
              "Du schließt Dein Studium mit dem Bachelor of Arts (B.A.) ab.", "approved"),
        _fact("f_abitur", "admission_abitur", "Abitur oder Fachabitur",
              "Zugang mit Abitur oder Fachabitur.", "approved"),
        _fact("f_price_fern", "price", "359 €",
              "Das Fernstudium kostet 359 € im Monat.", "auto_accepted", "Fernstudium"),
        _fact("f_price_dual", "price", "699 €",
              "Im Dualen Studium zahlst Du 699 € im Monat.", "approved", "Duales Studium"),
        _fact("f_dur", "duration", "36, 48 oder 72 Monate",
              "Das Studium dauert 36, 48 oder 72 Monate.", "approved", "Fernstudium"),
        _fact("f_recog", "state_recognition", "staatlich anerkannt",
              "Der Abschluss ist staatlich anerkannt.", "approved"),
        _fact("f_career", "career_fields", "Beratung, Betreuung und Leitung in sozialen Einrichtungen",
              "Du arbeitest in Beratung, Betreuung und Leitung in sozialen Einrichtungen.", "approved"),
        _fact("f_nc", "nc", "ohne NC", "Es gibt keinen NC.", "needs_review"),
        _fact("f_conflict", "trial_month", "1 Monat",
              "Du testest 1 Monat lang.", "conflict"),
        _fact("f_rejected", "ects", "180 ECTS", "Das Studium umfasst 180 ECTS.", "rejected"),
        _fact("f_blocked", "accreditation", "akkreditiert",
              "Der Studiengang ist akkreditiert.", "approved", source_id=BLOCKED_SRC),
    ]}


def facts_by_id(doc=None) -> dict:
    return {f["id"]: f for f in (doc or fact_doc())["facts"]}


def make_sources(tmp_path: Path) -> dict:
    """Write tmp_path/<source_id>/meta.json for the good and the blocked host.

    Returns source_urls (source_id -> url), read back from the meta.json files.
    """
    for sid, meta in SOURCE_META.items():
        (tmp_path / sid).mkdir(parents=True, exist_ok=True)
        (tmp_path / sid / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return {d.name: json.loads((d / "meta.json").read_text(encoding="utf-8"))["url"]
            for d in sorted(tmp_path.iterdir()) if (d / "meta.json").exists()}


def build_cfg() -> dict:
    return yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))


def settings(**override) -> dict:
    s = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
    s.update(override)
    return s


# ---------- the known-good writer output and page ----------

def _s(text, fact_ids=None):
    return {"text": text, "type": "fact" if fact_ids else "framing", "fact_ids": list(fact_ids or [])}


def good_writer_output(title="Testprogramm studieren: Zugang, Kosten, Dauer") -> dict:
    """What a perfect writer returns for fact_doc(): no ids, no headings, no tables."""
    return {
        "title": title,
        "meta_description": "Alle wichtigen Infos zum Studium: Zugang, Kosten und Dauer. "
                            "Du siehst, was zu Dir passt.",
        "sections": [
            {"key": "hero", "sentences": [_s("Du schließt das Studium mit dem Abschluss B.A. ab.", ["f_deg"])]},
            {"key": "admission", "sentences": [_s("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]},
            {"key": "cost", "sentences": [_s("Hier siehst Du die Kosten."),
                                          _s("Das Fernstudium kostet 359 € im Monat.", ["f_price_fern"])]},
            {"key": "time_model", "sentences": [_s("Das Studium dauert 36, 48 oder 72 Monate.", ["f_dur"])]},
            {"key": "recognition", "sentences": [_s("Der Abschluss ist staatlich anerkannt.", ["f_recog"])]},
            {"key": "career", "sentences": [
                _s("Du kannst in sozialen Einrichtungen beraten, betreuen und leiten.", ["f_career"])]},
            {"key": "next_step", "sentences": [_s("Lies in Ruhe nach, was zu Dir passt.")]},
        ],
    }


def good_page() -> dict:
    """The page.json the code builds from good_writer_output() (ids, headings, tables, CTA)."""
    cfg = build_cfg()
    heading = {s["key"]: s["heading"] for s in cfg["sections"]}
    out, n = good_writer_output(), 0
    sections = []
    for sec in out["sections"]:
        sents = []
        for s in sec["sentences"]:
            n += 1
            sents.append({"id": f"s{n}", **s})
        sections.append({"key": sec["key"], "heading": heading[sec["key"]], "sentences": sents, "table": []})
    cost = next(s for s in sections if s["key"] == "cost")
    cost["table"] = [
        {"model": "Fernstudium", "field": "price", "label": "Preis pro Monat",
         "value": "359 €", "fact_id": "f_price_fern"},
        {"model": "Duales Studium", "field": "price", "label": "Preis pro Monat",
         "value": "699 €", "fact_id": "f_price_dual"},
    ]
    return {"programme": "testprogramm", "title": out["title"],
            "meta_description": out["meta_description"], "h1": "Testprogramm studieren",
            "sections": sections, "cta": dict(cfg["cta"])}


def sentence(page: dict, sid: str) -> dict:
    return next(s for sec in page["sections"] for s in sec["sentences"] if s["id"] == sid)


def edit_sentence(page: dict, sid: str, **changes) -> dict:
    """Copy of page with sentence `sid` changed (text, type, fact_ids)."""
    page = copy.deepcopy(page)
    sentence(page, sid).update(changes)
    return page


def fact_sentences(page: dict) -> list[dict]:
    return [s for sec in page["sections"] for s in sec["sentences"] if s["type"] == "fact"]


# ---------- judge answers ----------

def judge_ok(page: dict, overrides: dict | None = None, coverage="yes") -> dict:
    """Judge output for `page`: every fact sentence supported, framing ok, all questions covered."""
    overrides = overrides or {}
    sents = []
    for sec in page["sections"]:
        for s in sec["sentences"]:
            default = "supported" if s["type"] == "fact" else "framing_ok"
            sents.append({"id": s["id"], "verdict": overrides.get(s["id"], default), "reason": "ok"})
    return {"sentences": sents,
            "coverage": [{"section": k, "answer": coverage, "reason": "ok"} for k in QUESTION_SECTIONS]}


# ---------- html tampering (for the CTA planted errors) ----------

def remove_cta(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(attrs={"data-cta": "primary"}):
        tag.decompose()
    return str(soup)


def duplicate_cta(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find(attrs={"data-cta": "primary"})
    tag.insert_after(copy.copy(tag))
    return str(soup)

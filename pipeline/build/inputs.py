"""What the writer may use: only facts with an allowed status, grouped by page section.

A section field with no usable fact is a gap. Gaps go to the report, never onto the page.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from pipeline.facts import load_fields

ROOT = Path(__file__).resolve().parents[2]
BUILD_CFG = ROOT / "config" / "build.yaml"


def load_build_config(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or BUILD_CFG).read_text(encoding="utf-8"))


def usable_facts(fact_doc: dict, allowed: set) -> list[dict]:
    """Facts whose status is allowed on a page (approved / auto_accepted by default)."""
    return [f for f in fact_doc.get("facts") or [] if f.get("status") in allowed]


def page_gaps(usable: list[dict], sections: list[dict]) -> list[dict]:
    """One entry per section field that has no usable fact."""
    present = {f["field"] for f in usable}
    return [{"field": field, "section": s["key"],
             "reason": "no fact with an allowed status"}
            for s in sections for field in s.get("fields") or [] if field not in present]


def _brief(f: dict) -> dict:
    """The quote is the evidence. The value (the extractor's summary) can say more than the
    quote, so it never reaches the writer, reviser or judge (first real run, 2026-12-02)."""
    return {"id": f["id"], "field": f["field"], "model": f.get("model"), "quote": f["quote"]}


HEAD_TARGETS = {"title", "h1", "meta", "head"}
SECTION_TARGETS = {"section", "heading", "cta"}


def keyword_plan(keyword_map: dict | None, usable: list[dict], sections: list[dict]) -> dict:
    """Which approved keywords go where. A keyword never adds a claim: a must_appear keyword
    whose section has no usable fact is skipped ("no fact") and reported, never written around."""
    plan = {"head": [], "sections": {}, "faq_questions": [], "skipped": []}
    have = {f["field"] for f in usable}
    with_facts = {s["key"] for s in sections if have & set(s.get("fields") or [])}
    entries = sorted((keyword_map or {}).get("keywords") or [],
                     key=lambda k: (k.get("priority") != "primary", not k.get("must_appear")))
    for k in entries:
        kw, target, sec = k.get("keyword", ""), k.get("target"), k.get("section")
        if not kw.strip():
            continue
        if target in HEAD_TARGETS or sec == "head":
            plan["head"].append(kw)
        elif target == "faq" and sec is None:          # a general question: any fact may answer
            if usable:
                plan["faq_questions"].append(kw)
            elif k.get("must_appear"):
                plan["skipped"].append({"keyword": kw, "target": target, "section": None,
                                        "reason": "no fact: no usable fact at all"})
        elif target == "faq" or target in SECTION_TARGETS or sec:
            if sec in with_facts:
                (plan["faq_questions"] if target == "faq"
                 else plan["sections"].setdefault(sec, [])).append(kw)
            elif k.get("must_appear"):
                plan["skipped"].append({"keyword": kw, "target": target, "section": sec,
                                        "reason": f"no fact: section {sec!r} has no usable fact"})
    return plan


def writer_input(programme: dict, usable: list[dict], sections: list[dict],
                 keyword_plan: dict | None = None) -> dict:
    """The writer's whole world: programme name and, per section, its usable facts (plus the
    keyword plan when there is one)."""
    out = {"programme": programme["name"],
           "sections": [{"key": s["key"], "heading": s.get("heading"),
                         "facts": [_brief(f) for f in usable
                                   if f["field"] in (s.get("fields") or [])]}
                        for s in sections]}
    if keyword_plan is not None:
        out["keywords"] = {"head": list(keyword_plan["head"])}
        out["faq_questions"] = list(keyword_plan["faq_questions"])
        for s in out["sections"]:
            s["keywords"] = list(keyword_plan["sections"].get(s["key"], []))
    return out


def field_labels(fields: list[dict] | None = None) -> dict[str, str]:
    """Every fact field → its label (config/fact_fields.yaml)."""
    return {f["key"]: f["label"] for f in (fields or load_fields())}


def model_fields(fields: list[dict] | None = None) -> dict[str, str]:
    """Fields that differ per study model (scope: model) → their label."""
    return {f["key"]: f["label"] for f in (fields or load_fields()) if f["scope"] == "model"}

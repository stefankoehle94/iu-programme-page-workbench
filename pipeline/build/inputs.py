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


def writer_input(programme: dict, usable: list[dict], sections: list[dict]) -> dict:
    """The writer's whole world: programme name and, per section, its usable facts."""
    return {"programme": programme["name"],
            "sections": [{"key": s["key"], "heading": s.get("heading"),
                          "facts": [_brief(f) for f in usable
                                    if f["field"] in (s.get("fields") or [])]}
                         for s in sections]}


def model_fields(fields: list[dict] | None = None) -> dict[str, str]:
    """Fields that differ per study model (scope: model) → their label."""
    return {f["key"]: f["label"] for f in (fields or load_fields()) if f["scope"] == "model"}

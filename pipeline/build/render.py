"""Page dict → static HTML (Jinja2 + one CSS file). Every claim carries its fact ids and a
hover with the fact's value, quote and source URL, so the page itself shows traceability."""
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
CTA_SECTION = "next_step"


def _tooltip(ids: list[str], facts_by_id: dict, source_urls: dict) -> str:
    parts = []
    for i in ids:
        f = facts_by_id.get(i)
        if f is None:
            parts.append(f"{i}: unknown fact")
            continue
        parts.append(f"{f['value']} — „{f['quote']}“ — "
                     f"{source_urls.get(f.get('source_id'), f.get('source_id', ''))}")
    return " | ".join(parts)


def _table(rows: list[dict], facts_by_id: dict, source_urls: dict) -> tuple[list, list]:
    """Flat table rows (model, field, label, value, fact_id) → columns + one row per model."""
    columns, models = [], []
    for r in rows:
        if r["field"] not in [c["field"] for c in columns]:
            columns.append({"field": r["field"], "label": r.get("label", r["field"])})
        if r["model"] not in models:
            models.append(r["model"])
    out = []
    for m in models:
        cells = []
        for c in columns:
            hit = next((r for r in rows if r["model"] == m and r["field"] == c["field"]), None)
            cells.append(None if hit is None else {
                "value": hit["value"], "fact_id": hit["fact_id"],
                "tooltip": _tooltip([hit["fact_id"]], facts_by_id, source_urls)})
        out.append({"model": m, "cells": cells,
                    "fact_ids": [c["fact_id"] for c in cells if c]})
    return columns, out


def render(page: dict, facts_by_id: dict, source_urls: dict) -> str:
    env = Environment(loader=FileSystemLoader(TEMPLATES),
                      autoescape=select_autoescape(["html", "j2"]))
    sections = []
    for s in page.get("sections") or []:
        sentences = [{**c, "tooltip": _tooltip(c.get("fact_ids") or [], facts_by_id, source_urls)}
                     for c in s.get("sentences") or []]
        table = s.get("table") or []
        if not sentences and not table and s["key"] != CTA_SECTION:
            continue
        columns, rows = _table(table, facts_by_id, source_urls)
        sections.append({"key": s["key"], "heading": s.get("heading"), "sentences": sentences,
                         "table": bool(table), "columns": columns, "rows": rows})
    if CTA_SECTION not in [s["key"] for s in sections]:
        sections.append({"key": CTA_SECTION, "heading": None, "sentences": [],
                         "table": False, "columns": [], "rows": []})
    css = (TEMPLATES / "page.css").read_text(encoding="utf-8")
    return env.get_template("programme.html.j2").render(
        page=page, sections=sections, css=css, cta_section=CTA_SECTION,
        h1_tooltip=_tooltip(page.get("h1_fact_ids") or [], facts_by_id, source_urls))

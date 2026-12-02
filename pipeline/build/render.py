"""Page dict → static HTML (Jinja2 + one CSS file). Claims carry their fact ids as invisible
data attributes only: no quotes, sources or footnotes on the page (Stefan 2026-12-02). The
proof trail lives in report.json (`trace`) for the workbench."""
from __future__ import annotations

import re

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
CTA_SECTION = "next_step"


def cited_in_order(page: dict) -> list[str]:
    """Fact ids by first appearance: H1, fact box, sentences in page order, table rows."""
    ids = list(page.get("h1_fact_ids") or [])
    ids += [e["fact_id"] for e in page.get("fact_box") or []]
    ids += [fid for sec in page.get("sections") or [] for s in sec.get("sentences") or []
            for fid in s.get("fact_ids") or []]
    ids += [row["fact_id"] for sec in page.get("sections") or [] for row in sec.get("table") or []]
    return list(dict.fromkeys(ids))


def _table(rows: list[dict]) -> tuple[list, list]:
    """Flat table rows (model, field, label, value, fact_id) → columns + one row per model."""
    columns, models = [], []
    for r in rows:
        if r["field"] not in [c["field"] for c in columns]:
            columns.append({"field": r["field"], "label": r.get("label", r["field"])})
        if r["model"] not in models:
            models.append(r["model"])
    out = []
    for m in models:
        cells = [next((r for r in rows if r["model"] == m and r["field"] == c["field"]), None)
                 for c in columns]
        out.append({"model": m, "cells": cells, "fact_ids": [c["fact_id"] for c in cells if c]})
    return columns, out


def _box_rows(box: list[dict]) -> list[dict]:
    """Fact box entries grouped by field: one tile per field, one value per study model."""
    rows = []
    for e in box:
        if not rows or rows[-1]["field"] != e["field"]:
            rows.append({"field": e["field"], "label": e["label"], "values": []})
        rows[-1]["values"].append(e)
    return rows


def render(page: dict, facts_by_id: dict | None = None, source_urls: dict | None = None,
           source_info: dict | None = None, build_cfg: dict | None = None) -> str:
    """facts_by_id / source_urls / source_info are kept in the signature for callers; the page
    itself shows no proof, so render no longer needs them."""
    from pipeline.build.inputs import load_build_config
    env = Environment(loader=FileSystemLoader(TEMPLATES),
                      autoescape=select_autoescape(["html", "j2"]))
    build_cfg = build_cfg or load_build_config()
    sections = []
    for s in page.get("sections") or []:
        sentences = s.get("sentences") or []
        table = s.get("table") or []
        if not sentences and not table and s["key"] != CTA_SECTION:
            continue
        columns, rows = _table(table)
        by_id = {c["id"]: c for c in sentences}
        faq = [{"question": q["question"], "answer": [by_id[i] for i in q["sentence_ids"] if i in by_id]}
               for q in s.get("faq") or []]
        if s["key"] == "faq" and not faq:
            continue
        sections.append({"key": s["key"], "heading": s.get("heading"), "sentences": sentences,
                         "table": bool(table), "columns": columns, "rows": rows, "faq": faq})
    if CTA_SECTION not in [s["key"] for s in sections]:
        sections.append({"key": CTA_SECTION, "heading": None, "sentences": [],
                         "table": False, "columns": [], "rows": []})
    if "hero" not in [s["key"] for s in sections]:         # the hero always holds the H1
        sections.insert(0, {"key": "hero", "heading": None, "sentences": [],
                            "table": False, "columns": [], "rows": []})
    if page.get("fact_box"):
        sections.insert(1, {"key": "fact_box", "heading": (build_cfg.get("fact_box") or {})
                            .get("heading", "Kurz und knapp"), "box": _box_rows(page["fact_box"])})
    for i, s in enumerate(sections):                       # IU section themes: hero gray, alternate
        s["theme"] = "gray" if i % 2 == 0 else "white"
    css = (TEMPLATES / "page.css").read_text(encoding="utf-8")
    html = env.get_template("programme.html.j2").render(page=page, sections=sections, css=css,
                                                        cta_section=CTA_SECTION)
    if page.get("links"):
        html = _links_section(html, page["links"])
    return _tracking_ids(html, page.get("meta")) if page.get("meta") else html


def _links_section(html: str, links: list[dict]) -> str:
    """'Mehr zu diesem Studiengang': the links to the other pages of the tree, above the
    footer, with the page's existing section markup (engineering call 2026-12-02, Control:
    option A; the user can change it)."""
    from html import escape
    items = "".join(f'<li><a data-link="{escape(l["target"])}" href="{escape(l["href"])}">'
                    f'{escape(l["label"])}</a></li>' for l in links)
    block = ('<section id="more" class="more" data-section="more" data-theme="white">'
             '<div class="container"><div><div><span class="label">Mehr</span>'
             '<h2>Mehr zu diesem Studiengang</h2><div class="measure"><ul>'
             f"{items}</ul></div></div></div></div></section>\n")
    i = html.rfind("</main>")
    return html[:i] + block + html[i:] if i >= 0 else html + block


PROTECTED = re.compile(r"(<!--.*?-->|<style\b.*?</style>|<script\b.*?</script>)",
                       re.S | re.I)


def _tracking_ids(html: str, meta: dict) -> str:
    """Tracking IDs for a page built from a request (HANDOVER_UPDATE_01 §3.2), the same on every
    page type and shape so they can be A/B tested: data-page-type / data-shape /
    data-request-id on <main> (else <body>), data-block-id per section, data-cta-id on the
    primary CTA. Text insertion into real tags only (comments, <style>, <script> untouched),
    so the rest of the html stays byte-identical."""
    from html import escape
    attrs = (f' data-page-type="{escape(meta.get("page_type") or "")}"'
             f' data-shape="{escape(meta.get("shape") or "layered")}"'
             f' data-request-id="{escape(meta.get("request_id") or "")}"')
    cta = f' data-cta-id="{escape(meta.get("next_step") or "")}"'
    parts = PROTECTED.split(html)              # odd indexes = protected chunks
    open_parts = [p for i, p in enumerate(parts) if i % 2 == 0]
    tag = "main" if any(re.search(r"<main[\s>]", p) for p in open_parts) else "body"
    placed = False
    for i in range(0, len(parts), 2):
        p = parts[i]
        if not placed and re.search(rf"<{tag}(?=[\s>])", p):
            p = re.sub(rf"<{tag}(?=[\s>])", f"<{tag}{attrs}", p, count=1)
            placed = True
        p = re.sub(r'(<[a-zA-Z][^<>]*?\sdata-section="([^"]*)")', r'\1 data-block-id="\2"', p)
        p = re.sub(r'(<[a-zA-Z][^<>]*?\sdata-cta="primary")', rf"\1{cta}", p)
        parts[i] = p
    return "".join(parts)

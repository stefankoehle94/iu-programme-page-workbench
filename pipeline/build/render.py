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


def picture_slots(programme, root=ROOT):
    """Programme pictures for the template, read at render time (pipeline/images/reuse)."""
    from pipeline.images.reuse import picture_slots as slots
    return slots(programme, root)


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


def _mock_note() -> str:
    """What the lead form says while the lead adapter is a mock (config/settings.yaml leads)."""
    import yaml
    st = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8")) or {}
    if ((st.get("leads") or {}).get("adapter") or "mock") == "mock":
        return "Testformular: Deine Angaben bleiben auf diesem Rechner."
    return ""


def _has_block(page: dict, key: str) -> bool:
    """A basics section shows even without sentences when its code-built block has content."""
    it = page.get("interactive") or {}
    return {"why": bool(page.get("role_cards")),
            "models": bool(page.get("model_cards") or it.get("questions") or it.get("rows")),
            "cost_time": bool((page.get("cost_time") or {}).get("rows")),
            "lead": True,                       # the form shows even when no fact lists its contents
            "contact": bool(page.get("contact"))}.get(key, False)


def seo_ld_json(page: dict, build_cfg: dict) -> list[str]:
    from pipeline.build.seo import ld_json
    return ld_json(page, build_cfg)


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
        has_block = "hero" in page and _has_block(page, s["key"])
        if not sentences and not table and not has_block \
                and s["key"] != (build_cfg.get("end_section") or CTA_SECTION):
            continue
        columns, rows = _table(table)
        by_id = {c["id"]: c for c in sentences}
        faq = [{"question": q["question"], "answer": [by_id[i] for i in q["sentence_ids"] if i in by_id]}
               for q in s.get("faq") or []]
        if s["key"] == "faq" and not faq:
            continue
        sections.append({"key": s["key"], "heading": s.get("heading"), "sentences": sentences,
                         "table": bool(table), "columns": columns, "rows": rows, "faq": faq,
                         "blocks": s.get("blocks") or []})
    end = build_cfg.get("end_section") or CTA_SECTION
    if end not in [s["key"] for s in sections]:
        sections.append({"key": end, "heading": None, "sentences": [],
                         "table": False, "columns": [], "rows": []})
    if "hero" not in [s["key"] for s in sections]:         # the hero always holds the H1
        sections.insert(0, {"key": "hero", "heading": None, "sentences": [],
                            "table": False, "columns": [], "rows": []})
    if page.get("fact_box") and (build_cfg.get("fact_box") or {}).get("show", True):
        sections.insert(1, {"key": "fact_box", "heading": (build_cfg.get("fact_box") or {})
                            .get("heading", "Kurz und knapp"), "box": _box_rows(page["fact_box"])})
    for i, s in enumerate(sections):                       # IU section themes: hero gray, alternate
        s["theme"] = "gray" if i % 2 == 0 else "white"
    css = (TEMPLATES / "page.css").read_text(encoding="utf-8")
    places = (build_cfg.get("cta") or {}).get("places") or ["hero"]
    html = env.get_template("programme.html.j2").render(page=page, sections=sections, css=css,
                                                        cta_section=end,
                                                        cta_places=[p for p in places if p != "hero"],
                                                        cta_in_hero="hero" in places,
                                                        mock_note=_mock_note(),
                                                        ld_json=seo_ld_json(page, build_cfg),
                                                        pictures=picture_slots(page.get("programme"),
                                                                               ROOT))
    return html.replace("<!--STAND-->", _stand_line(page, html, build_cfg))


def _stand_line(page: dict, html: str, build_cfg: dict) -> str:
    """S3 (guideline update 2026-12-04): „Stand der Angaben: <Monat Jahr> · IU“ from the newest
    check date of the facts this page cites; nothing when none is dated."""
    from html import escape
    from pipeline.build.guide_checks import cited_ids, stand_text
    dates = ((page.get("seo") or {}).get("dates") or {})
    text = stand_text([dates.get(i) for i in cited_ids(html)],
                      (build_cfg.get("institution") or {}).get("name") or "")
    return f'<p class="stand" data-stand>{escape(text)}</p>' if text else ""

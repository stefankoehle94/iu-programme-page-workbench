"""Page section reader: facts read by rule from the structure of IU's own pages.

Why (2026-12-02): the variant pages of a programme (e.g. 8 specialisations of one programme)
came out nearly identical because each variant's own course plan and career roles were never
extracted: the LLM extractor proposed `contents` on 2 of 8 variants only. The user: the
pipeline must scale to any programme and maintain pages by itself, so these lines are read by
rule from the page's own markup (config/fact_fields.yaml `page_sections`), never hand-picked
and never with programme names in code or config.

Kinds:
  course_table  one `contents` proposal per module row of each course-plan accordion item
                whose heading matches `item_heading` ("1. Semester", "Wahlpflichtmodule").
                A page whose section holds only other items (a study-model page lists one
                plan per variant) is not read: those modules belong to the variants.
  accordion     one proposal per accordion item: value = its heading, quote = its text
                (career roles: IU's own description of the specialisation, the user's rule
                "Allow, clearly framed"; never a job-market fact, never career_fields).

Every proposal still passes pipeline.facts.validate_fact (quote word for word, heading word
for word, marketing, outside-world words, scope). section_coverage reports per page whether a
section was read: never "ok" with nothing kept.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from pipeline.fetch import tier_for

ROOT = Path(__file__).resolve().parent.parent
FIELDS_PATH = ROOT / "config" / "fact_fields.yaml"
KINDS = ("course_table", "accordion")
IU_ROLES = ("hub", "model", "variant")
NOT_RUN_REASON = {
    "variant": "several course plans on this page (e.g. one per ECTS option); not read, "
               "because a module would not say which plan it belongs to",
    "default": "several course plans on this page; read from each variant's own page"}
UNREAD_REASON = ("the section is on the page, but its markup is not a known item list "
                 "(accordion items); nothing was read")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def load_section_rules(path: Path | None = None) -> list[dict]:
    """The page_sections rules, checked: known kind, a section id, a known IU field."""
    data = yaml.safe_load(Path(path or FIELDS_PATH).read_text(encoding="utf-8")) or {}
    fields = {f["key"]: f for f in data.get("fields") or []}
    rules = data.get("page_sections") or []
    for r in rules:
        if r.get("kind") not in KINDS:
            raise ValueError(f"page_sections: unknown kind {r.get('kind')!r} (allowed: {KINDS})")
        if not r.get("section_id"):
            raise ValueError(f"page_sections: rule for {r.get('field')!r} has no section_id")
        field = fields.get(r.get("field"))
        if field is None:
            raise ValueError(f"page_sections: unknown field {r.get('field')!r}")
        if field.get("authority") == "external":
            raise ValueError(f"page_sections: {r['field']!r} is an outside-world field; IU's "
                             "own pages never prove it, so no section rule may fill it")
        if r["kind"] == "course_table":
            re.compile(r.get("item_heading") or "")
    return rules


def rule_only_fields(rules: list[dict] | None = None) -> set[str]:
    """Fields read only by rule (llm: false): the LLM extractor is not asked for them."""
    return {r["field"] for r in (rules if rules is not None else load_section_rules())
            if r.get("llm") is False}


def _sources_cfg() -> dict:
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8")) or {}


def _soup(d: Path):
    from bs4 import BeautifulSoup
    p = d / "snapshot.html"
    if not p.exists():
        return None
    soup = BeautifulSoup(p.read_text(encoding="utf-8"), "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return soup


def _items(section):
    return section.select('[data-slot="accordion-item"]')


def _heading(item) -> str:
    h = item.find(["h2", "h3", "h4"])
    return _norm(h.get_text(" ", strip=True)) if h else ""


def _course_rows(item, heading: str) -> list[dict]:
    out, group = [], heading
    for tr in item.select("tr"):
        cells = tr.find_all("td")
        if len(cells) == 1:                       # colspan row: empty or an elective group title
            title = _norm(cells[0].get_text(" ", strip=True))
            if title:
                group = f"{heading} / {title}"
            continue
        if len(cells) != 2:                       # header row (th) or anything else
            continue
        title, ects = (_norm(c.get_text(" ", strip=True)) for c in cells)
        if not title or not re.fullmatch(r"\d+", ects):
            continue
        out.append({"title": title, "ects": int(ects), "group": group,
                    "elective": heading.lower().startswith("wahlpflicht")})
    return out


def _read(rule: dict, soup) -> tuple[list[dict], bool, bool]:
    """(items, section_has_other_items, section_has_text) for one rule on one page."""
    items, other, present = [], False, False
    for section in soup.find_all(id=rule["section_id"]):
        present = present or bool(_norm(section.get_text(" ", strip=True)))
        for item in _items(section):
            heading = _heading(item)
            if rule["kind"] == "course_table":
                if not re.search(rule.get("item_heading") or "", heading):
                    other = True
                    continue
                items += [{"kind": "module", **row} for row in _course_rows(item, heading)]
            else:
                content = item.select_one('[data-slot="accordion-content"]')
                text = _norm(content.get_text(" ", strip=True)) if content else ""
                if heading and text:
                    items.append({"kind": "entry", "title": heading, "text": text})
    return items, other, present


def _pages(programme: str, sources_dir: Path, source_ids=None):
    base = Path(sources_dir)
    for d in sorted(base.iterdir()) if base.exists() else []:
        m = d / "meta.json"
        if not m.exists() or (source_ids is not None and d.name not in source_ids):
            continue
        meta = json.loads(m.read_text(encoding="utf-8"))
        if meta.get("role") in IU_ROLES and meta.get("programme") == programme \
                and str(meta.get("url", "")).startswith("https://") \
                and tier_for(meta["url"], _sources_cfg()) == 1:      # IU's own pages only
            yield d, meta


def _raw(rule: dict, sid: str, it: dict) -> dict:
    by = f"rule:section:{rule['section_id']}"
    if it["kind"] == "module":
        return {"field": rule["field"], "value": it["title"], "quote": f"{it['title']} {it['ects']}",
                "model": None, "source_id": sid, "proposed_by": by,
                "item": {"group": it["group"], "ects": it["ects"], "elective": it["elective"]}}
    return {"field": rule["field"], "value": it["title"], "heading": it["title"],
            "quote": it["text"], "model": None, "source_id": sid, "proposed_by": by}


def section_raws(programme: str, sources_dir: Path, source_ids=None,
                 rules: list[dict] | None = None) -> list[dict]:
    """Proposals read by rule from the programme's own IU pages (hub, models, variants)."""
    rules = load_section_rules() if rules is None else rules
    out = []
    for d, _meta in _pages(programme, sources_dir, source_ids):
        soup = _soup(d)
        if soup is None:
            continue
        for rule in rules:
            items, _other, _present = _read(rule, soup)
            out += [_raw(rule, d.name, it) for it in items]
    return out


def section_coverage(programme: str, raws: list[dict], doc: dict, sources_dir: Path,
                     source_ids=None, rules: list[dict] | None = None) -> list[dict]:
    """Per IU page and rule: how many items the page has and how many became facts.
    ok = facts kept · missing = items found, none kept (with the rejection reasons) ·
    not_run = several course plans on this page · unread = the section is there, but in a
    markup the rule does not know (never shown as absent) · absent = no such section."""
    rules = load_section_rules() if rules is None else rules
    from pipeline.facts import page_layer
    out = []
    for d, meta in _pages(programme, sources_dir, source_ids):
        soup = _soup(d)
        for rule in rules:
            by = f"rule:section:{rule['section_id']}"
            items, other, present = _read(rule, soup) if soup is not None else ([], False, False)
            kept = sum(1 for f in doc.get("facts") or []
                       if f.get("source_id") == d.name and f.get("field") == rule["field"]
                       and f.get("proposed_by") == by and not f.get("not_refound")
                       and f.get("status") in (None, "auto_accepted", "approved"))
            entry = {"source_id": d.name, "scope": page_layer(meta)[1],
                     "section": rule["section_id"], "field": rule["field"],
                     "found": len(items), "kept": kept}
            if kept:
                entry["status"] = "ok"
            elif items:
                entry["status"] = "missing"
                entry["reasons"] = [p for r in doc.get("rejected") or []
                                    if (r.get("raw") or {}).get("source_id") == d.name
                                    and (r.get("raw") or {}).get("field") == rule["field"]
                                    for p in r.get("problems", [])][:3] \
                    or ["no proposal survived; nothing was rejected (check the merge)"]
            elif other:
                entry["status"], entry["reason"] = "not_run", NOT_RUN_REASON.get(
                    meta.get("role"), NOT_RUN_REASON["default"])
            elif present:
                entry["status"], entry["reason"] = "unread", UNREAD_REASON
            else:
                entry["status"] = "absent"
            out.append(entry)
    return out

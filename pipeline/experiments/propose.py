"""Flow proposals from verified blocks only (Handover §6.2 steps 3–4).

STAND-IN for Phase 6 (DRAFT, 2026-12-02): a proposal moves one existing section of the default
page directly under the hero, for the entry intent with the lowest CTA rate. Text, facts,
tables, hero, title and the one CTA stay identical; the gates re-run on every proposal.
Click data chooses only the order, never wording, so the loop cannot learn pressure tactics.
"""
from __future__ import annotations

import copy
import json

from pipeline.build import gates
from pipeline.checks import text
from pipeline.checks.text import CheckResult

FIRST, LAST = "hero", "next_step"


def _keys(page: dict) -> list[str]:
    return [s["key"] for s in page.get("sections") or []]


def _has_content(section: dict) -> bool:
    return bool(section.get("sentences") or section.get("table"))


def _first_after_hero(page: dict) -> str | None:
    rest = [k for k in _keys(page) if k != FIRST]
    return rest[0] if rest else None


def weak_spot(intent_rates: dict, intent_sections: dict, page: dict,
              min_views: int) -> dict | None:
    sections = {s["key"]: s for s in (page or {}).get("sections") or []}
    first = _first_after_hero(page or {})
    candidates = []
    for intent, section in (intent_sections or {}).items():
        r = (intent_rates or {}).get(intent)
        sec = sections.get(section)
        if (r is None or r["views"] < min_views or sec is None or not _has_content(sec)
                or section == first or section in (FIRST, LAST)):
            continue
        candidates.append((r["cta_rate"], intent, section, r["views"]))
    if not candidates:
        return None
    rate, intent, section, views = min(candidates)
    return {"intent": intent, "section": section, "cta_rate": rate, "views": views,
            "reason": f"Entry intent '{intent}' has the lowest CTA rate ({rate:.1%} of {views} "
                      f"views). Its own question is answered in section '{section}', which is "
                      f"not near the top, so the proposal moves it to the top, directly after the hero block "
                      f"(hero and fact box)."}


def reorder(page: dict, section: str) -> dict:
    keys = _keys(page)
    if section not in keys or section in (FIRST, LAST):
        raise ValueError(f"cannot move section {section!r}")
    out = copy.deepcopy(page)
    by_key = {s["key"]: s for s in out["sections"]}
    rest = [k for k in keys if k not in (FIRST, LAST, section)]
    order = ([FIRST] if FIRST in keys else []) + [section] + rest + ([LAST] if LAST in keys else [])
    out["sections"] = [by_key[k] for k in order]
    return out


def _core(page: dict) -> dict:
    """Everything a reader sees, minus the section order: sentences with the section they sit
    in, table rows, headings, h1 (and its facts), title, meta description, CTA."""
    sentences, rows, headings = [], [], {}
    for sec in page.get("sections") or []:
        headings[sec["key"]] = sec.get("heading")
        for s in sec.get("sentences") or []:
            sentences.append(json.dumps([sec["key"], s.get("id"), s.get("text"),
                                         sorted(s.get("fact_ids") or [])], ensure_ascii=False))
        for r in sec.get("table") or []:
            rows.append(json.dumps([sec["key"], r], sort_keys=True, ensure_ascii=False))
    return {"sentences": sorted(sentences), "table": sorted(rows),
            "headings": json.dumps(headings, sort_keys=True, ensure_ascii=False),
            "h1_fact_ids": json.dumps(sorted(page.get("h1_fact_ids") or [])),
            **{k: json.dumps(page.get(k), sort_keys=True, ensure_ascii=False)
               for k in ("h1", "title", "meta_description", "cta")}}


SINGLE = ("headings", "h1", "h1_fact_ids", "title", "meta_description", "cta")


def check_same_core_facts(default_page: dict | None, variant_page: dict | None) -> CheckResult:
    """Gate: the variant says exactly what the default says, only in another section order.
    Hero stays first and the CTA section last."""
    if not default_page or not variant_page:
        which = "default page" if not default_page else "variant page"
        return CheckResult("same_core_facts", "gate", False, None, [f"not run: no {which}"])
    a, b = _core(default_page), _core(variant_page)
    issues = []
    for part in ("sentences", "table"):
        gone, new = sorted(set(a[part]) - set(b[part])), sorted(set(b[part]) - set(a[part]))
        issues += [f"{part}: missing in variant: {x}" for x in gone]
        issues += [f"{part}: new in variant: {x}" for x in new]
        if not gone and not new and a[part] != b[part]:
            issues.append(f"{part}: a line was added or dropped twice")
    issues += [f"{k} differs: {a[k]} → {b[k]}" for k in SINGLE if a[k] != b[k]]
    ka, kb = _keys(default_page), _keys(variant_page)
    if ka[:1] == [FIRST] and kb[:1] != [FIRST]:
        issues.append("order: hero is not first in the variant")
    if ka[-1:] == [LAST] and kb[-1:] != [LAST]:
        issues.append("order: next_step (CTA) is not last in the variant")
    return CheckResult("same_core_facts", "gate", not issues, None, issues)


def run_proposal_gates(default_page, variant_page, html, facts_by_id, allowed, source_urls,
                       sources_cfg, rules) -> list[CheckResult]:
    variant = variant_page or {}
    return [check_same_core_facts(default_page, variant_page),
            gates.check_facts_allowed(variant, facts_by_id, allowed, source_urls, sources_cfg),
            gates.check_numbers(variant, facts_by_id),
            text.check_du(html or "", rules), text.check_one_primary_cta(html or "", rules),
            text.check_pressure(html or "", rules)]

"""Coded gates for a built page (docs/verification_rubric.md §2). Code decides, no judgement.

claims_cited     every fact sentence cites ≥ 1 fact id (and the judge saw no hidden claim)
facts_allowed    every cited id exists, has an allowed status, and its source host isn't blocked
numbers_in_facts every number in a sentence appears in the quote of a fact it cites
no_unsupported   the judge found no unsupported sentence (Stefan 2026-12-02: always blocks)
plus the text gates on the rendered HTML: du, one_primary_cta, no_pressure, glossary.
"""
from __future__ import annotations

import re

from pipeline.checks.text import (CheckResult, check_du, check_glossary, check_one_primary_cta,
                                  check_pressure, load_glossary, load_rules)
from pipeline.fetch import tier_for

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _sentences(page: dict) -> list[dict]:
    return [s for sec in page.get("sections") or [] for s in sec.get("sentences") or []]


def _verdicts(judge: dict | None) -> dict[str, str]:
    return {v["id"]: v["verdict"] for v in (judge or {}).get("sentences") or []}


def check_claims_cited(page: dict, judge: dict | None = None) -> CheckResult:
    issues = [f"{s['id']}: fact sentence cites no fact: '{s['text']}'"
              for s in _sentences(page) if s.get("type") != "framing" and not s.get("fact_ids")]
    texts = {s["id"]: s["text"] for s in _sentences(page)}
    texts.update({"title": page.get("title", ""), "meta_description": page.get("meta_description", "")})
    issues += [f"{i}: framing text carries a claim (judge): '{texts.get(i, '')}'"
               for i, v in _verdicts(judge).items() if v == "framing_has_claim"]
    return CheckResult("claims_cited", "gate", not issues, None, issues)


def _fact_problem(fid: str, facts_by_id: dict, allowed: set, source_urls: dict,
                  sources_cfg: dict) -> str | None:
    fact = facts_by_id.get(fid)
    if fact is None:
        return f"{fid}: unknown fact id"
    if fact.get("status") not in allowed:
        return f"{fid}: status '{fact.get('status')}' is not allowed on a page"
    url = source_urls.get(fact.get("source_id"))
    if not url:
        return f"{fid}: source {fact.get('source_id')!r} has no known URL"
    if tier_for(url, sources_cfg) == "blocked":
        return f"{fid}: source host is blocked or unknown: {url}"
    return None


def check_facts_allowed(page: dict, facts_by_id: dict, allowed: set, source_urls: dict,
                        sources_cfg: dict) -> CheckResult:
    cited = [(s["id"], fid) for s in _sentences(page) for fid in s.get("fact_ids") or []]
    cited += [("h1", fid) for fid in page.get("h1_fact_ids") or []]
    cited += [(f"table {sec['key']}", row.get("fact_id"))
              for sec in page.get("sections") or [] for row in sec.get("table") or []]
    issues = []
    for where, fid in cited:
        problem = _fact_problem(fid, facts_by_id, allowed, source_urls, sources_cfg)
        if problem:
            issues.append(f"{where}: {problem}")
    return CheckResult("facts_allowed", "gate", not issues, None, issues)


def check_numbers(page: dict, facts_by_id: dict) -> CheckResult:
    issues, hits = [], []
    for s in _sentences(page):
        known = {n for fid in s.get("fact_ids") or []
                 for n in NUMBER.findall(str((facts_by_id.get(fid) or {}).get("quote", "")))}
        missing = [n for n in NUMBER.findall(s["text"]) if n not in known]
        if missing:
            issues.append(f"{s['id']}: number(s) {', '.join(missing)} not in the cited facts: "
                          f"'{s['text']}'")
            hits += [n for n in missing if n not in hits]
    # title and meta description cite nothing themselves: their numbers must come from a
    # fact cited somewhere on the page
    page_ids = ({fid for s in _sentences(page) for fid in s.get("fact_ids") or []}
                | {row.get("fact_id") for sec in page.get("sections") or [] for row in sec.get("table") or []}
                | set(page.get("h1_fact_ids") or []))
    on_page = {n for fid in page_ids
               for n in NUMBER.findall(str((facts_by_id.get(fid) or {}).get("quote", "")))}
    for key in ("title", "meta_description"):
        missing = [n for n in NUMBER.findall(page.get(key) or "") if n not in on_page]
        if missing:
            issues.append(f"{key}: number(s) {', '.join(missing)} not in any fact cited on the page")
            hits += [n for n in missing if n not in hits]
    return CheckResult("numbers_in_facts", "gate", not issues, None, issues, [], hits)


def check_no_unsupported(judge: dict | None) -> CheckResult:
    issues = [f"{v['id']}: judge says unsupported: {v.get('reason', '')}"
              for v in (judge or {}).get("sentences") or [] if v.get("verdict") == "unsupported"]
    return CheckResult("no_unsupported", "gate", not issues, None, issues)


def run_gates(page: dict, html: str, facts_by_id: dict, allowed: set, source_urls: dict,
              sources_cfg: dict, judge: dict | None = None, rules: dict | None = None,
              glossary: dict | None = None) -> list[CheckResult]:
    rules = rules or load_rules()
    glossary = glossary if glossary is not None else load_glossary()
    return [check_claims_cited(page, judge),
            check_facts_allowed(page, facts_by_id, allowed, source_urls, sources_cfg),
            check_numbers(page, facts_by_id),
            check_no_unsupported(judge),
            check_du(html, rules), check_one_primary_cta(html, rules),
            check_pressure(html, rules), check_glossary(html, glossary)]

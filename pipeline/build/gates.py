"""Coded gates for a built page (docs/verification_rubric.md §2). Code decides, no judgement.

claims_cited     every fact sentence cites ≥ 1 fact id (and the judge saw no hidden claim)
facts_allowed    every cited id exists, has an allowed status, and its source host isn't blocked
numbers_in_facts every number in a sentence appears in the quote of a fact it cites
no_unsupported   the judge found no unsupported sentence (Stefan 2026-12-02: always blocks)
plus the text gates on the rendered HTML: du, one_primary_cta, no_pressure, glossary.

No check passes without its input (Stefan 2026-12-02): an empty input gives "not run", which
is passed=False with the first issue "not run: <what is missing>" (see status()).
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from pipeline.checks.text import (CheckResult, check_du, check_glossary, check_one_primary_cta,
                                  check_pressure, load_glossary, load_rules, status)
from pipeline.checks.text import not_run as _shared_not_run
from pipeline.fetch import tier_for

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def not_run(name: str, kind: str, missing: str, input: dict | None = None) -> CheckResult:
    """A check that had nothing to check: the shared not_run from pipeline/checks/text.py
    (status "not_run", passed False, first issue "not run: …")."""
    return _shared_not_run(name, kind, missing, input or {})


def _sentences(page: dict) -> list[dict]:
    return [s for sec in page.get("sections") or [] for s in sec.get("sentences") or []]


def _verdicts(judge: dict | None) -> dict[str, str]:
    return {v["id"]: v["verdict"] for v in (judge or {}).get("sentences") or []}


def check_claims_cited(page: dict, judge: dict | None = None) -> CheckResult:
    if not _sentences(page):
        return not_run("claims_cited", "gate", "the page has no sentences")
    faq_framing = [f"{s['id']}: an FAQ answer must be a fact sentence: '{s['text']}'"
                   for sec in page.get("sections") or [] if sec.get("key") == "faq"
                   for s in sec.get("sentences") or [] if s.get("type") == "framing"]
    issues = [f"{s['id']}: fact sentence cites no fact: '{s['text']}'"
              for s in _sentences(page) if s.get("type") != "framing" and not s.get("fact_ids")]
    texts = {s["id"]: s["text"] for s in _sentences(page)}
    texts.update({"title": page.get("title", ""), "meta_description": page.get("meta_description", "")})
    issues += [f"{i}: framing text carries a claim (judge): '{texts.get(i, '')}'"
               for i, v in _verdicts(judge).items() if v == "framing_has_claim"]
    issues += faq_framing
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
    cited += [("fact box", e.get("fact_id")) for e in page.get("fact_box") or []]
    cited += [(f"table {sec['key']}", row.get("fact_id"))
              for sec in page.get("sections") or [] for row in sec.get("table") or []]
    if not cited:
        return not_run("facts_allowed", "gate", "the page cites no fact")
    issues = []
    for where, fid in cited:
        problem = _fact_problem(fid, facts_by_id, allowed, source_urls, sources_cfg)
        if problem:
            issues.append(f"{where}: {problem}")
    return CheckResult("facts_allowed", "gate", not issues, None, issues)


def check_numbers(page: dict, facts_by_id: dict) -> CheckResult:
    if not _sentences(page):
        return not_run("numbers_in_facts", "gate", "the page has no sentences")
    issues, hits = [], []
    for s in _sentences(page):
        known = {n for fid in s.get("fact_ids") or []
                 for n in NUMBER.findall(str((facts_by_id.get(fid) or {}).get("quote", "")))}
        missing = [n for n in NUMBER.findall(s["text"]) if n not in known]
        if missing:
            issues.append(f"{s['id']}: number(s) {', '.join(missing)} not in the cited facts: "
                          f"'{s['text']}'")
            hits += [n for n in missing if n not in hits]
    for e in page.get("fact_box") or []:      # code copies values, but a value must still match
        quote = str((facts_by_id.get(e.get("fact_id")) or {}).get("quote", ""))
        missing = [n for n in NUMBER.findall(str(e.get("value", ""))) if n not in NUMBER.findall(quote)]
        if missing:
            issues.append(f"fact box {e.get('fact_id')}: number(s) {', '.join(missing)} not in "
                          f"the fact's quote")
            hits += [n for n in missing if n not in hits]
    # title and meta description cite nothing themselves: their numbers must come from a
    # fact cited somewhere on the page
    page_ids = ({fid for s in _sentences(page) for fid in s.get("fact_ids") or []}
                | {row.get("fact_id") for sec in page.get("sections") or [] for row in sec.get("table") or []}
                | set(page.get("h1_fact_ids") or [])
                | {e.get("fact_id") for e in page.get("fact_box") or []})
    on_page = {n for fid in page_ids
               for n in NUMBER.findall(str((facts_by_id.get(fid) or {}).get("quote", "")))}
    for key in ("title", "meta_description"):
        missing = [n for n in NUMBER.findall(page.get(key) or "") if n not in on_page]
        if missing:
            issues.append(f"{key}: number(s) {', '.join(missing)} not in any fact cited on the page")
            hits += [n for n in missing if n not in hits]
    return CheckResult("numbers_in_facts", "gate", not issues, None, issues, [], hits)


def check_no_unsupported(judge: dict | None) -> CheckResult:
    if judge is None:
        return not_run("no_unsupported", "gate", "no judge answer")
    if not any(v.get("verdict") in ("supported", "partly", "unsupported")
               for v in judge.get("sentences") or []):
        return not_run("no_unsupported", "gate", "the judge returned no verdict on any fact")
    issues = [f"{v['id']}: judge says unsupported: {v.get('reason', '')}"
              for v in (judge or {}).get("sentences") or [] if v.get("verdict") == "unsupported"]
    return CheckResult("no_unsupported", "gate", not issues, None, issues)


SOURCES_SELECTOR = 'section[data-section="sources"]'


QUELLE = re.compile(r"(?<![\wäöüÄÖÜß])Quellen?(?![\wäöüÄÖÜß])")


def check_no_proof_on_page(html: str) -> CheckResult:
    """Proof stays off the page (Stefan 2026-12-02): no Quellen section, no footnote markers,
    no hover titles, no 'Quelle:' text. The trail is in report.json."""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.body or soup
    issues = []
    if body.select(SOURCES_SELECTOR):
        issues.append("page has a Quellen section")
    if body.find("sup"):
        issues.append(f"page has {len(body.find_all('sup'))} footnote marker(s)")
    titled = body.find_all(attrs={"title": True})
    if titled:
        issues.append(f"page has {len(titled)} hover title(s) showing proof")
    if QUELLE.search(body.get_text(" ")):
        issues.append("page text names a 'Quelle'")
    return CheckResult("no_proof_on_page", "gate", not issues, None, issues)


def visible_text(html: str) -> str:
    """Body text, title and meta description, without the CTA label (a page that is only a
    button has nothing to check)."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    for tag in soup.find_all(attrs={"data-cta": True}):
        tag.decompose()
    meta = soup.find("meta", attrs={"name": "description"})
    parts = [soup.title.get_text(" ") if soup.title else "", meta.get("content", "") if meta else "",
             (soup.body or soup).get_text(" ")]
    return " ".join(" ".join(parts).split())


WORD = re.compile(r"[a-zäöüß0-9]+")
HEAD_TARGETS = {"title", "h1", "meta", "head"}


def _words(text: str) -> set[str]:
    return set(WORD.findall((text or "").lower()))


def _targets(html: str):
    """Text per keyword target: head (title, H1, meta), each section (heading included, H1
    excluded), and the FAQ questions."""
    soup = BeautifulSoup(html, "html.parser")
    meta = soup.find("meta", attrs={"name": "description"})
    head = " ".join([soup.title.get_text(" ") if soup.title else "",
                     " ".join(h.get_text(" ") for h in soup.find_all("h1")),
                     meta.get("content", "") if meta else ""])
    sections = {}
    for sec in soup.find_all("section", attrs={"data-section": True}):
        part = BeautifulSoup(str(sec), "html.parser")
        for h in part.find_all("h1"):
            h.decompose()
        sections[sec["data-section"]] = part.get_text(" ")
    faq = soup.find("section", attrs={"data-section": "faq"})
    questions = " ".join(h.get_text(" ") for h in faq.find_all("h3")) if faq else ""
    return head, sections, questions


def check_keyword_fit(page: dict, html: str, keyword_map: dict | None,
                      skipped=()) -> CheckResult:
    """Share of must_appear keywords present at their target. Present = every word of the
    keyword appears there (case-insensitive, any order), so the wording can stay natural.
    Skipped keywords (no usable fact for them) don't count. A missing one → status fail."""
    if keyword_map is None:
        return not_run("keyword_fit", "score", "no keyword map for this page")
    wanted = [k for k in keyword_map.get("keywords") or []
              if k.get("must_appear") and k.get("keyword") not in set(skipped)]
    if not wanted:
        return not_run("keyword_fit", "score", "the keyword map has no must_appear keyword")
    head, sections, questions = _targets(html)
    missing = []
    for k in wanted:
        kw, target, sec = (k.get("keyword") or "").strip(), k.get("target"), k.get("section")
        if not kw:
            missing.append(f"blank keyword in the map (target {target!r}): counts as missing")
            continue
        if target in HEAD_TARGETS or sec == "head":
            where, text = "head", head
        elif target == "faq":
            where, text = "faq questions", questions
        elif sec or target:
            where = sec or target
            text = sections.get(where, "")
        else:
            missing.append(f"keyword '{kw}' has no target in the map: counts as missing")
            continue
        if not _words(kw) <= _words(text):
            missing.append(f"keyword '{kw}' missing at {where}")
    score = round(100 * (len(wanted) - len(missing)) / len(wanted), 1)
    return CheckResult("keyword_fit", "score", not missing, score, missing,
                       input={"must_appear": len(wanted), "skipped": len(set(skipped))},
                       checked=f"{len(wanted)} must_appear keywords at their targets")


STUFFING_MAX = 3      # default; config/build.yaml keywords.stuffing_max (DRAFT, docs/seo_rules.md)


def check_no_keyword_stuffing(page: dict, html: str, keyword_map: dict | None,
                              limit: int | None = None) -> CheckResult:
    """No keyword phrase more than `limit` times in one section's text. FAQ questions don't
    count: each question is a keyword by design."""
    limit = limit or STUFFING_MAX
    if keyword_map is None:
        return not_run("no_keyword_stuffing", "gate", "no keyword map for this page")
    kws = [k["keyword"].strip() for k in keyword_map.get("keywords") or []
           if (k.get("keyword") or "").strip()]
    if not kws:
        return not_run("no_keyword_stuffing", "gate", "the keyword map has no keyword")
    soup = BeautifulSoup(html, "html.parser")
    for h3 in soup.select('section[data-section="faq"] h3'):
        h3.decompose()
    _, sections, _ = _targets(str(soup))
    issues = []
    for key, text in sections.items():
        low = " ".join(text.lower().split())
        for kw in dict.fromkeys(kws):
            n = len(re.findall(r"(?<![\wäöüß])" + r"\s+".join(map(re.escape, kw.lower().split()))
                               + r"(?![\wäöüß])", low))
            if n > limit:
                issues.append(f"keyword '{kw}' appears {n}× in section {key} (max {limit})")
    return CheckResult("no_keyword_stuffing", "gate", not issues, None, issues)


def run_gates(page: dict, html: str, facts_by_id: dict, allowed: set, source_urls: dict,
              sources_cfg: dict, judge: dict | None = None, rules: dict | None = None,
              glossary: dict | None = None, keyword_map: dict | None = None,
              stuffing_max: int | None = None) -> list[CheckResult]:
    rules = rules or load_rules()
    glossary = glossary if glossary is not None else load_glossary()
    text = visible_text(html)

    def needs_text(name, result):
        return result if text else not_run(name, "gate", "the page has no visible text")
    return [check_claims_cited(page, judge),
            check_facts_allowed(page, facts_by_id, allowed, source_urls, sources_cfg),
            check_numbers(page, facts_by_id),
            check_no_unsupported(judge),
            check_no_proof_on_page(html),
            needs_text("du", check_du(html, rules)), check_one_primary_cta(html, rules),
            needs_text("no_pressure", check_pressure(html, rules)),
            needs_text("glossary", check_glossary(html, glossary)) if glossary.get("forbidden")
            else not_run("glossary", "gate", "the glossary has no forbidden terms"),
            check_no_keyword_stuffing(page, html, keyword_map, stuffing_max)]

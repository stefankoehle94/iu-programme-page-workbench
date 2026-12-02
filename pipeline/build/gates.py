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


from pipeline.build.keyword_match import count as kw_count, matches as kw_matches, stems as kw_stems

WORD = re.compile(r"[a-zäöüß0-9]+")


def _words(text: str) -> set[str]:
    return set(WORD.findall((text or "").lower()))


def _targets(html: str) -> dict:
    """Text per keyword target (spec "Keyword variants + keyword minimum"): title, h1, meta,
    head (title + H1 + meta, old maps), per section: its text (H1 excluded) and its own
    headings (h2, h3; a section without one, like the hero, uses its text), the FAQ questions
    and the primary CTA label."""
    soup = BeautifulSoup(html, "html.parser")
    meta = soup.find("meta", attrs={"name": "description"})
    t = {"title": soup.title.get_text(" ") if soup.title else "",
         "h1": " ".join(h.get_text(" ") for h in soup.find_all("h1")),
         "meta": meta.get("content", "") if meta else "",
         "sections": {}, "headings": {}}
    t["head"] = " ".join([t["title"], t["h1"], t["meta"]])
    for sec in soup.find_all("section", attrs={"data-section": True}):
        part = BeautifulSoup(str(sec), "html.parser")
        for h in part.find_all("h1"):
            h.decompose()
        text = part.get_text(" ")
        heads = " ".join(h.get_text(" ") for h in part.find_all(["h2", "h3"]))
        t["sections"][sec["data-section"]] = text
        t["headings"][sec["data-section"]] = heads if heads.strip() else text
    faq = soup.find("section", attrs={"data-section": "faq"})
    t["faq"] = " ".join(h.get_text(" ") for h in faq.find_all("h3")) if faq else ""
    t["cta"] = " ".join(a.get_text(" ") for a in soup.find_all(attrs={"data-cta": "primary"}))
    return t


SECTION_TARGETS = {"section", "heading", "cta"}
TARGETS = {"title", "h1", "meta", "head", "faq"} | SECTION_TARGETS


def _keyword_text(entry: dict, t: dict) -> tuple[str, str] | None:
    """(where, text) a keyword-map entry is checked against; None when it names no usable
    target. Old maps use a section key as the target ("admission"): read as that section."""
    target, sec = entry.get("target"), entry.get("section")
    if target in ("title", "h1", "meta"):
        return target, t[target]
    if target == "head" or (sec == "head" and target not in ("faq", "cta")):
        return "head", t["head"]
    if target == "faq":
        return "faq questions", t["faq"]
    if target == "cta":
        sec = sec or "next_step"
        if sec not in t["sections"]:
            return None
        text = t["sections"][sec] + (" " + t["cta"] if sec == "next_step" else "")
        return f"cta ({sec})", text
    if target in ("section", "heading"):
        if not sec or sec not in t["sections"]:
            return None
        h1 = (t["h1"] + " ") if sec == "hero" else ""      # the hero holds the H1
        return (f"heading of {sec}", h1 + t["headings"][sec]) if target == "heading" \
            else (sec, h1 + t["sections"][sec])
    where = target or sec                   # old maps: the target is a section key
    if where and where in t["sections"] and (not sec or sec == where):
        return where, ((t["h1"] + " ") if where == "hero" else "") + t["sections"][where]
    return None


def _primary_and_variant(keyword_map: dict | None) -> tuple[dict | None, dict | None]:
    """The primary keyword and variant 1 (the first primary_variant with target h1)."""
    entries = (keyword_map or {}).get("keywords") or []
    primary = next((k for k in entries if k.get("priority") == "primary"
                    and (k.get("keyword") or "").strip()), None)
    variant = next((k for k in entries if k.get("priority") == "primary_variant"
                    and k.get("target") == "h1" and (k.get("keyword") or "").strip()), None)
    return primary, variant


def _fit(html: str, keyword_map: dict, skipped) -> tuple[list, list, list]:
    """(wanted entries, missing messages, missing entries as {keyword, target, section})."""
    wanted = [k for k in keyword_map.get("keywords") or []
              if k.get("must_appear") and k.get("keyword") not in set(skipped)]
    t = _targets(html)
    primary, variant = _primary_and_variant(keyword_map)
    missing, entries = [], []
    for k in wanted:
        kw = (k.get("keyword") or "").strip()
        place = _keyword_text(k, t) if kw else None
        if not kw:
            missing.append(f"blank keyword in the map (target {k.get('target')!r}): "
                           f"counts as missing")
        elif place is None:
            missing.append(f"keyword '{kw}' has no target in the map: counts as missing")
        else:
            where, text = place
            ok = kw_matches(kw, text)
            if not ok and where == "h1" and primary is not None and variant is not None \
                    and (k is variant or k is primary):         # either-or H1 slot, both ways
                other = primary if k is variant else variant
                ok = kw_matches(other["keyword"], t["h1"])
            if ok:
                continue
            missing.append(f"keyword '{kw}' missing at {where}")
            entries.append({"keyword": kw, "target": k.get("target"),
                            "section": k.get("section")})
            continue
    return wanted, missing, entries


def missing_keywords(html: str, keyword_map: dict | None, skipped=()) -> list[dict]:
    """The must_appear keywords not at their target, as {keyword, target, section}."""
    return _fit(html, keyword_map, skipped)[2] if keyword_map else []


def check_keyword_fit(page: dict, html: str, keyword_map: dict | None,
                      skipped=()) -> CheckResult:
    """Share of must_appear keywords present at their exact target. Present = every word of
    the keyword appears there (case-insensitive, any order), so the wording can stay natural.
    H1 slot: variant 1 also counts when the H1 holds the primary (docs/seo_rules.md: the H1
    holds the primary or its first variant). Skipped keywords (no usable fact) don't count.
    A missing one → status fail."""
    if keyword_map is None:
        return not_run("keyword_fit", "score", "no keyword map for this page")
    wanted, missing, _ = _fit(html, keyword_map, skipped)
    if not wanted:
        return not_run("keyword_fit", "score", "the keyword map has no must_appear keyword")
    score = round(100 * (len(wanted) - len(missing)) / len(wanted), 1)
    return CheckResult("keyword_fit", "score", not missing, score, missing,
                       input={"must_appear": len(wanted), "skipped": len(set(skipped))},
                       checked=f"{len(wanted)} must_appear keywords at their targets")


def check_page_design(html: str) -> CheckResult:
    """IU page rules owned by Design system (pipeline/images/reuse.py page_design_problems):
    logo only with the case-study banner; a header button is an outline button to the primary
    CTA's target. Required (page builder, 2026-12-02): it protects the one-primary-CTA rule."""
    if not (html or "").strip():
        return not_run("page_design", "gate", "no rendered page")
    soup = BeautifulSoup(html, "html.parser")
    if not (soup.find("header") or soup.find(attrs={"data-cta": True}) or soup.find("img")):
        return not_run("page_design", "gate", "the page has no header, CTA or logo to check")
    from pipeline.images.reuse import page_design_problems
    problems = page_design_problems(html)
    return CheckResult("page_design", "gate", not problems, None, problems,
                       input="rendered page html",
                       checked="logo with case-study banner; header buttons vs the primary CTA")


def _phrase_at_word_start(phrase: str, text: str) -> bool:
    """Case-insensitive; the phrase starts at a word start and may run on ("Absolvent" hits
    "Absolventen", "typisch" hits "Typische"; "IU" doesn't hit "Studium")."""
    return re.search(r"(?<!\w)" + re.escape(phrase), text, re.I) is not None


def check_external_framing(page: dict, facts_by_id: dict, cfg: dict | None) -> CheckResult:
    """An outside-world fact (authority external, field in cfg fields; e.g. BERUFENET careers,
    bafög.de) is said as such ("Typische Arbeitsfelder …"), never as an IU outcome or promise.
    Control 2026-12-02. not_run when no sentence cites such a fact."""
    if not cfg:
        return not_run("external_framing", "gate", "no external_framing config")
    fields = set(cfg.get("fields") or [])
    hits, issues = 0, []
    for sec in page.get("sections") or []:
        for snt in sec.get("sentences") or []:
            ext = [facts_by_id.get(i) or {} for i in snt.get("fact_ids") or []]
            if snt.get("type") != "fact" or not any(
                    f.get("authority") == "external" and f.get("field") in fields for f in ext):
                continue
            hits += 1
            text = snt.get("text") or ""
            need = cfg.get("require_any") or []
            if isinstance(need, dict):        # per field: the words for this sentence's fields
                need = sorted({w for f in ext if f.get("field") in need for w in need[f["field"]]})
            if not any(_phrase_at_word_start(w, text) for w in need):
                issues.append(f"{snt['id']}: outside-world fact not said as one (needs one of "
                              f"{', '.join(need)}): '{text}'")
            bad = [w for w in cfg.get("forbid") or [] if _phrase_at_word_start(w, text)]
            if bad:
                issues.append(f"{snt['id']}: outside-world fact stated as an IU outcome "
                              f"({', '.join(bad)}): '{text}'")
    if not hits:
        return not_run("external_framing", "gate",
                       "no sentence cites an outside-world fact of a listed field")
    return CheckResult("external_framing", "gate", not issues, None, issues,
                       input={"sentences": hits, "fields": sorted(fields)},
                       checked=f"{hits} sentences citing outside-world facts")


def check_iu_framing(page: dict, facts_by_id: dict, cfg: dict | None) -> CheckResult:
    """A career role is said as what IU's study focus describes ("Typische Tätigkeiten laut
    Studienschwerpunkt …"), never as a promise ("Du wirst …", "garantiert"). The user chose
    "Allow, clearly framed" (2026-12-02). Any authority counts. not_run without the config
    block or when no fact sentence cites a fact of a listed field."""
    if not cfg:
        return not_run("iu_framing", "gate", "no iu_framing config")
    fields = set(cfg.get("fields") or [])
    need, forbid = cfg.get("require_any") or [], cfg.get("forbid") or []
    hits, issues = 0, []
    for sec in page.get("sections") or []:
        for snt in sec.get("sentences") or []:
            cited = [facts_by_id.get(i) or {} for i in snt.get("fact_ids") or []]
            if snt.get("type") != "fact" or not any(f.get("field") in fields for f in cited):
                continue
            hits += 1
            text = snt.get("text") or ""
            # word order is free ("Die IU nennt …" = "nennt die IU"); whole words only
            if not any(kw_matches(w, text, max_gap=0) for w in need):
                issues.append(f"{snt['id']}: career role not framed as IU's description (needs "
                              f"one of {', '.join(need)}): '{text}'")
            bad = [w for w in forbid if _phrase_at_word_start(w, text)]
            if bad:
                issues.append(f"{snt['id']}: career role said as a promise "
                              f"({', '.join(bad)}): '{text}'")
    if not hits:
        return not_run("iu_framing", "gate",
                       f"no fact sentence cites a fact of {', '.join(sorted(fields)) or 'a listed field'}")
    return CheckResult("iu_framing", "gate", not issues, None, issues,
                       input={"sentences": hits, "fields": sorted(fields)},
                       checked=f"{hits} sentences citing {', '.join(sorted(fields))}")


PRICE_AMOUNT = re.compile(r"\d|€|\bEuro\b", re.I)


def check_price_label(page: dict, facts_by_id: dict, cfg: dict | None) -> CheckResult:
    """Stefan: "Regular price, labelled". Every code-built price (fact box, tables,
    study_models) comes from a fact IU · 2 marked as the regular price and carries the regular
    label; every sentence citing a price fact says "regulär". not_run without a price."""
    if not cfg:
        return not_run("price_label", "gate", "no price_label config")
    fields, label = set(cfg.get("fields") or []), cfg.get("regular")

    from pipeline.build.inputs import is_regular_price

    def regular(fid):
        return is_regular_price(facts_by_id.get(fid))
    issues, n = [], 0
    values = [("fact box", e) for e in page.get("fact_box") or []]
    values += [("table", r) for sec in page.get("sections") or [] for r in sec.get("table") or []]
    for where, e in values:
        if e.get("field") not in fields:
            continue
        n += 1
        if e.get("label") != label:
            issues.append(f"{where} price {e.get('fact_id')} ({e.get('value')}) without the "
                          f"label '{label}'")
        if not regular(e.get("fact_id")):
            issues.append(f"{where} price {e.get('fact_id')} ({e.get('value')}) is not marked "
                          f"as the regular price (a promo amount can't be shown as the price)")
    for m in page.get("study_models") or []:
        if m.get("price") is not None:
            n += 1
            if m.get("price_label") != label:
                issues.append(f"study model {m.get('model')}: price without the label '{label}'")
            if not regular((m.get("fact_ids") or {}).get("price")):
                issues.append(f"study model {m.get('model')}: price is not marked as the regular "
                              f"price")
    for snt in _sentences(page):
        cites = [i for i in snt.get("fact_ids") or []
                 if (facts_by_id.get(i) or {}).get("field") in fields]
        if snt.get("type") == "fact" and cites:
            n += 1
            # only a sentence that states an amount shows a price (real run 2026-12-02: "Der
            # Preis hängt vom gewählten Zeitmodell ab." cites the price fact but labels nothing)
            states_amount = bool(PRICE_AMOUNT.search(snt.get("text") or ""))
            if states_amount and not _phrase_at_word_start("regulär", snt.get("text") or ""):
                issues.append(f"{snt['id']}: price sentence without 'regulär': "
                              f"'{snt.get('text')}'")
            for fid in cites:
                if not regular(fid):
                    issues.append(f"{snt['id']}: cites price {fid}, which is not marked as the "
                                  f"regular price (a promo amount can't be said as the price)")
    if not n:
        # input says the check had its config and found no price (pipeline/build/loop.py
        # excuses only this not_run when the price is a top-fact gap, never a missing config)
        return not_run("price_label", "gate", "the page shows and cites no price",
                       {"price_fields": len(fields), "price_values": 0})
    return CheckResult("price_label", "gate", not issues, None, issues, input={"prices": n},
                       checked=f"{n} price values and price sentences")


def check_headings(page: dict, html: str, keyword_map: dict | None, build_cfg: dict | None,
                   programme_name: str | None) -> CheckResult:
    """Each deciding-question heading on the rendered page is still a question (ends with "?",
    starts with a question_words word) and holds only words of its base heading, heading_words,
    the programme name or this section's map keywords (Stefan: "Yes, option A")."""
    from pipeline.build.inputs import heading_word_set, section_keyword_words
    if not build_cfg:
        return not_run("headings", "gate", "no build config given")
    if not programme_name:
        return not_run("headings", "gate", "no programme name given")
    questions = [s for s in build_cfg.get("sections") or [] if s.get("question")]
    if not questions:
        return not_run("headings", "gate", "the config has no question section")
    soup = BeautifulSoup(html or "", "html.parser")
    qwords = set(build_cfg.get("question_words") or [])
    issues, checked = [], 0
    for sec in questions:
        node = soup.find("section", attrs={"data-section": sec["key"]})
        h2 = node.find("h2") if node else None
        if node is None:
            continue
        if h2 is None:
            checked += 1
            issues.append(f"{sec['key']}: the section has no heading (h2)")
            continue
        checked += 1
        text = " ".join(h2.get_text(" ").split())
        first = next(iter(re.findall(r"[a-zäöüß]+", text.lower())), "")
        if not text.endswith("?"):
            issues.append(f"{sec['key']}: heading '{text}' is not a question (no '?')")
        if first not in qwords:
            issues.append(f"{sec['key']}: heading '{text}' does not start with a question word")
        allowed = (heading_word_set(sec.get("heading_base", sec.get("heading")))
                   | set(build_cfg.get("heading_words") or []) | qwords
                   | heading_word_set(programme_name)
                   | section_keyword_words(keyword_map, sec["key"]))
        extra = sorted(heading_word_set(text) - allowed)
        if extra:
            issues.append(f"{sec['key']}: heading word(s) {', '.join(extra)} come from no map "
                          f"keyword of this section, the base heading or heading_words")
    if not checked:
        return not_run("headings", "gate", "the page has no question section heading")
    return CheckResult("headings", "gate", not issues, None, issues,
                       input={"question_sections": checked},
                       checked=f"{checked} question headings")


H1_NOTE = "; the H1 is built from the h1 template in config/build.yaml, not by the writer"


def check_keyword_placement(page: dict, html: str, keyword_map: dict | None) -> CheckResult:
    """Hard gate (docs/seo_rules.md): the primary keyword is in <title>; the H1 holds the
    primary OR variant 1, never both. not_run without a map or without a primary."""
    if keyword_map is None:
        return not_run("keyword_placement", "gate", "no keyword map for this page")
    primary, variant = _primary_and_variant(keyword_map)
    if primary is None:
        return not_run("keyword_placement", "gate", "the keyword map has no primary keyword")
    t = _targets(html)
    p, issues = primary["keyword"].strip(), []
    if not kw_matches(p, t["title"]):
        issues.append(f"primary keyword '{p}' is not in the <title>")
    in_h1 = kw_matches(p, t["h1"])
    if variant is None:
        if not in_h1:
            issues.append(f"H1 lacks the primary keyword '{p}' (no variant 1 in the map)"
                          + H1_NOTE)
    else:
        v = variant["keyword"].strip()
        pw, vw = set(kw_stems(p)), set(kw_stems(v))
        # a layer page's H1 names its study model ("… – Duales Studium"); words that only come
        # from that name don't count as variant 1 (offline tree run 2026-12-02)
        model_words = set(kw_stems((page.get("meta") or {}).get("model") or ""))
        extra = vw - pw
        v_in_h1 = kw_matches(v, t["h1"]) and not (model_words and extra and extra <= model_words)
        if pw <= vw or vw <= pw:
            # One keyword's words hold the other's ("X" / "X Studium"):
            # words can't tell "both" from "the longer one", so the longer one counts alone.
            in_h1 = v_in_h1 = in_h1 or v_in_h1
            if in_h1:
                v_in_h1 = False
        if not in_h1 and not v_in_h1:
            issues.append(f"H1 holds neither the primary '{p}' nor variant 1 '{v}'" + H1_NOTE)
        elif in_h1 and v_in_h1:
            issues.append(f"H1 holds both the primary '{p}' and variant 1 '{v}' (never both)"
                          + H1_NOTE)
    return CheckResult("keyword_placement", "gate", not issues, None, issues,
                       input={"primary": p, "variant_1": variant["keyword"] if variant else None},
                       checked=f"title and H1 for primary '{p}'"
                               + (f" / variant 1 '{variant['keyword']}'" if variant else ""))


KEYWORD_MIN_FIT = 75   # default; config/build.yaml keywords.min_fit (DRAFT, Control 2026-12-02)


def check_keyword_minimum(fit: CheckResult, min_fit: float | None = None) -> CheckResult:
    """Release minimum: keyword_fit ≥ min_fit % of the non-skipped must_appear keywords."""
    min_fit = KEYWORD_MIN_FIT if min_fit is None else min_fit
    if status(fit) == "not_run" or fit.score is None:
        return not_run("keyword_minimum", "gate",
                       f"keyword_fit did not run ({'; '.join(fit.issues) or 'no score'})")
    ok = fit.score >= min_fit
    issues = [] if ok else [f"keywords below minimum ({fit.score:g} % < {min_fit:g} %)"]
    return CheckResult("keyword_minimum", "gate", ok, fit.score, issues,
                       input={"keyword_fit": fit.score, "min_fit": min_fit},
                       checked=f"keyword_fit {fit.score:g} % ≥ {min_fit:g} %" if ok else "")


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
    sections = _targets(str(soup))["sections"]
    issues = []
    for key, text in sections.items():
        for kw in dict.fromkeys(kws):
            n = kw_count(kw, text, max_gap=0)   # counted as a phrase, not 5 words apart
            if n > limit:
                issues.append(f"keyword '{kw}' appears {n}× in section {key} (max {limit})")
    return CheckResult("no_keyword_stuffing", "gate", not issues, None, issues)


def check_links(page: dict, targets) -> CheckResult:
    """Links between the pages of one tree: each points to another page of the same tree, with
    an href. not_run when the page has no links (a one-page tree)."""
    links = page.get("links") or []
    if not links:
        return not_run("links", "gate", "the page links to no other page")
    if targets is None:
        return not_run("links", "gate", "no list of the tree's pages to check the links against")
    me = (page.get("meta") or {}).get("request_id")
    known = set(targets)
    issues = []
    for l in links:
        if l.get("target") == me:
            issues.append(f"link '{l.get('label')}' points to this page itself")
        elif l.get("target") not in known:
            issues.append(f"link '{l.get('label')}' points to {l.get('target')}, which is not "
                          "a page of this tree")
        if not (l.get("href") or "").strip():
            issues.append(f"link '{l.get('label')}' has no href")
    return CheckResult("links", "gate", not issues, None, issues,
                       input={"links": len(links), "pages": len(known)},
                       checked=f"{len(links)} links against {len(known)} pages of the tree")


def run_gates(page: dict, html: str, facts_by_id: dict, allowed: set, source_urls: dict,
              sources_cfg: dict, judge: dict | None = None, rules: dict | None = None,
              glossary: dict | None = None, keyword_map: dict | None = None,
              stuffing_max: int | None = None, skipped=(),
              min_fit: float | None = None, fit: CheckResult | None = None,
              build_cfg: dict | None = None, programme_name: str | None = None,
              external_framing: dict | None = None,
              price_label: dict | None = None) -> list[CheckResult]:
    """All gates. `fit`: this round's keyword_fit, when the caller already has it."""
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
            check_no_keyword_stuffing(page, html, keyword_map, stuffing_max),
            check_keyword_placement(page, html, keyword_map),
            check_page_design(html),
            check_headings(page, html, keyword_map, build_cfg, programme_name),
            check_external_framing(page, facts_by_id, external_framing
                                   or (build_cfg or {}).get("external_framing")),
            check_iu_framing(page, facts_by_id, (build_cfg or {}).get("iu_framing")),
            check_price_label(page, facts_by_id,
                              price_label or (build_cfg or {}).get("price_label")),
            check_keyword_minimum(fit or check_keyword_fit(page, html, keyword_map, skipped),
                                  min_fit),
            check_links(page, (build_cfg or {}).get("page_link_targets"))]

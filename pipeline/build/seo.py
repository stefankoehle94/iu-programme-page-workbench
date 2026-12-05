"""SEO checks the agents fix themselves (Control 2026-12-04, the user: "Yes").
Rules and sources: docs/seo_rules.md. Limits and word lists: config/text_rules.yaml `seo`.

Built in code (a fail is a pipeline bug):
- build_internal_links: links to the IU pages that facts come from, for the fields in
  config/build.yaml `internal_links` (never an invented URL), plus the study model pages
  (model_links, shown on the model cards).
- structured_data: JSON-LD from the page's own facts: EducationalOccupationalProgram (not
  Course: Google's course markup excludes degree overview pages), BreadcrumbList, and FAQPage
  word for word from the visible FAQ (optional; FAQ rich results stopped in 2026). Nothing in it
  promises a rich result.
Checks: check_internal_links, check_heading_order, check_title_meta_length (the writer's),
check_structured_data, check_image_alt.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from pipeline.checks.text import CheckResult, not_run

CONTEXT = "https://schema.org"
PROGRAM = "EducationalOccupationalProgram"
PROPS = {   # every property the generator writes; anything else is a value without a fact
    PROGRAM: {"@context", "@type", "name", "provider", "educationalCredentialAwarded",
              "timeToComplete", "programPrerequisites", "offers"},
    "BreadcrumbList": {"@context", "@type", "itemListElement"},
    "FAQPage": {"@context", "@type", "mainEntity"},
}


from pipeline.build.faq import norm as _norm   # one whitespace normaliser (audit 2026-12-05)


def _result(name, ok, issues, checked, kind="gate", **kw) -> CheckResult:
    return CheckResult(name, kind, ok, None, issues, [], checked=checked, **kw)


# ---------- internal links ----------

def build_internal_links(facts, model_links: dict, programme: dict, build_cfg: dict) -> list[dict]:
    """[{field, url, anchor, fact_id, section}] for the IU pages facts name (config
    internal_links.fact_fields), one per URL. Only a fact's own iu.de source URL; never the
    programme's own iu.de page or a model page (those are the model cards)."""
    cfg = build_cfg.get("internal_links") or {}
    anchors = cfg.get("anchors") or {}
    skip = {programme.get("hub_url") or "", *model_links.values()}
    section_of = {fld: s["key"] for s in build_cfg.get("sections") or [] for fld in s.get("fields") or []}
    out, seen = [], set()
    for field in cfg.get("fact_fields") or []:
        for f in sorted((x for x in facts or [] if x.get("field") == field), key=lambda x: x["id"]):
            url = f.get("url") or ""
            host = urlsplit(url).netloc.lower()
            if (not url.startswith("https://") or not (host == "iu.de" or host.endswith(".iu.de"))
                    or url in skip or url in seen or not anchors.get(field)):
                continue
            seen.add(url)
            out.append({"field": field, "url": url, "anchor": anchors[field], "fact_id": f["id"],
                        "section": section_of.get(field)})
            break
    return out


def check_internal_links(html: str, page: dict, known_urls: dict, rules: dict) -> CheckResult:
    """Every study model page and every fact-named IU page is linked; anchor text says where
    it goes; every outside link target is a saved source or a model link (no broken links)."""
    name = "internal_links"
    soup = BeautifulSoup(html or "", "html.parser")
    anchors = [a for a in soup.find_all("a", href=True)]
    if not page.get("model_links") and not page.get("internal_links") and \
            not any(a["href"].startswith(("http://", "https://")) for a in anchors):
        return not_run(name, "gate", "no study model pages, no fact-named IU pages and no links to check", {})
    vague = {_norm(w).lower() for w in (rules.get("seo") or {}).get("vague_anchors") or []}
    # a saved source page or a known study model page; the page's own link list is no proof
    known = set((known_urls or {}).values()) | set((page.get("model_links") or {}).values())
    issues, hrefs = [], set()
    for a in anchors:
        href = a["href"]
        if not href.startswith(("http://", "https://")):
            continue                                   # in-page anchors, the local /lead form
        hrefs.add(href)
        text = _norm(a.get_text(" ")).lower().strip(" .:!?»›→")
        if not text or text in vague:
            issues.append(f"link to {href}: anchor text „{text}“ doesn't say where it goes")
        if href not in known:
            issues.append(f"link to {href}: not a saved source page or a known study model page")
    for model, url in (page.get("model_links") or {}).items():
        if url not in hrefs:
            issues.append(f"no link to the {model} page ({url})")
    for l in page.get("internal_links") or []:
        if l["url"] not in hrefs:
            issues.append(f"no link to the IU page the {l['field']} fact comes from ({l['url']})")
    return _result(name, not issues, issues,
                   "links to every study model page and the IU pages facts name; anchor text; targets known",
                   input={"links": len(hrefs)})


def set_seo(page: dict, facts, programme: dict, build_cfg: dict) -> None:
    """What the code-built SEO parts read (in place): the programme name, the admission facts
    for programPrerequisites, the internal links."""
    from pipeline.build.guide_checks import fact_date
    page["seo"] = {"name": programme.get("name") or "",
                   # S3: each fact's check date, for the „Stand der Angaben“ line (render)
                   "dates": {f["id"]: fact_date(f) for f in facts or [] if fact_date(f)},
                   "admission": [{"value": str(f["value"]), "fact_id": f["id"]}
                                 for f in sorted(facts or [], key=lambda x: x["id"])
                                 if str(f.get("field") or "").startswith("admission")
                                 and isinstance(f.get("value"), str) and not f.get("model")]}
    # a link sits at the end of its section's text: a section without sentences isn't shown
    shown = {s["key"] for s in page.get("sections") or [] if s.get("sentences")}
    page["internal_links"] = [l for l in build_internal_links(facts, page.get("model_links") or {},
                                                              programme, build_cfg)
                              if l["section"] in shown]


# ---------- headings, title, meta ----------

def check_heading_order(html: str) -> CheckResult:
    name = "heading_order"
    soup = BeautifulSoup(html or "", "html.parser")
    heads = soup.find_all(re.compile(r"^h[1-6]$"))
    if not heads:
        return not_run(name, "gate", "the page has no headings", {})
    issues = []
    h1 = sum(h.name == "h1" for h in heads)
    if h1 != 1:
        issues.append(f"found {h1} h1, need exactly 1")
    if heads[0].name != "h1":
        issues.append(f"the first heading is {heads[0].name}, not the h1")
    prev = 1
    for h in heads:
        lvl = int(h.name[1])
        if lvl > prev + 1:
            issues.append(f"h{prev} → {h.name} skips a level („{_norm(h.get_text(' '))[:50]}“)")
        prev = lvl
    return _result(name, not issues, issues, "one h1, then h2 → h3 without jumps",
                   input={"headings": len(heads)})


def check_title_meta_length(page: dict, rules: dict) -> CheckResult:
    name = "title_meta_length"
    seo = rules.get("seo") or {}
    t_max, m_max = seo.get("title_max_chars"), seo.get("meta_description_max_chars")
    if not t_max or not m_max:
        return not_run(name, "gate", "no title_max_chars / meta_description_max_chars in config/text_rules.yaml seo", {})
    title, meta = _norm(page.get("title")), _norm(page.get("meta_description"))
    if not title and not meta:
        return not_run(name, "gate", "no title and no meta description", {})
    issues = []
    if len(title) > t_max:
        issues.append(f"title has {len(title)} characters, at most {t_max}: „{title}“")
    if len(meta) > m_max:
        issues.append(f"meta description has {len(meta)} characters, at most {m_max}")
    return _result(name, not issues, issues, f"title ≤ {t_max}, meta description ≤ {m_max} characters",
                   input={"title": len(title), "meta_description": len(meta)})


# ---------- structured data ----------

def _cited(page: dict) -> set:
    ids = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "fact_ids" and isinstance(v, list):
                    ids.update(v)
                elif k == "fact_id" and isinstance(v, str):
                    ids.add(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(page.get("sections"))
    walk(page.get("hero"))
    walk(page.get("cost_time"))
    return ids


def _faq_pairs(page: dict) -> list[tuple[str, str]]:
    out = []
    for s in page.get("sections") or []:
        if s.get("key") != "faq":
            continue
        by_id = {c["id"]: c for c in s.get("sentences") or []}
        for q in s.get("faq") or []:
            ans = " ".join(by_id[i]["text"] for i in q.get("sentence_ids") or [] if i in by_id)
            if ans:
                out.append((q["question"], ans))
    return out


def _price(value) -> str | None:
    from pipeline.build.blocks import _num
    n = _num(value)
    if n is None:
        return None
    return str(int(n)) if n == int(n) else f"{n:.2f}"


def structured_data(page: dict, build_cfg: dict) -> list[dict]:
    """JSON-LD objects for a basics page, from the values the page shows (each from a fact)."""
    from pipeline.build.blocks import _months
    meta = page.get("seo") or {}
    cfg = build_cfg.get("structured_data") or {}
    if "hero" not in page or not meta.get("name") or not cfg:
        return []
    cited = _cited(page)
    prog = {"@context": CONTEXT, "@type": PROGRAM, "name": meta["name"]}
    inst = (build_cfg.get("institution") or {}).get("name")
    if inst:
        prog["provider"] = {"@type": "CollegeOrUniversity", "name": inst}
    for chip in (page.get("hero") or {}).get("chips") or []:
        if chip.get("field") == "degree" or chip.get("label") == "Abschluss":
            prog["educationalCredentialAwarded"] = chip["value"]
    rows = (page.get("cost_time") or {}).get("rows") or []
    months = [m for m in (_months((r.get("duration") or {}).get("value")) for r in rows) if m]
    if months and min(months) == int(min(months)):      # whole months only (ISO 8601 PnM)
        prog["timeToComplete"] = f"P{int(min(months))}M"
    pre = [a["value"] for a in meta.get("admission") or [] if a.get("fact_id") in cited]
    if pre:
        prog["programPrerequisites"] = pre
    offers = []
    for r in rows:
        p = _price((r.get("price") or {}).get("value"))
        if p:
            offers.append({"@type": "Offer", "name": _norm(f"{r.get('model') or ''} {r.get('time_model') or ''}"),
                           "price": p, "priceCurrency": "EUR"})
    if offers:
        prog["offers"] = offers
    out = [prog]
    home = cfg.get("breadcrumb_home") or {}
    if home.get("url") and home.get("name"):
        out.append({"@context": CONTEXT, "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": home["name"], "item": home["url"]},
            {"@type": "ListItem", "position": 2, "name": _norm(page.get("h1"))}]})
    pairs = _faq_pairs(page)
    if cfg.get("faq_page") and pairs:
        out.append({"@context": CONTEXT, "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in pairs]})
    return out


def ld_json(page: dict, build_cfg: dict) -> list[str]:
    """Each object as a <script> body ("</" escaped so no text closes the script)."""
    # <, > and & as \u escapes: no text can close the script or open a comment in it (review)
    return [json.dumps(o, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
            for o in structured_data(page, build_cfg)]


def check_structured_data(html: str, facts_by_id: dict, build_cfg: dict, sources_cfg: dict) -> CheckResult:
    """Valid JSON-LD of the allowed types; every value equals a fact the page cites (or the
    visible FAQ word for word, the h1, the institution from config); no other property."""
    from pipeline.build.blocks import _months
    from pipeline.build.inputs import is_regular_price
    from pipeline.fetch import tier_for
    name = "structured_data"
    cfg = build_cfg.get("structured_data") or {}
    soup = BeautifulSoup(html or "", "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not cfg:
        return not_run(name, "gate", "no structured_data block in config/build.yaml", {})
    if not scripts:
        return _result(name, False, ["no JSON-LD on the page"], "JSON-LD present")
    allowed = set(cfg.get("types") or [])
    cited = {i for el in soup.find_all(attrs={"data-fact-ids": True}) for i in el["data-fact-ids"].split()}
    facts = [facts_by_id[i] for i in cited if i in (facts_by_id or {})]

    def values(field_prefix):
        return [x for x in facts if str(x.get("field") or "").startswith(field_prefix)]

    row_names = {_norm(tr.find("th").get_text(" ") + " " + (tr.find("td").get_text(" ") if tr.find("td") else ""))
                 for tr in soup.select("[data-cost-time] tbody tr") if tr.find("th")}
    row_names |= {_norm(tr.find("th").get_text(" ")) for tr in soup.select("[data-cost-time] tbody tr") if tr.find("th")}
    h1 = soup.find("h1")
    h1_text = _norm(h1.get_text(" ")) if h1 else ""
    faq_visible = {}
    for d in soup.select("[data-section='faq'] details"):
        q = d.find(["h3", "summary"])
        p = d.find("p")
        if q and p:
            faq_visible[_norm(q.get_text(" "))] = _norm(p.get_text(" "))
    issues = []
    for s in scripts:
        try:
            data = json.loads(s.string or "")
        except ValueError as e:
            issues.append(f"JSON-LD is not valid JSON: {e}")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("@type"), str):
            issues.append("JSON-LD must be one object with one @type")
            continue
        typ = data.get("@type")
        if typ not in allowed:
            issues.append(f"@type {typ} is not allowed (config structured_data.types: {', '.join(sorted(allowed))})")
            continue
        if data.get("@context") != CONTEXT:
            issues.append(f"{typ}: @context must be {CONTEXT}")
        for k in set(data) - PROPS.get(typ, set()):
            issues.append(f"{typ}: property {k} has no fact behind it")
        if typ == PROGRAM:
            if not data.get("name") or _norm(data["name"]).lower() not in h1_text.lower():
                issues.append(f"{typ}: name „{data.get('name')}“ is not in the h1")
            prov = data.get("provider") or {}
            if prov and set(prov) - {"@type", "name"}:
                issues.append(f"{typ}: provider has {', '.join(sorted(set(prov) - {'@type', 'name'}))} without a fact")
            if prov and prov.get("name") != (build_cfg.get("institution") or {}).get("name"):
                issues.append(f"{typ}: provider „{prov.get('name')}“ is not the institution in config")
            deg = data.get("educationalCredentialAwarded")
            if deg is not None and deg not in [str(x["value"]) for x in values("degree")]:
                issues.append(f"{typ}: educationalCredentialAwarded „{deg}“ is no degree fact on the page")
            ttc = data.get("timeToComplete")
            if ttc is not None:
                m = re.fullmatch(r"P(\d+)M", str(ttc))
                if not m or float(m.group(1)) not in [_months(x["value"]) for x in values("duration")]:
                    issues.append(f"{typ}: timeToComplete {ttc} matches no duration fact on the page")
            for pre in data.get("programPrerequisites") or []:
                if pre not in [str(x["value"]) for x in values("admission")]:
                    issues.append(f"{typ}: programPrerequisites „{pre}“ is no admission fact on the page")
            regular = [_price(x["value"]) for x in values("price") if is_regular_price(x)]
            for o in data.get("offers") or []:
                extra = set(o) - {"@type", "name", "price", "priceCurrency"}
                if extra:
                    issues.append(f"Offer: {', '.join(sorted(extra))} has no fact behind it")
                if o.get("price") not in regular:
                    issues.append(f"Offer: price {o.get('price')} is no regular price fact on the page")
                if _norm(o.get("name")) and _norm(o.get("name")) not in row_names:
                    issues.append(f"Offer: name „{o.get('name')}“ is no study model row on the page")
                if o.get("priceCurrency") != "EUR":
                    issues.append(f"Offer: priceCurrency {o.get('priceCurrency')}, need EUR")
        elif typ == "BreadcrumbList":
            items = data.get("itemListElement") or []
            home = (cfg.get("breadcrumb_home") or {}).get("name")
            for n, it in enumerate(items, 1):
                if not isinstance(it, dict) or set(it) - {"@type", "position", "name", "item"}:
                    issues.append(f"BreadcrumbList: item {n} has keys without a fact")
                    continue
                if it.get("position") != n:
                    issues.append(f"BreadcrumbList: item {n} has position {it.get('position')}")
            if items and isinstance(items[0], dict) and items[0].get("name") != home:
                issues.append(f"BreadcrumbList: the first item is not the configured home „{home}“")
            for it in [i for i in items if isinstance(i, dict)]:
                if it.get("item") and tier_for(it["item"], sources_cfg) != 1:
                    issues.append(f"BreadcrumbList: {it['item']} is not an IU page")
            if items and _norm(items[-1].get("name")) != h1_text:
                issues.append("BreadcrumbList: the last item is not the h1")
        elif typ == "FAQPage":
            for q in data.get("mainEntity") or []:
                qn, an = _norm(q.get("name")), _norm((q.get("acceptedAnswer") or {}).get("text"))
                if faq_visible.get(qn) != an:
                    issues.append(f"FAQPage: „{qn}“ doesn't match the visible FAQ word for word")
    return _result(name, not issues, issues,
                   "valid JSON-LD; allowed types; every value a fact on the page or the visible FAQ",
                   input={"blocks": len(scripts)})


# ---------- images ----------

def check_image_alt(html: str) -> CheckResult:
    name = "image_alt"
    imgs = BeautifulSoup(html or "", "html.parser").find_all("img")
    if not imgs:
        return not_run(name, "gate", "the page has no pictures", {})
    issues = []
    for img in imgs:
        src = img.get("src") or "?"
        decorative = img.has_attr("data-decorative") or img.get("role") == "presentation"
        if not img.has_attr("alt"):
            issues.append(f"{src}: no alt attribute")
        elif decorative and img["alt"] != "":
            issues.append(f"{src}: decorative picture needs alt=\"\"")
        elif not decorative and not _norm(img["alt"]):
            issues.append(f"{src}: empty alt but not marked decorative")
    return _result(name, not issues, issues, "every picture has alt text or is marked decorative with alt=\"\"",
                   input={"pictures": len(imgs)})

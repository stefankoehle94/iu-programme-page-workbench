"""Phase 5 comparison: the old iu.de page vs the new page, scored by the same code.

Spec: docs/superpowers/specs/2026-12-02-page-build-design.md, "Phase 5 comparison". Offline: reads
saved files only, never fetches, never calls a model.

  score_page(html, rules, cfg, report=None, fact_doc=None, glossary=None)
      -> {proxy: {"value": number, "detail": ...} | {"value": None, "not_measurable": why}}
  compare_programme(slug, root) -> {slug, name, status, old, new}
  write_comparison(root) -> docs/phase5_comparison.md + data/compare/summary.json

A proxy that can't be measured on a page is None with its reason, never 0.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.checks.text import (_body_lines, check_du, check_glossary, check_readability,
                                  check_seo, load_glossary, load_rules)

ROOT = Path(__file__).resolve().parents[1]
PROXIES = ("decision_coverage", "traceability", "one_next_step", "plain_german", "consistency",
           "seo_health")
NO_CLAIM_MARKUP = "no claim markup: claims can't be traced to a fact or source on this page"
ONE_PAGE = "one page alone; fact checking across pages and sources is a pipeline step"
NO_FACT_DOC = "no fact file for this page"
NO_MARKUP_NEW = "built page has no claim markup (data-sentence-id): a build bug, not a 0"
FAILED_GATES = re.compile(r"failed gates: ([^;)]*)")
NOT_RUN_IN_REASON = re.compile(r"; not run: ([^;)]*)")
# Site chrome (menus, header, footer) is not the programme's answer. It is removed before
# coverage and readability on BOTH pages: the old iu.de mega-menu is one 385-word line without a
# full stop, which would score readability 0 and put "Karriere" in every page's coverage.
CHROME = ["nav", "header", "footer", "[role=navigation]"]


def _nm(why: str) -> dict:
    return {"value": None, "not_measurable": why}


def _content_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select(", ".join(CHROME)):
        tag.decompose()
    return str(soup)


def _option_fields(root: Path = ROOT) -> set:
    path = root / "config/fact_fields.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return set(((data or {}).get("rules") or {}).get("option_list_fields") or [])


def _coverage(text: str, questions: dict) -> dict:
    if not questions:
        return _nm("no compare.questions in config/build.yaml")
    low = text.lower()
    detail, answered = {}, 0
    for key, terms in questions.items():
        hits = [low.find(t.lower()) for t in terms if t and t.lower() in low]
        if hits:
            answered += 1
            detail[key] = round(100 * min(hits) / max(len(low), 1), 1)
        else:
            detail[key] = None
    return {"value": round(answered / len(questions), 2), "detail": detail}


def _traceability(soup: BeautifulSoup, report: dict | None) -> dict:
    spans = soup.select("[data-sentence-id]")
    if not spans:
        return _nm(NO_CLAIM_MARKUP)
    with_facts = [s for s in spans if s.get("data-fact-ids")]
    trace = (report or {}).get("trace")
    # no report or no trace list: unknown, never 0
    unsupported = (sum(1 for t in trace if (t.get("judge") or {}).get("verdict") == "unsupported")
                   if isinstance(trace, list) else None)
    return {"value": round(100 * len(with_facts) / len(spans), 1),
            "detail": {"claims": len(spans), "with_facts": len(with_facts),
                       "unsupported": unsupported}}


def _label(tag) -> str:
    return re.sub(r"\s+", " ", tag.get_text(" ", strip=True)).strip().lower()


def _next_steps(soup: BeautifulSoup, content: BeautifulSoup, cta_terms: list[str]) -> dict:
    """One rule for every page: distinct labels of links/buttons in the content (menus, header,
    footer removed) that match compare.cta_terms. data-cta="primary" (only the new page has it)
    is reported as a detail, never as the value, so old and new are counted the same way."""
    if not cta_terms:
        return _nm("no compare.cta_terms in config/build.yaml")
    terms = [t.lower() for t in cta_terms if t]
    labels = sorted({_label(t) for t in content.find_all(["a", "button"])
                     if any(term in _label(t) for term in terms)} - {""})
    primary = soup.select('[data-cta="primary"]')
    return {"value": len(labels),
            "detail": {"by": "distinct next-step labels in the content (compare.cta_terms)",
                       "labels": labels,
                       "marked_primary": len({_label(t) for t in primary}) if primary else None}}


def _plain_german(html: str, content: str, rules: dict, glossary: dict) -> dict:
    r = check_readability(content, rules)
    if r.score is None:
        return _nm(f"readability: {'; '.join(r.issues)}")
    return {"value": r.score, "detail": {"du": check_du(html, rules).status,
                                         "glossary": check_glossary(html, glossary).status}}


def _consistency(soup: BeautifulSoup, fact_doc: dict | None, option_fields: set,
                 report: dict | None = None) -> dict:
    """Open fact conflicts + fields shown on the page with more than one value for the same
    study model (a page showing two durations for Fernstudium contradicts itself). Option-list
    fields (config/fact_fields.yaml option_list_fields: several valid options side by side, e.g.
    specialisations) are not contradictions."""
    if not soup.select("[data-sentence-id]"):
        # a page built by the pipeline (report or facts given) without claim markup is a bug
        return _nm(NO_MARKUP_NEW if (report or fact_doc) else ONE_PAGE)
    if fact_doc is None:
        return _nm(NO_FACT_DOC)
    conflicts = [c for c in fact_doc.get("conflicts") or []
                 if (c.get("status") or "open") != "resolved"]
    shown_ids = {i for t in soup.select("[data-fact-ids]")
                 for i in (t.get("data-fact-ids") or "").split()}
    values: dict[tuple, set] = {}
    for f in fact_doc.get("facts") or []:
        if f.get("id") in shown_ids and f.get("field") not in option_fields:
            # per variant (or scope): a 180-ECTS and a 240-ECTS price are not a contradiction
            key = (f.get("field"), f.get("model"), f.get("variant") or f.get("scope") or "")
            values.setdefault(key, set()).add(str(f.get("value")))
    shown_twice = sorted(f"{field} ({model or 'all models'}{', ' + var if var else ''})"
                         for (field, model, var), v in values.items() if len(v) > 1)
    return {"value": len(conflicts) + len(shown_twice),
            "detail": {"open_conflicts": len(conflicts), "shown_with_two_values": shown_twice}}


def _seo(html: str, soup: BeautifulSoup, rules: dict) -> dict:
    s = check_seo(html, rules)
    if s.score is None:
        return _nm(f"seo: {'; '.join(s.issues)}")
    meta = soup.find("meta", attrs={"name": "description"})
    robots = " ".join((m.get("content") or "").lower() for m in soup.find_all(
        "meta", attrs={"name": re.compile(r"^(robots|googlebot)$", re.I)}))
    return {"value": s.score,
            "detail": {"h1_count": len(soup.find_all("h1")),
                       "title": soup.title.get_text(strip=True) if soup.title else "",
                       "meta_description": (meta.get("content") or "").strip() if meta else "",
                       "noindex": "noindex" in robots, "issues": list(s.issues)}}


def score_page(html: str, rules: dict, cfg: dict, report: dict | None = None,
               fact_doc: dict | None = None, glossary: dict | None = None,
               option_fields: set | None = None) -> dict:
    """The six proxies for one page. Same code for the old and the new page. Coverage and
    readability read the content without site chrome; next steps, Du, glossary and SEO read the
    whole page (what a visitor sees)."""
    c = cfg.get("compare") or {}
    soup = BeautifulSoup(html, "html.parser")
    content = _content_html(html)
    content_soup = BeautifulSoup(content, "html.parser")
    text = " ".join(_body_lines(content))
    glossary = glossary if glossary is not None else load_glossary()
    option_fields = option_fields if option_fields is not None else _option_fields()
    return {"decision_coverage": _coverage(text, c.get("questions") or {}),
            "traceability": _traceability(soup, report),
            "one_next_step": _next_steps(soup, content_soup, c.get("cta_terms") or []),
            "plain_german": _plain_german(html, content, rules, glossary),
            "consistency": _consistency(soup, fact_doc, option_fields, report),
            "seo_health": _seo(html, soup, rules)}


# ---------- per programme ----------

def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _json(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _old_snapshot(root: Path, hub_url: str) -> Path | None:
    for meta in sorted((root / "data/sources").glob("*/meta.json")):
        if (json.loads(meta.read_text(encoding="utf-8")).get("url") or "").rstrip("/") == \
                (hub_url or "").rstrip("/"):
            snap = meta.parent / "snapshot.html"
            if snap.is_file():
                return snap
    return None


def status_of(report: dict) -> str:
    """auto_released | exception: <gap, …> (only a top-fact gap held it back) |
    exception: <reason>."""
    if report.get("status") == "auto_released":
        return "auto_released"
    dec = report.get("decision") or {}
    reason = dec.get("reason") or report.get("reason") or "no reason recorded"
    gaps = dec.get("top_fact_gaps") or []
    if dec.get("blocked_by"):          # structured (build since 2026-12-02)
        return ("exception: " + ", ".join(gaps) if dec["blocked_by"] == "top_fact_gap" and gaps
                else f"exception: {reason}")
    m = FAILED_GATES.search(reason)    # older reports: read the reason text
    failed = {g.strip() for g in m.group(1).split(",")} - {"", "none"} if m else None
    # gap-only: a round passed every gate (passed_round), or the only failed gate is top_facts
    # the build starts the reason with "not run:" when a required check that could not run
    # blocks; checks excused by a top-fact gap (decision.excused_not_run) don't
    nr = NOT_RUN_IN_REASON.search(reason)
    blocked_by_not_run = reason.startswith("not run:") or bool(
        nr and nr.group(1).strip() not in ("", "none"))
    if gaps and not blocked_by_not_run and (report.get("passed_round")
                                            or failed == {"top_facts"}):
        return "exception: " + ", ".join(gaps)
    return f"exception: {reason}"


def compare_programme(slug: str, root: Path = ROOT) -> dict:
    root = Path(root)
    cfg = _yaml(root / "config/build.yaml")
    rules = load_rules(root / "config/text_rules.yaml")
    glossary = load_glossary(root / "docs/glossary.yaml")
    options = _option_fields(root)
    prog = next((p for p in _yaml(root / "config/programmes.yaml")["programmes"]
                 if p["slug"] == slug), None)
    if prog is None:
        raise ValueError(f"{slug} is not in config/programmes.yaml")
    snap = _old_snapshot(root, prog.get("hub_url") or "")
    old = (score_page(snap.read_text(encoding="utf-8"), rules, cfg, glossary=glossary,
                      option_fields=options)
           if snap else {p: _nm("no saved snapshot of the old iu.de page") for p in PROXIES})
    out = {"slug": slug, "name": prog.get("name", slug),
           "old_source": str(snap.relative_to(root)) if snap else None, "old": old}
    page_dir = root / "data/pages" / slug
    report = _json(page_dir / "report.json")
    if not (page_dir / "default.html").is_file() or report is None:
        out.update(status="not built", new=None)
        return out
    out["status"] = status_of(report)
    out["new"] = score_page((page_dir / "default.html").read_text(encoding="utf-8"), rules, cfg,
                            report=report, fact_doc=_json(root / "data/facts" / f"{slug}.json"),
                            glossary=glossary, option_fields=options)
    return out


# ---------- the table ----------

def _num(p: dict) -> str:
    if p.get("value") is None:
        return "not measurable"
    v = p["value"]
    return f"{v:g}" if isinstance(v, float) else str(v)


CELLS = [  # (column, proxy, how to show one side)
    ("Decision questions answered", "decision_coverage",
     lambda p: "not measurable" if p["value"] is None
     else f"{sum(v is not None for v in p['detail'].values())}/{len(p['detail'])}"),
    ("Claims traced to facts", "traceability",
     lambda p: "not measurable" if p["value"] is None
     else f"{_num(p)} % ({'unknown' if p['detail']['unsupported'] is None else p['detail']['unsupported']}"
          f" unsupported)"),
    ("Next steps offered (target 1)", "one_next_step", _num),
    ("Readability · Du", "plain_german",
     lambda p: "not measurable" if p["value"] is None else f"{_num(p)} · Du {p['detail']['du']}"),
    ("Open contradictions", "consistency", _num),
    ("SEO basics", "seo_health",
     lambda p: "not measurable" if p["value"] is None
     else f"{_num(p)} (H1×{p['detail']['h1_count']}"
          f"{', noindex' if p['detail']['noindex'] else ''})"),
]


def render_markdown(results: list[dict]) -> str:
    lines = ["# Phase 5: old iu.de page vs new page", "",
             "Generated by `python -m pipeline.run compare` (pipeline/compare.py). Both pages are "
             "scored by the same code. Each cell reads **old → new**. \"not measurable\" means the "
             "page has no markup to measure it (never a 0). \"not built\" means there is no new "
             "page yet.", "",
             "| Programme | Status | " + " | ".join(c[0] for c in CELLS) + " |",
             "|---|---|" + "---|" * len(CELLS)]
    for r in results:
        cells = []
        for _, proxy, show in CELLS:
            new = show(r["new"][proxy]) if r["new"] else "not built"
            cells.append(f"{show(r['old'][proxy])} → {new}")
        status = r["status"].replace("|", "/")
        lines.append(f"| {r['name']} | {status} | " + " | ".join(cells) + " |")
    lines += ["", "Notes:",
              "- Old page = the saved hub snapshot named in each row of "
              "`data/compare/summary.json` (`old_source`).",
              "- Decision questions and readability read the page content without menus, header "
              "and footer, on both pages. Next steps, Du and SEO read the whole page.",
              "- Readability is Flesch-Amstad (0–100, higher is easier). It is not the build score "
              "named in the status column (\"score …, target 80\").",
              "- Claims traced: share of page sentences with fact ids. The rest are framing "
              "sentences (e.g. the invitation to the next step), which make no claim.",
              "- Decision questions count as answered when a term from config/build.yaml "
              "`compare.questions` appears (a coarse proxy: substring match).", ""]
    return "\n".join(lines)


def write_comparison(root: Path = ROOT) -> list[dict]:
    root = Path(root)
    results = [compare_programme(p["slug"], root)
               for p in _yaml(root / "config/programmes.yaml")["programmes"]]
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs/phase5_comparison.md").write_text(render_markdown(results), encoding="utf-8")
    (root / "data/compare").mkdir(parents=True, exist_ok=True)
    (root / "data/compare/summary.json").write_text(
        json.dumps({"programmes": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return results

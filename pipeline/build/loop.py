"""Writer → render → code checks → judge → score → reviser, until pass or max_rounds.

The loop itself (priorities, regression guard, oscillation) is pipeline/build/fix_loop.py; this
module builds the pieces it calls. Pass = every gate passes (no 'unsupported' verdict among
them), nothing partly backed or weak, the score reaches target_score and the fresh check agrees.
The pipeline then decides on its own and logs why (Stefan 2026-12-02):
auto_released = pass and no top fact (config/settings.yaml `top_facts`) is a gap;
exception     = anything else; the best page (never worse than an earlier one) is kept and the
                user is asked.
"""
from __future__ import annotations

import copy
import logging
import re
from html import escape as html_escape
from dataclasses import asdict

from pipeline.build import agents
from pipeline.build.term_research import key as _term_key
from pipeline.build.gates import (TONE_JUDGE_RULES, check_keyword_fit, check_tone_voice,
                                  missing_keywords, not_run, status, visible_text)
from pipeline.personalise.view_checks import run_view_gates
from pipeline.build.diagnose import diagnose, refinement, weak_sections
from pipeline.build.keyword_match import matches as kw_matches
from pipeline.build.guidelines import rules_for
from pipeline.build.inputs import (field_labels, heading_for, is_regular_price, keyword_plan, model_fields, not_for_degree, page_gaps, usable_facts,
                                   writer_input)
from pipeline.build.render import render
from pipeline.build import fix_loop, sticky, terms as glossary_terms
from pipeline.build import tone_kinds
from pipeline.build.tone_prefix import prefix_page

from pipeline.checks.text import CheckResult, check_glossary, paragraph_readability, check_readability, check_seo, fixed_terms, load_glossary, load_rules, readability_reach

log = logging.getLogger(__name__)

COVERAGE = {"yes": 1.0, "partly": 0.5, "no": 0.0}
SUPPORT = {"supported": 1.0, "partly": 0.5}


def score(judge: dict, page: dict, html: str, rules: dict, glossary: dict, cfg: dict, *,
          keyword_map: dict | None = None, skipped=()) -> dict:
    """Quality and SEO, 0–100 each (docs/verification_rubric.md §5). A part whose input is
    missing adds 0 and is listed in "not_run" — never full marks by default."""
    not_run_parts = []
    w = cfg["quality_weights"]
    verdicts = {v["id"]: v["verdict"] for v in judge.get("sentences") or []}
    facts = [s["id"] for sec in page["sections"] for s in sec["sentences"] if s["type"] == "fact"]
    support = sum(SUPPORT.get(verdicts.get(i), 0.0) for i in facts) / len(facts) if facts else 0.0
    if not facts:
        not_run_parts.append("support")
    if not judge.get("coverage"):
        not_run_parts.append("coverage")
    questions = [s["key"] for s in cfg["sections"] if s.get("question")]
    answers = {c["section"]: c["answer"] for c in judge.get("coverage") or []}
    for sec in page["sections"]:     # an empty section answers nothing, whatever the judge says
        if not sec["sentences"] and not sec.get("table"):
            answers[sec["key"]] = "no"
    coverage = (sum(COVERAGE.get(answers.get(q, "no"), 0.0) for q in questions) / len(questions)
                if questions else 0.0)
    if not questions and "coverage" not in not_run_parts:
        not_run_parts.append("coverage")
    read = check_readability(prose_html(page), rules)       # our own sentences only
    readability = (read.score or 0.0) / 100
    if status(read) == "not_run" or not any(s["sentences"] for s in page["sections"]):
        not_run_parts.append("readability")
    if glossary.get("forbidden"):
        gloss = 1.0 if check_glossary(html, glossary).passed else 0.0
    else:
        gloss = 0.0
        not_run_parts.append("glossary")
    quality = 100 * (w["support"] * support + w["coverage"] * coverage
                     + w["readability"] * readability + w["glossary"] * gloss)
    seo = check_seo(html, rules).score or 0.0
    kw = check_keyword_fit(page, html, keyword_map, skipped)
    if status(kw) == "not_run":
        not_run_parts.append("keyword_fit")      # the keyword item then earns 0 of its points
    seo = (seo + 0.2 * (kw.score or 0.0)) / 1.2  # keyword fit = a sixth 20-point SEO item
    weights = cfg["weights"]
    return {"quality": round(quality, 1), "seo": round(seo, 1), "not_run": not_run_parts,
            "keyword_fit": kw.score,
            "total": round(weights["quality"] * quality + weights["seo"] * seo, 1),
            "parts": {"support": round(support, 3), "coverage": round(coverage, 3),
                      "readability": round(readability, 3), "glossary": gloss}}


def _price_rule(build_cfg: dict, fact: dict) -> tuple[bool, str | None]:
    """(show?, label override) for a code-built value (Stefan: "Regular price, labelled").
    A price field without regular-price evidence is never shown: it can't be told apart from
    a promo amount."""
    pl = build_cfg.get("price_label") or {}
    if fact["field"] not in (pl.get("fields") or []):
        return True, None
    return (True, pl.get("regular")) if is_regular_price(fact) else (False, None)


def prose_html(page: dict) -> str:
    """Our own text only: one <p> per section with sentences (FAQ answers included), in page
    order. What readability is scored on (page builder's decision, 2026-12-02)."""
    return "".join("<p>" + html_escape(" ".join(s["text"] for s in sec["sentences"])) + "</p>"
                   for sec in page["sections"] if sec.get("sentences"))


def hardest_sentences(page: dict, rules: dict, k: int = 3) -> list[dict]:
    """The k sentences that pull the prose readability down most (lowest Flesch-Amstad first;
    5+ words), with id, text and score: the reviser's readability targets (Control 2026-12-04)."""
    scored = []
    for sec in page.get("sections") or []:
        for s in sec.get("sentences") or []:
            got = paragraph_readability("<p>" + html_escape(s.get("text") or "") + "</p>", rules)
            if got and got[0]["score"] is not None:
                scored.append({"id": s["id"], "text": s["text"], "score": round(got[0]["score"], 1),
                               "words": len((s.get("text") or "").split())})
    scored.sort(key=lambda x: (x["score"], -x["words"]))
    return [{k_: v for k_, v in x.items() if k_ != "words"} for x in scored[:k]]


def _tables(section: dict, usable: list[dict], labels: dict,
            build_cfg: dict | None = None) -> list[dict]:
    """Per-study-model rows for this section's model-scoped fields, straight from facts."""
    rows, seen = [], set()
    for f in sorted(usable, key=lambda f: f["id"]):
        if f["field"] in (section.get("fields") or []) and f["field"] in labels and f.get("model"):
            show, label = _price_rule(build_cfg or {}, f)
            if not show or (f["model"], f["field"]) in seen:
                continue
            seen.add((f["model"], f["field"]))
            rows.append({"model": f["model"], "field": f["field"],
                         "label": label or labels[f["field"]],
                         "value": f["value"], "fact_id": f["id"]})
    return rows


def fact_box(usable: list[dict], build_cfg: dict, labels: dict) -> list[dict]:
    """"Kurz und knapp": one entry per (field, study model) from usable facts, built by code.
    Order: config fields, then model name (no model first). A field without a fact is left out."""
    fields = (build_cfg.get("fact_box") or {}).get("fields") or []
    # per (field, model) the fact at the programme level wins over a deeper one (a page
    # section of the source)
    page_scope, depth = "", 0

    def _depth(f):
        return len([x for x in str(f.get("scope") or "").split("/") if x])

    def closeness(f):
        same = "/".join(x for x in str(f.get("scope") or "").split("/") if x) == page_scope
        return (not same, abs(_depth(f) - depth), f["id"])
    seen, out = set(), []
    for f in sorted(usable, key=closeness):
        if _depth(f) > max(depth, 1):   # a variant's value never stands in for its study model's
            continue
        show, label = _price_rule(build_cfg, f)
        if show and f["field"] in fields and (f["field"], f.get("model")) not in seen:
            seen.add((f["field"], f.get("model")))
            out.append({"field": f["field"], "label": label or labels.get(f["field"], f["field"]),
                        "model": f.get("model"), "value": f["value"], "fact_id": f["id"]})
    return sorted(out, key=lambda e: (fields.index(e["field"]), e["model"] is not None,
                                      e["model"] or ""))


MODEL_FIELDS = ("duration", "price", "ects")   # default; config/build.yaml study_models.fields


def study_models(fact_box: list[dict], model_gaps: list[dict] | None = None,
                 fields=MODEL_FIELDS) -> list[dict]:
    """Per study model, for IU's model tiles (Design system, 2026-12-02): built only from the
    fact box after unsupported values are dropped, so every value was judged. A field without
    this model's own entry stays null and is listed in gaps when the fact doc says so; a value
    is never borrowed from another model or the model's family."""
    out: dict[str, dict] = {}

    def entry_for(m):
        return out.setdefault(m, {"model": m, "family": m, **{f: None for f in fields},
                                  "fact_ids": {}, "gaps": [], "price_label": None})
    for e in fact_box or []:
        m = e.get("model")
        if not m or e.get("field") not in fields:
            continue
        entry = entry_for(m)
        if entry[e["field"]] is None:
            entry[e["field"]] = e["value"]
            entry["fact_ids"][e["field"]] = e["fact_id"]
            if e["field"] == "price":
                entry["price_label"] = e.get("label")
    for g in model_gaps or []:            # a model with only gaps still gets its tile
        if g.get("model") and g.get("field") in fields:
            entry_for(g["model"])
    names = sorted(out)
    for m in names:
        parents = [p for p in names if p != m and m.startswith(p + " ")]
        out[m]["family"] = max(parents, key=len) if parents else m
        out[m]["gaps"] = sorted({g["field"] for g in model_gaps or []
                                 if g.get("model") == m and g.get("field")})
    return [out[m] for m in names]


def model_links(facts: list[dict]) -> dict[str, str]:
    """Study model -> IU's live page for it (the user 2026-12-03: "Link to live iu.de pages"):
    the URL of that model's own facts (layer study_model) on an iu.de host. Never hard-coded;
    later our own model pages (parked since the reset)."""
    from urllib.parse import urlsplit
    out: dict[str, str] = {}
    for f in sorted(facts or [], key=lambda f: f.get("id") or ""):
        url, model = f.get("url") or "", f.get("model")
        host = urlsplit(url).netloc.lower()
        if (model and f.get("layer") == "study_model" and f.get("authority", "iu") == "iu"
                and (host == "iu.de" or host.endswith(".iu.de"))):
            out.setdefault(model, url)
    return out


def model_family(model: str | None, links: dict) -> str | None:
    """The linked model a (variant) model belongs to: itself, or the shortest linked name it
    starts with ("Fernstudium Vollzeit" -> "Fernstudium")."""
    if not model:
        return None
    hits = [k for k in links if model == k or model.startswith(k + " ")]
    return min(hits, key=len) if hits else None


def _model_blocks(sentences: list[dict], by_id: dict, links: dict) -> list[dict]:
    """One block per model, in order of appearance; sentences citing no model fact form the
    intro block (model None) first. A block's url is that model's live iu.de page."""
    blocks: dict = {}
    for s in sentences:
        models = [by_id[i].get("model") for i in s.get("fact_ids") or [] if i in by_id]
        fam = next((model_family(m, links) for m in models if model_family(m, links)), None)
        blocks.setdefault(fam, []).append(s["id"])
    order = ([None] if None in blocks else []) + [m for m in blocks if m is not None]
    return [{"model": m, "url": links.get(m) if m else None, "sentence_ids": blocks[m]}
            for m in order]


def eyebrow(fact_box: list[dict], facts_by_id: dict | None = None,
            marker: str | None = None) -> dict | None:
    """Hero eyebrow: the judged study_models values in fact-box order; None when none is left.
    With a marker (config eyebrow.proposed_by, IU · 2's "rule:model_page"), only facts that
    marker proposed count: one per model page, never a combined list."""
    entries = [e for e in fact_box or [] if e.get("field") == "study_models"
               and (marker is None
                    or ((facts_by_id or {}).get(e["fact_id"]) or {}).get("proposed_by") == marker)]
    if not entries:
        return None
    return {"text": " / ".join(e["value"] for e in entries),
            "fact_ids": [e["fact_id"] for e in entries]}


def _faq_items(out: dict, keyword_map: dict | None,
               faq_plan: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """FAQ answers to keep: the question is a faq keyword from the map or a picked question
    (pipeline/build/faq.py; case-insensitive, exact) and the answer has at least one fact
    sentence; a picked question's answer cites only its matched facts. (kept, dropped)."""
    from pipeline.build.faq import answer_problem, norm
    asked = {(k.get("keyword") or "").strip().lower(): k["keyword"].strip()
             for k in (keyword_map or {}).get("keywords") or []
             if k.get("target") == "faq" and (k.get("keyword") or "").strip()}
    picked = {norm(p["question"]).lower(): p for p in faq_plan or []}
    asked.update({k: p["question"] for k, p in picked.items()})
    kept, dropped = [], []
    for item in out.get("faq") or []:
        q = item.get("question", "").strip()
        if q.lower() not in asked:
            dropped.append({"question": q, "reason": "not a faq keyword in the keyword map"
                            + (" or a picked question" if picked else "")})
        elif not any(s.get("type") == "fact" for s in item.get("sentences") or []):
            dropped.append({"question": q, "reason": "the answer has no fact sentence"})
        elif q.lower() in picked and answer_problem(item.get("sentences") or [],
                                                    picked[q.lower()].get("fact_ids")):
            dropped.append({"question": q, "reason": answer_problem(
                item["sentences"], picked[q.lower()].get("fact_ids"))})
        else:
            kept.append({"question": asked[q.lower()], "sentences": item["sentences"]})
    return kept, dropped


RANK = {"fail": 2, "not_run": 1, "pass": 0}


def _worst(statuses) -> str:
    return max(statuses, key=lambda x: RANK.get(x, 1), default="not_run")


def _has_part(c: dict, by_name: dict, has_variants: bool | None) -> bool:
    """Does an only_with_variants catalogue check apply to this page?"""
    if has_variants is not None:
        return has_variants
    return any(m in by_name for m in c.get("members") or [])


def catalogue_rows(rows: list[dict], catalogue: dict, has_variants: bool | None = None) -> list[dict]:
    """Code check rows → catalogue rows (config build.yaml `checks`, the user 2026-12-03): one row
    per catalogue check, status = worst member, a member without a row = not_run (never a pass).
    A hidden_unless_fail row is dropped only while it passes (not_run still shows); it is marked pipeline_error.
    A row flagged only_with_variants is left out when the page has no variants block
    (`has_variants`; when the caller cannot say, when none of its members ran). On a page with
    variants a member that has no result is not_run, never left out.
    Code rows no catalogue check lists stay as they are (never silently dropped)."""
    by_name = {r.get("name"): r for r in rows}
    out, used = [], set()
    for key, c in catalogue.items():
        members = []
        for m in c.get("members") or []:
            used.add(m)
            members.append(by_name.get(m) or {"name": m, "status": "not_run"})
        if c.get("only_with_variants") and not _has_part(c, by_name, has_variants):
            continue                  # a page without a variants block never ran it: no row, no noise
        worst = _worst([m.get("status") or "not_run" for m in members])
        if c.get("hidden_unless_fail") and worst == "pass":   # not_run still shows (no vacuous pass)
            continue
        out.append({"name": key, "label": c.get("label", key), "status": worst,
                    "members": members, "owner": c.get("owner"),
                    "pipeline_error": bool(c.get("hidden_unless_fail")),
                    **{f: c.get(f) for f in ("ui_line", "threshold", "pass_example",
                                              "fail_example")}})
    return out + [r for r in rows if r.get("name") not in used]


def readability_gap(target, score, reach: dict) -> float:
    """Points below the readability target that are worth a reviser round. 0 when there is
    no target, the target is met, or the subject's words put it out of reach (readability_reach)."""
    if target is None or score is None or not (reach or {}).get("reachable", True):
        return 0.0
    return round(max(0.0, target - score), 1)


def group_checks(rows: list[dict], groups: list[dict], catalogue: dict | None = None,
                 has_variants: bool | None = None) -> list[dict]:
    """Check rows ({name, status, …}) into config check_groups, in config order. With a catalogue
    the rows are first merged into catalogue rows (catalogue_rows; `has_variants` says whether
    the page has a variants block). A group's status is the worst of its catalogue rows (also
    hidden passing ones) and its visible rows, raw rows the catalogue doesn't list included
    (fail > not_run > pass); a group with no member here is not_run. A row no group lists goes
    into a last group "ungrouped" (never silently dropped)."""
    row_status = {}
    if catalogue:
        by_name = {r.get("name"): r.get("status") or "not_run" for r in rows}
        row_status = {k: _worst([by_name.get(m, "not_run") for m in c.get("members") or []])
                      for k, c in catalogue.items()
                      if not (c.get("only_with_variants") and not _has_part(c, by_name, has_variants))}
        rows = catalogue_rows(rows, catalogue, has_variants)
    out, seen = [], set()
    for g in groups or []:
        listed = list(g.get("checks") or [])
        if catalogue and listed and all(k in catalogue and k not in row_status for k in listed):
            continue                  # a group of only_with_variants checks, none ran: no group
        members = sorted((r for r in rows if r.get("name") in set(listed)),
                         key=lambda r: listed.index(r["name"]))
        seen |= {r.get("name") for r in members}
        out.append({"key": g["key"], "label": g["label"],
                    # a hidden passing row is not listed, but it still counts for its group
                    "status": _worst([row_status[k] for k in listed if k in row_status]
                                     + [r.get("status") or "not_run" for r in members]
                                     or ["not_run"]),
                    "checks": members})
    rest = [r for r in rows if r.get("name") not in seen]
    if rest:
        out.append({"key": "ungrouped", "label": "Not in a group",
                    "status": _worst([r.get("status") or "not_run" for r in rest]),
                    "checks": rest})
    return out


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", str(text or ""))


def h1_heading(programme: dict, keyword_map: dict | None, build_cfg: dict,
               degree_facts: list[dict]) -> dict:
    """The H1 and its subline (the user, 2026-12-02): the H1 is the primary keyword as an exact
    phrase, in display case (programme-name words keep the name's casing, config h1_nouns are
    capitalised, the rest lower case); the degree sits in the subline ("Bachelor · B.A."),
    never between the keyword's words. Without a usable primary that names the programme:
    the h1 template. Returns {h1, subline, fact_ids, keyword, why}."""
    from pipeline.build.gates import _primary_and_variant
    from pipeline.facts import degree_level
    name, short = programme["name"], str(programme.get("short_name") or "").strip()
    primary = (_primary_and_variant(keyword_map)[0] or {}).get("keyword", "").strip()
    known = {w.lower(): w for w in _words(name) + _words(short)}
    nouns = {n.lower(): n for n in build_cfg.get("h1_nouns") or []}
    kw_words = [w.lower() for w in _words(primary)]
    names_programme = bool(kw_words) and (
        {w.lower() for w in _words(name)} <= set(kw_words)
        or (short and {w.lower() for w in _words(short)} <= set(kw_words)))
    if names_programme:
        words = [known.get(w) or nouns.get(w) or w for w in kw_words]
        h1 = " ".join(words)
        h1 = h1[:1].upper() + h1[1:]
        if short and not {w.lower() for w in _words(name)} <= set(kw_words):
            h1 += f": {name}"                  # the short name alone: say the full name too
        why = (f"H1 = primary keyword '{primary}' as an exact phrase (config h1_nouns for "
               "capitals)")
    else:
        h1 = (build_cfg["h1_short"].format(short=short, name=name) if short
              else build_cfg["h1"].format(name=name))
        why = ("H1 from the h1 template: " + (f"the primary keyword '{primary}' does not name "
               "the programme" if primary else "no primary keyword in the keyword map"))
    degree = sorted(degree_facts, key=lambda f: f["id"])[:1]
    subline, ids = None, []
    if degree:
        short_deg = re.findall(r"\(([^()]+)\)", degree[0]["value"])
        deg = short_deg[0] if short_deg else degree[0]["value"]
        level = degree_level(deg)
        subline = (build_cfg.get("h1_subline", "{level} · {degree}")
                   .format(level=level.capitalize(), degree=deg) if level else deg)
        ids = [degree[0]["id"]]
        why += f"; the degree '{deg}' sits in the subline, never between the keyword's words"
    return {"h1": h1, "subline": subline, "fact_ids": ids, "keyword": primary or None,
            "why": why}


def assemble(out: dict, programme: dict, usable: list[dict], build_cfg: dict, *,
             keyword_map: dict | None = None, faq_plan: list[dict] | None = None) -> dict:
    """Writer output → page.json: fixed headings, sentence ids s1…sN, code-built tables, CTA,
    and the FAQ section (questions from the keyword map, answers as normal page sentences)."""
    by_key = {s["key"]: s for s in out["sections"]}
    labels = model_fields()
    faq_kept, faq_dropped = _faq_items(out, keyword_map, faq_plan)
    # the FAQ is code-owned: every picked question is on the page under its picked heading;
    # one the writer/reviser left out or renamed is answered from its facts' quotes
    from pipeline.build.faq import code_answer, norm as _norm
    have = {_norm(k["question"]).lower() for k in faq_kept}
    faq_filled, faq_unanswered = [], []
    by_fact = {f["id"]: f for f in usable}
    for p in faq_plan or []:
        if _norm(p["question"]).lower() in have:
            continue
        sents = code_answer(p, by_fact, build_cfg.get("faq_yes_no_openers"))
        if sents:
            faq_kept.append({"question": p["question"], "sentences": sents})
            faq_filled.append({"id": p["id"], "question": p["question"],
                               "reason": "the writer/reviser left it out or renamed it; "
                                         "answered from its fact's quote"})
        else:
            faq_unanswered.append(p["id"])
    if faq_plan:                                # picked questions first, in pick order
        order = {_norm(p["question"]).lower(): i for i, p in enumerate(faq_plan)}
        faq_kept.sort(key=lambda k: order.get(_norm(k["question"]).lower(), len(order)))
    links = model_links(usable)
    sections, n = [], 0

    def numbered(raw):
        nonlocal n
        result = []
        for s in raw:
            n += 1
            result.append({"id": f"s{n}", "text": s["text"], "type": s["type"],
                           "fact_ids": list(s.get("fact_ids") or [])})
        return result

    for sec in build_cfg["sections"]:
        entry = {"key": sec["key"], "heading": sec.get("heading")}
        if sec["key"] == "faq":
            entry["sentences"], entry["faq"] = [], []
            for item in faq_kept:
                answer = numbered(item["sentences"])
                entry["sentences"] += answer
                entry["faq"].append({"question": item["question"],
                                     "sentence_ids": [s["id"] for s in answer]})
            entry["table"] = []
        else:
            entry["sentences"] = numbered((by_key.get(sec["key"]) or {}).get("sentences") or [])
            if build_cfg.get("basics"):
                # overview basics: ONE table on the page, the cost & time table (spec §4.5)
                from pipeline.build.blocks import build_cost_time, table_rows
                entry["table"] = (table_rows(build_cost_time(usable, links))
                                  if sec["key"] == "cost_time" else [])
            else:
                entry["table"] = [] if sec.get("models_only") else _tables(sec, usable, labels, build_cfg)
            if sec.get("models_only"):
                entry["blocks"] = _model_blocks(entry["sentences"], {f["id"]: f for f in usable},
                                                links)
        sections.append(entry)
    head = h1_heading(programme, keyword_map, build_cfg,
                      [f for f in usable if f["field"] == "degree"])
    page = _assembled(out, programme, usable, build_cfg, head, sections, links, faq_dropped,
                      faq_filled, faq_unanswered, faq_plan)
    if build_cfg.get("basics"):
        from pipeline.build.blocks import attach_images, image_log, set_blocks
        set_blocks(page, usable, build_cfg, interactive_kind(build_cfg))
        from pipeline.personalise.variants import safe_build_variants
        page["variants"] = safe_build_variants(page, usable, build_cfg, _out_hooks(out))
        attach_images(page, image_log(programme["slug"], _root()))
        from pipeline.build.seo import set_seo
        set_seo(page, usable, programme, build_cfg)
    return page


def _default_hook_fallback(programme: dict) -> str | None:
    """config/personalisation.yaml interests.default.hook.fallback with the programme's name,
    verbatim; None when not configured or the spec can't be read."""
    try:
        from pipeline.personalise.spec import load_spec
        tpl = (((load_spec().get("interests") or {}).get("default") or {}).get("hook") or {}).get("fallback")
    except Exception as e:                      # noqa: BLE001 - no fallback, the old behaviour
        log.warning("default hook fallback unavailable: %s", e)
        return None
    name = str(programme.get("name") or "").strip()
    return tpl.replace("{programme}", name) if tpl and name else None


def _out_hooks(out: dict) -> dict[str, str]:
    """The writer's hook lines by interest, trimmed, empty ones left out. An older output with
    only the single `hook` string is {"default": hook}."""
    raw = dict(out.get("hooks") or {})
    if not raw and out.get("hook"):
        raw = {"default": out["hook"]}
    return {k: str(v).strip() for k, v in raw.items() if str(v or "").strip()}


def _keep_given_hooks(out: dict, page: dict) -> dict:
    """A reviser answer never drops an interest's hook: every hook of the page it revises that
    the answer does not return stays as it was (an answer without any hook keeps them all)."""
    from pipeline.build.basics_checks import hook_entries
    hooks = _out_hooks(out)
    missing = {name: str(h["text"]).strip() for name, h in hook_entries(page).items()
               if name not in hooks}
    if not missing:
        return out
    return {**out, "hooks": {**hooks, **missing}}


def _hook_interests(usable: list[dict], keyword_map: dict | None = None) -> dict:
    """The writer's list of interests whose needs hold for this programme: each with its hook
    topic and the facts of its from_fields (spec §6.3). A broken spec = no list (default hook
    only); the variants block logs the spec problem itself."""
    try:
        from pipeline.build.inputs import _brief
        from pipeline.personalise.spec import load_spec
        from pipeline.personalise.place import interest_keywords
        from pipeline.personalise.variants import eligible_interests
        spec = load_spec()
        kws = interest_keywords(keyword_map, spec.get("ad_keyword_interest"))
        rows = [{"interest": name, **({"keywords": kws[name]} if kws.get(name) else {}), "topic": (rule.get("hook") or {}).get("topic"),
                 "facts": [_brief(f) for f in usable
                           if f["field"] in ((rule.get("hook") or {}).get("from_fields") or [])]}
                for name, rule in eligible_interests(spec, usable)]
    except Exception as e:                      # noqa: BLE001 - the page must still build
        log.warning("hook interests unavailable, default hook only: %s", e)
        return {}
    return {"interests": rows} if rows else {}


def _interest_topics() -> dict[str, str]:
    """Interest -> the topic its hook must speak to (config/personalisation.yaml hook.topic). A
    broken spec = none: the judge then gives no topic verdict and the check is "not run"."""
    try:
        from pipeline.personalise.spec import load_spec
        return {name: str((rule.get("hook") or {}).get("topic") or "")
                for name, rule in (load_spec().get("interests") or {}).items()}
    except Exception as e:                      # noqa: BLE001 - the judge call must still go out
        log.warning("interest topics unavailable, no topic verdicts: %s", e)
        return {}


def _ran_with_input(check) -> bool:
    """The check ran with its config and found something to look at: its input is non-empty.
    The merged per-view bookkeeping (`views`, `failing_views`) is not an input."""
    return bool({k: v for k, v in (getattr(check, "input", None) or {}).items()
                 if k not in ("views", "failing_views", "view_labels")})


def _failed_hooks(page: dict, verdict: dict | None, build_cfg: dict,
                  gates: list | None = None) -> dict[str, str]:
    """Interest -> why, for every alternative hook the code check or the judge still fails. A
    hook also counts as failed when a check fails only in that interest's own views (never in
    a default view or another interest's): the hook is what differs there."""
    from pipeline.build.basics_checks import check_hook_framing
    failed: dict[str, str] = {}
    res = check_hook_framing(page, build_cfg)
    for issue in (res.issues if status(res) == "fail" else []):
        name, _, why = issue[len("hook "):].partition(": ")
        failed.setdefault(name, why)
    for v in (verdict or {}).get("sentences") or []:
        if str(v.get("id", "")).startswith("hook:") and v.get("verdict") != "framing_ok":
            failed.setdefault(v["id"][5:], str(v.get("reason") or v.get("verdict")))
        elif str(v.get("id", "")).startswith("hook:") and v.get("topic") == "off_topic" \
                and v["id"] != "hook:default":
            failed.setdefault(v["id"][5:], "the hook does not speak to its interest's topic: "
                              + str(v.get("reason") or "off topic"))
    for g in gates or []:
        views = (g.input or {}).get("failing_views") if isinstance(g.input, dict) else None
        if status(g) != "fail" or not views:
            continue
        owners = {m.group(1) if m else None for m in (re.match(r"view (\S+) × ", v) for v in views)}
        if len(owners) == 1 and None not in owners and next(iter(owners)) != "default":
            who = next(iter(owners))
            failed.setdefault(who, f"{g.name} fails in its views: {(g.issues or [''])[0]}"[:300])
    return failed


def _root():
    from pipeline.build.render import ROOT
    return ROOT


def interactive_kind(build_cfg: dict) -> str:
    """config/page_types.yaml overview.interactive (finder | calculator | boxes; later A/B)."""
    if build_cfg.get("interactive"):
        return build_cfg["interactive"]
    from pipeline.build.request import load_page_types
    return (load_page_types()["page_types"]["overview"].get("interactive") or "finder")


def _assembled(out, programme, usable, build_cfg, head, sections, links, faq_dropped, faq_filled,
               faq_unanswered, faq_plan) -> dict:
    return {"programme": programme["slug"], "title": out["title"],
            "meta_description": out["meta_description"], "h1": head["h1"],
            "h1_subline": head["subline"], "h1_fact_ids": head["fact_ids"],
            # judged and gated like before; the overview no longer SHOWS it (spec §4.5, render):
            # the study-model tiles and the eyebrow read only these judged values
            "fact_box": fact_box(usable, build_cfg, field_labels()),
            "sections": sections, "cta": dict(build_cfg["cta"]), "faq_dropped": faq_dropped,
            "faq_filled": faq_filled, "faq_unanswered": faq_unanswered,
            "model_links": links,
            # the picked questions (None = no questions file): gate faq_questions reads them
            **({"faq_plan": [{k: p[k] for k in ("id", "question", "fact_ids")} for p in faq_plan]}
               if faq_plan is not None else {}),
            # overview basics (2026-12-04): the hero block; code fills chips and proof
            **({"hero": {**({"hook": {"text": _out_hooks(out)["default"]}}
                            if _out_hooks(out).get("default") else {}),
                         "chips": [], "proof": []}} if build_cfg.get("basics") else {})}


def _copied_values(page: dict) -> list[tuple[str, str, dict]]:
    """Values code copied from facts onto the page: (judge id, where, entry)."""
    out = [(f"box:{e['fact_id']}", "fact_box", e) for e in page.get("fact_box") or []]
    out += [(f"table:{r['fact_id']}", sec["key"], r)
            for sec in page["sections"] for r in sec.get("table") or []]
    if "hero" in page:            # overview basics: chips, proof, cards, lead, contact (2026-12-04)
        from pipeline.build.blocks import block_values
        out += block_values(page)
    return out


def _drop_unsupported_values(page: dict, judge: dict) -> tuple[dict, list[dict], dict]:
    """A copied value (fact box, table) the judge doesn't call `supported` leaves the page:
    the value is the extractor's summary and may say more than the quote."""
    verdicts = {v["id"]: v for v in judge["sentences"]}
    copied = _copied_values(page)
    # one value, one decision: rejected in one place → off the page everywhere
    rejected = {e["fact_id"] for vid, _, e in copied
                if (verdicts.get(vid) or {}).get("verdict") != "supported"}
    dropped = [{"fact_id": e["fact_id"], "where": where, "value": e["value"],
                "verdict": (verdicts.get(vid) or {}).get("verdict", "no verdict"),
                "reason": (verdicts.get(vid) or {}).get("reason", "judge gave no verdict")}
               for vid, where, e in copied
               if (verdicts.get(vid) or {}).get("verdict") != "supported"]
    page = copy.deepcopy(page)
    page["fact_box"] = [e for e in page.get("fact_box") or [] if e["fact_id"] not in rejected]
    for sec in page["sections"]:
        sec["table"] = [r for r in sec.get("table") or [] if r["fact_id"] not in rejected]
    if "hero" in page:
        from pipeline.build.blocks import drop_rejected, drop_rejected_variants
        drop_rejected(page, rejected)
        drop_rejected_variants(page, rejected)
    gone = {vid for vid, _, e in copied if e["fact_id"] in rejected}
    judge = {**judge, "sentences": [v for v in judge["sentences"] if v["id"] not in gone]}
    return page, dropped, judge


def rename_institution(page: dict, inst: dict | None) -> tuple[dict, list[str]]:
    """IU's name comes from config (build.yaml institution), never from an old source wording
    („IUBH Internationale Hochschule" -> „IU Internationale Hochschule"; Control 2026-12-03).
    Returns (page, ids of the texts changed). Longest old name first, whole words only."""
    inst = inst or {}
    pairs = sorted(((o, inst.get("name") if " " in o else inst.get("short"))
                    for o in inst.get("old_names") or []), key=lambda p: -len(p[0]))
    pairs = [(o, n) for o, n in pairs if n]
    if not pairs:
        return page, []
    page, changed = copy.deepcopy(page), []

    def fix(text):
        for old, new in pairs:
            text = re.sub(rf"(?<![\wäöüß]){re.escape(old)}(?![\wäöüß])", new, text)
        return text
    for key in ("title", "meta_description"):
        if isinstance(page.get(key), str) and fix(page[key]) != page[key]:
            page[key] = fix(page[key])
            changed.append(key)
    for sec in page["sections"]:
        for s in sec.get("sentences") or []:
            new = fix(s["text"])
            if new != s["text"]:
                s["text"] = new
                changed.append(s["id"])
    return page, changed


def route_tone_cells(page: dict, verdict: dict, plain: dict) -> tuple[dict, dict, list[dict]]:
    """A tone finding on a value the code copied (fact box, table) never stays: that value
    leaves the box/table from now on (`plain`: fact_id -> why, kept across rounds) and the
    fact is still said in plain words in the sentences (Control 2026-12-03). Returns the page,
    the verdict without those findings, and the new log entries."""
    new = []
    for f in verdict.get("tone") or []:
        vid = str(f.get("id") or "")
        if vid.startswith(("box:", "table:")):
            fid = vid.split(":", 1)[1]
            if fid not in plain:
                plain[fid] = f"tone ({f.get('rule')}): '{f.get('evidence')}' is source wording"
                new.append({"fact_id": fid, "where": vid.split(":")[0],
                            "evidence": f.get("evidence"), "reason": plain[fid]})
    if not plain:
        return page, verdict, new
    page = copy.deepcopy(page)
    page["fact_box"] = [e for e in page.get("fact_box") or [] if e["fact_id"] not in plain]
    for sec in page["sections"]:
        sec["table"] = [r for r in sec.get("table") or [] if r["fact_id"] not in plain]
    gone = {f"{p}:{fid}" for fid in plain for p in ("box", "table")}
    verdict = {**verdict, "tone": [f for f in verdict.get("tone") or [] if f.get("id") not in gone],
               "sentences": [v for v in verdict.get("sentences") or [] if v.get("id") not in gone]}
    return page, verdict, new


def _faq_swap(page, verdict, plan, pick, fails, unanswered, given, report, n, *,
              openers=(), facts_by_id=None, filled=()) -> None:
    """Keep the FAQ to questions the facts answer (the user 2026-12-07: "fix all the FAQ issues
    ... I need all pages to be green", never invent). Mutates plan, fails, given and report.

    - No answer this round (the writer left it out, code may not fill it): out at once, logged
      as an FAQ gap. The writer leaves a question out when no fact answers it; asking again
      only fails another round.
    - A yes/no answer without „Ja"/„Nein" first, or a code-filled answer the judge finds not
      backed: out at once (no fact says Ja or Nein; a fixed quote can't be revised).
    - A writer's answer the judge finds not backed gets one retry, out on the second.
    - A reserve question comes in only when code can answer it from its fact's quote (a
      W-question with a usable quote), so a swap never brings in another unanswerable one.
    """
    import re
    from pipeline.build.faq import code_answer, is_yes_no, norm as _norm
    bad = {v["id"] for v in verdict.get("sentences") or []
           if v.get("verdict") in ("partly", "unsupported", "framing_has_claim")}
    sec = next((s for s in page["sections"] if s["key"] == "faq"), None) or {}
    by_id = {s["id"]: s for s in sec.get("sentences") or []}
    code_filled = {_norm(f).lower() for f in filled or []}

    def not_ja_nein(i) -> bool:
        if not is_yes_no(i.get("question") or "", openers):
            return False
        first = next((by_id[x]["text"] for x in i.get("sentence_ids") or [] if x in by_id), "")
        return not re.match(r"\s*(ja|nein)\b", first, re.I)

    items = {_norm(i["question"]).lower(): i for i in sec.get("faq") or []}
    out = []
    for p in list(plan):
        key = _norm(p["question"]).lower()
        i = items.get(key)
        if p["id"] in unanswered or i is None:
            out.append((p, "no fact answers it: the writer left it out and code may not fill "
                           "it (an FAQ gap, never a guess)", True))
            continue
        if not_ja_nein(i):
            out.append((p, "a yes/no question its facts don't answer with Ja or Nein", False))
            continue
        if set(i.get("sentence_ids") or []) & bad:
            fails[p["id"]] = fails.get(p["id"], 0) + 1
            if key in code_filled:
                out.append((p, "its answer from the fact's quote is not backed for this question", False))
            elif fails[p["id"]] >= 2:
                out.append((p, "its answer failed the support check twice", False))
    # out of THIS page too, not only from the next round on: a reverted next round would
    # otherwise keep the failing answer on the kept page (Control 2026-12-07, real runs)
    gone_q = {_norm(p["question"]).lower() for p, _, _ in out}
    gone_ids = {x for k, i in items.items() if k in gone_q for x in i.get("sentence_ids") or []}
    if gone_q and sec:
        sec["faq"] = [i for i in sec.get("faq") or [] if _norm(i["question"]).lower() not in gone_q]
        sec["sentences"] = [s for s in sec.get("sentences") or [] if s["id"] not in gone_ids]
        verdict["sentences"] = [v for v in verdict.get("sentences") or [] if v.get("id") not in gone_ids]
        gone_text = {s["text"] for s in (by_id.get(x) for x in gone_ids) if s}
        if isinstance(verdict.get("tone"), list):      # a removed answer fails no tone check
            verdict["tone"] = [f for f in verdict["tone"]
                               if not any(str((f or {}).get("evidence") or "") and
                                          str(f["evidence"]) in t for t in gone_text)]
        # no fact answers it = an FAQ gap; a bad answer taken off = removed (both are no miss)
        page["faq_left_out"] = list(dict.fromkeys(list(page.get("faq_left_out") or [])
                                                  + [p["id"] for p, _, g in out if g]))
        page["faq_removed"] = list(dict.fromkeys(list(page.get("faq_removed") or [])
                                                 + [p["id"] for p, _, g in out if not g]))
    used = {p["id"] for p in plan} | {s["id"] for s in report.get("faq_swapped") or []}

    def answerable(r) -> bool:
        return facts_by_id is None or bool(code_answer(r, facts_by_id, openers))

    for p, why, gap in out:
        nxt = next((r for r in pick.get("skipped") or [] if r.get("reserve")
                    and r["id"] not in used and answerable(r)), None)
        i = plan.index(p)
        if nxt:
            plan[i] = {k: nxt[k] for k in ("id", "question", "topic", "seen", "fact_ids")} | {
                "why": f"swapped in for '{p['question']}' ({why})"}
            used.add(nxt["id"])
        else:
            plan.pop(i)
        report.setdefault("faq_swapped", []).append(
            {"round": n, "id": p["id"], "question": p["question"], "reason": why,
             "replaced_by": nxt["id"] if nxt else None})
        if gap:
            report.setdefault("faq_gaps", []).append(
                {"round": n, "id": p["id"], "question": p["question"], "reason": why})
    if out:
        given["faq_questions"] = [q for q in given.get("faq_questions") or []
                                  if q not in {p["question"] for p, _, _ in out}]
        given["faq_questions"] += [p["question"] for p in plan if p["question"] not in given["faq_questions"]]
        given["faq_facts"] = {p["question"]: list(p["fact_ids"]) for p in plan}


def _regular_label() -> str | None:
    import yaml
    from pathlib import Path
    cfg = yaml.safe_load((Path(__file__).resolve().parents[2] / "config" / "build.yaml")
                         .read_text(encoding="utf-8")) or {}
    return (cfg.get("price_label") or {}).get("regular")


def _judge_payload(page: dict, facts_by_id: dict, source_urls: dict,
                   question_sections: list[dict] | None = None,
                   regular_label: str | None = None, tone_rubric: dict | None = None,
                   institution: dict | None = None, terms: list | None = None,
                   tone_scope: dict | None = None) -> dict:
    """What the judge sees. Each sentence also carries "facts": the facts it cites with id,
    quote and, for a price, IU · 2's price_kind and the regular label (check-quality
    audit 2026-12-02: the judge rejected "regulär" when only box items had that evidence)."""
    label = regular_label if regular_label is not None else _regular_label()

    def facts(ids):
        out = []
        for i in ids:
            f = facts_by_id.get(i)
            if f is None:
                continue
            price = f.get("field") == "price"
            # no "value": the extractor's summary can say more than the quote, so it never
            # reaches the judge (first real run 2026-12-02; kept over the payload test's value)
            out.append({"id": i, "quote": f.get("quote"),
                        "price_kind": (f.get("evidence") or {}).get("price_kind") if price else None,
                        "label": label if price else None})
        return out

    def cited(ids):
        def src(i):                     # the fact's own publisher and date count as backed
            s = facts_by_id[i].get("source")
            return s if isinstance(s, dict) else {}
        return [{"id": i, "field": facts_by_id[i]["field"], "model": facts_by_id[i].get("model"),
                 "quote": facts_by_id[i]["quote"], "authority": facts_by_id[i].get("authority"),
                 "source_url": source_urls.get(facts_by_id[i].get("source_id")),
                 "publisher": src(i).get("publisher"), "data_as_of": src(i).get("data_as_of"),
                 # an all-models fact some study models replace with their own (2026-12-05)
                 **({"not_for_models": list(facts_by_id[i]["superseded_for"])}
                    if facts_by_id[i].get("superseded_for") else {})}
                for i in ids if i in facts_by_id]
    head = [{"id": key, "section": "head", "text": page[key], "type": "framing", "cited_facts": []}
            for key in ("title", "meta_description")]
    # the hero hook and every interest's alternative are framing: the judge checks each for
    # claims and hype (id hook:<interest>)
    from pipeline.build.basics_checks import hook_entries
    topics = _interest_topics()
    for name, h in hook_entries(page).items():
        head.append({"id": f"hook:{name}", "section": "hero", "text": str(h["text"]).strip(),
                     "type": "framing", "cited_facts": [],
                     # V1: an alternative hook also gets a `topic` verdict on this topic
                     **({"interest_topic": topics[name]} if topics.get(name) and name != "default"
                        else {})})
    question_of = {sid: q["question"] for sec in page["sections"] for q in sec.get("faq") or []
                   for sid in q["sentence_ids"]}
    copied = [{"id": vid, "section": where, "type": "fact", "cited_facts": cited([e["fact_id"]]),
               "text": f"{e.get('label', e['field'])} ({e.get('model') or 'alle Studienmodelle'}): "
                       f"{e['value']}",
               # a price: the label shown and IU · 2's evidence that the amount is the regular one
               **({"label": e.get("label"),
                   "evidence": (facts_by_id.get(e["fact_id"]) or {}).get("evidence")}
                  if e.get("field") == "price" else {})}
              for vid, where, e in _copied_values(page)]
    return {"sections": [{"key": sec["key"], "heading": sec["heading"]} for sec in page["sections"]],
            "question_sections": list(question_sections or []),
            "tone_rubric": dict(tone_rubric or {}),
            # the institution's name and its old names: the same institution (config)
            **({"institution": {"name": institution.get("name"),
                                "old_names": list(institution.get("old_names") or [])}}
               if institution else {}),
            # the glossary (config/terms.yaml): the only terms a fix may ask to explain
            **({"terms": [{"term": t["term"], "definition": t["definition"]} for t in terms]}
               if terms else {}),
            # sticky judging (Control 2026-12-04): round 2+ judges tone only where text changed
            **({"tone_scope": tone_scope} if tone_scope is not None else {}),
            "sentences": head + [{"id": s["id"], "section": sec["key"], "text": s["text"],
                                  "type": s["type"], "cited_facts": cited(s["fact_ids"]),
                                  "facts": facts(s["fact_ids"]),
                                  **({"question": question_of[s["id"]]} if s["id"] in question_of else {})}
                                 for sec in page["sections"] for s in sec["sentences"]] + copied}


HEAD_IDS = ("title", "meta_description")


def _overrule_framing(verdict: dict, page: dict, programme: dict, keyword_map: dict | None,
                      usable, build_cfg: dict) -> tuple[dict, list[dict]]:
    """Coded cross-check on the judge for title and meta description (check-quality audit
    2026-12-02: the judge called "Infos zu Kosten, Zeitmodellen …" a claim). A
    framing_has_claim there becomes framing_ok only when every word (normalised, stemmed) is
    the programme name, a keyword of the page's map, a study model named by a usable fact, the
    degree of a usable degree fact, or config framing_vocab. Body sentences are never
    overruled; no framing_vocab = nothing is overruled. Returns (verdict, [{id, why}])."""
    from pipeline.build.keyword_match import normalize, stem
    vocab = build_cfg.get("framing_vocab")
    if not vocab:
        return verdict, []

    def words(text, keep_brackets=False):
        if keep_brackets:
            text = re.sub(r"[()\[\]]", " ", text or "")
        return {stem(t) for t in normalize(text)}

    allowed = words(" ".join(map(str, vocab))) | words(programme.get("name") or "")
    allowed |= words(" ".join(k.get("keyword") or "" for k in (keyword_map or {}).get("keywords") or []))
    facts = usable.values() if isinstance(usable, dict) else usable
    for f in facts:
        if f.get("field") in ("study_models", "degree"):
            allowed |= words(str(f.get("value") or ""), keep_brackets=True)
    # claim words never count as framing, even when a keyword holds them ("kostenlos",
    # "ohne NC"; code review 2026-12-02)
    allowed -= words(" ".join(map(str, build_cfg.get("framing_never") or [])))
    overruled = []
    for v in verdict.get("sentences") or []:
        if v.get("id") not in HEAD_IDS or v.get("verdict") != "framing_has_claim":
            continue
        key = "meta_description" if v["id"] == "meta_description" else "title"
        toks = words(page.get(key) or "")
        if toks and toks <= allowed:
            why = (f"every word of the {key.replace('_', ' ')} is the programme name, a page "
                   f"keyword, a backed study model or degree, or framing_vocab "
                   f"(judge said: {v.get('reason') or 'claim'})")
            v["verdict"], v["reason"] = "framing_ok", "overruled by code: " + why
            overruled.append({"id": v["id"], "why": why})
    return verdict, overruled


FACT_VERDICTS = {"supported", "partly", "unsupported"}
FRAMING_VERDICTS = {"framing_ok", "framing_has_claim"}


def _complete_judge(judge: dict, page: dict) -> dict:
    """Un-checked is not passed: a missing verdict, or one that doesn't fit the sentence type,
    becomes the failing verdict (fact → unsupported, framing/title/meta → framing_has_claim)."""
    given = {v["id"]: v for v in judge["sentences"]}
    items = [(k, "framing") for k in ("title", "meta_description")]
    from pipeline.build.basics_checks import hook_entries
    items += [(f"hook:{name}", "framing") for name in hook_entries(page)]
    items += [(s["id"], s["type"]) for sec in page["sections"] for s in sec["sentences"]]
    items += [(vid, "fact") for vid, _, _ in _copied_values(page)]
    out = []
    for sid, kind in items:
        ok, worst = ((FACT_VERDICTS, "unsupported") if kind == "fact"
                     else (FRAMING_VERDICTS, "framing_has_claim"))
        v = given.get(sid)
        if v is None:
            out.append({"id": sid, "verdict": worst, "reason": "judge gave no verdict"})
        elif v["verdict"] not in ok:
            out.append({"id": sid, "verdict": worst,
                        "reason": f"judge verdict '{v['verdict']}' doesn't fit a {kind} sentence"})
        else:
            out.append(copy.deepcopy(v))
    return {"sentences": out, "coverage": copy.deepcopy(judge["coverage"]),
            **({"tone": copy.deepcopy(judge["tone"])} if "tone" in judge else {})}


def keep_passing_rules(passing, build_cfg: dict) -> dict:
    """Plain rules of the passing checks a tone rewrite is most likely to break."""
    out = {}
    if "no_proof_on_page" in passing:
        out["no_proof_on_page"] = ("Never write the word „Quelle“ (also not „laut Quelle“), no "
                                   "source list, footnote or link to a source. Name an outside "
                                   "source only by its publisher („laut Bundesagentur für Arbeit“).")
    ef = build_cfg.get("external_framing") or {}
    if "external_framing" in passing and ef:
        need = "; ".join(f"{k}: {', '.join(v)}" for k, v in (ef.get("require_any") or {}).items())
        out["external_framing"] = (
            "A sentence citing an outside-world fact keeps one of its field's framing words "
            f"({need}), with the publisher after „laut“; it never uses: "
            + ", ".join(ef.get("forbid") or []) + ".")
    if "price_label" in passing:
        out["price_label"] = ("A price sentence keeps „regulär“ / the regular-price label.")
    return out


def _tone_split(g, hard_rules) -> dict:
    """A tone gate's issues by kind: du and pressure (hard) apart from the rest (soft). When the
    issues can't be matched to the findings one by one, all of them stay (hard): a waived call
    never loses a finding it can't place."""
    if g is None or status(g) != "fail":
        return {"hard": [], "soft": []}
    found = (g.input or {}).get("findings") if isinstance(g.input, dict) else None
    if not found or len(found) != len(g.issues):
        return {"hard": list(g.issues), "soft": []}
    out = {"hard": [], "soft": []}
    for f, issue in zip(found, g.issues):
        out["hard" if tone_kinds.is_hard(f, hard_rules) else "soft"].append(issue)
    return out


def _failures(gates: list, judge: dict) -> dict:
    return {"gates": [{"name": g.name, "issues": g.issues} for g in gates if status(g) == "fail"],
            "sentences": [v for v in judge["sentences"]
                          if v["verdict"] not in ("supported", "framing_ok")],
            "coverage": [c for c in judge["coverage"] if c["answer"] != "yes"]}


def _page_for_reviser(page: dict) -> dict:
    from pipeline.build.basics_checks import hook_entries
    hooks = {k: str(v["text"]).strip() for k, v in hook_entries(page).items()}
    return {"title": page["title"], "meta_description": page["meta_description"],
            **({"hooks": hooks} if hooks else {}),
            "sections": [{"key": s["key"], "sentences": s["sentences"]} for s in page["sections"]]}


def _trace(page: dict, judge: dict, facts_by_id: dict, source_urls: dict,
           source_info: dict) -> list[dict]:
    """The proof trail the page no longer shows: every claim → its facts → quote → source."""
    verdicts = {v["id"]: v for v in (judge or {}).get("sentences") or []}

    def facts(ids):
        out = []
        for fid in ids:
            f = facts_by_id.get(fid) or {}
            sid = f.get("source_id")
            out.append({"fact_id": fid, "field": f.get("field"), "model": f.get("model"),
                        "value": f.get("value"), "quote": f.get("quote"), "status": f.get("status"),
                        "source_id": sid, "source_url": source_urls.get(sid),
                        "fetched_at": (source_info.get(sid) or {}).get("fetched_at")})
        return out

    items = [{"id": k, "where": "head", "type": "framing", "text": page.get(k, ""), "facts": []}
             for k in ("title", "meta_description")]
    items += [{"id": "h1", "where": "h1", "type": "fact" if page.get("h1_fact_ids") else "framing",
              "text": page["h1"], "facts": facts(page.get("h1_fact_ids") or [])}]
    items += [{"id": f"box:{e['fact_id']}", "where": "fact_box", "type": "fact",
               "text": e["value"], "facts": facts([e["fact_id"]])} for e in page.get("fact_box") or []]
    for sec in page["sections"]:
        items += [{"id": s["id"], "where": sec["key"], "type": s["type"], "text": s["text"],
                   "facts": facts(s["fact_ids"])} for s in sec["sentences"]]
        items += [{"id": f"table:{r['fact_id']}", "where": sec["key"], "type": "fact",
                   "text": r["value"], "facts": facts([r["fact_id"]])} for r in sec.get("table") or []]
    items.append({"id": "cta", "where": "contact" if any(s["key"] == "contact" for s in page["sections"])
                  else "next_step", "type": "framing",
                  "text": f"{page['cta']['label']} → {page['cta']['href']}", "facts": []})
    for it in items:
        v = verdicts.get(it["id"])
        it["judge"] = {"verdict": v["verdict"], "reason": v.get("reason")} if v else None
    return items


def _missing(name: str, checks: list, sc: dict) -> str:
    g = next((c for c in checks if c.name == name), None)
    if g is not None and status(g) == "not_run":
        return g.issues[0].removeprefix("not run: ")
    return {"glossary": "the glossary has no forbidden terms",
            "keyword_fit": "no keyword map or no must_appear keyword"}.get(name, "no input")


def _entry(g, page: dict, judge: dict, glossary: dict, keyword_map, facts_by_id: dict,
           top) -> dict:
    """One check in report.json: status, what was checked (with numbers), and its input."""
    sents = [s for sec in page["sections"] for s in sec["sentences"]]
    cited = {fid for s in sents for fid in s["fact_ids"]} | {
        e["fact_id"] for e in page.get("fact_box") or []} | {
        r["fact_id"] for sec in page["sections"] for r in sec.get("table") or []}
    fact_verdicts = [v for v in judge["sentences"] if v["verdict"] in SUPPORT or v["verdict"] == "unsupported"]
    wanted = [k for k in (keyword_map or {}).get("keywords") or [] if k.get("must_appear")]
    about = {
        "claims_cited": (f"{len(sents)} sentences, {sum(s['type'] == 'fact' for s in sents)} fact "
                         f"sentences", "page sentences + judge verdicts"),
        "facts_allowed": (f"{len(cited)} cited fact ids", "data/facts/<slug>.json + config/sources.yaml"),
        "numbers_in_facts": (f"{len(sents)} sentences + title/meta + "
                             f"{len(page.get('fact_box') or [])} fact-box values", "fact quotes"),
        "no_unsupported": (f"{len(fact_verdicts)} judge verdicts on facts", "judge answer"),
        "no_proof_on_page": ("rendered HTML", "rendered HTML"),
        "tone_voice": ("visible text, title, meta + the judge's tone findings",
                       "config/text_rules.yaml, docs/glossary.yaml, config/build.yaml tone_voice"),
        "one_primary_cta": ("primary CTAs in the HTML", "config/text_rules.yaml cta"),
        "top_facts": (f"{len(top or [])} top facts against {len(facts_by_id)} facts",
                      "config/settings.yaml top_facts"),
        "keyword_fit": (f"{len(wanted)} must_appear keywords", "data/keywords/<slug>.json"),
    }.get(g.name, (g.name, "-"))
    extra = ({"findings": [{k: f.get(k) for k in ("rule", "kind", "source", "id", "evidence", "fix")}
                           for f in (g.input or {}).get("findings") or []],
              # style notes never block; ignored = a programme name or IU's own wording
              "advisory": list((g.input or {}).get("advisory") or []),
              "ignored": list((g.input or {}).get("ignored") or [])}
             if g.name == "tone_voice" and isinstance(g.input, dict) else {})
    labels = ({"view_labels": g.input["view_labels"]}
              if isinstance(g.input, dict) and g.input.get("view_labels") else {})
    return {**asdict(g), "status": status(g), "checked": about[0], "input": about[1], **extra, **labels}


def alias_keyword_sections(keyword_map: dict | None, aliases: dict | None) -> dict | None:
    """A keyword map saved before the 2026-12-04 sections names old keys (cost, career …):
    its section and target go through config section_aliases."""
    if not keyword_map or not aliases:
        return keyword_map
    kws = [{**k, **{f: aliases.get(k.get(f), k.get(f)) for f in ("section", "target")
                    if k.get(f) in aliases}} for k in keyword_map.get("keywords") or []]
    return {**keyword_map, "keywords": kws}


def with_present(top, if_present, all_fields: set) -> list | None:
    """top_facts plus each top_facts_if_present field the programme's facts contain (any status)."""
    if top is None and not if_present:
        return top
    return list(top or []) + [f for f in if_present or [] if f in all_fields and f not in (top or [])]


def accepted_gaps(decisions: list[dict] | None, slug: str, gaps: list[str],
                  model: str | None = None) -> list[dict]:
    """Top-fact gaps the user accepted in the Workbench ("Accept as gap"; Stefan: "Publish
    without it"): a who=user resolve that overrules a top_fact_gap exception of that field and
    programme. A pipeline resolve, another field, programme or exception kind doesn't count."""
    from pipeline.user_proof import active as approved_links, withdrawn_resolves
    log = [d for d in decisions or [] if d.get("slug") == slug]
    by_id = {d.get("id"): d for d in log}
    undone = withdrawn_resolves(log)          # a withdrawn link approval accepts nothing (F25)
    out = []
    for d in log:
        if d.get("who") != "user" or d.get("action") != "resolve" or d.get("id") in undone:
            continue
        e = by_id.get(d.get("overrules")) or {}
        if e.get("action") != "exception" or e.get("exception_kind") != "top_fact_gap":
            continue
        ev_model = (e.get("evidence") or {}).get("model")
        if model and ev_model and ev_model != model:     # a layer page: its own model only
            continue
        field = (e.get("evidence") or {}).get("field") or \
            str(e.get("subject") or "").removeprefix("field:")
        if field in gaps and field not in {a["field"] for a in out}:
            out.append({"field": field, "who": "user", "when": d.get("at"),
                        "reason": d.get("reason"), "decision_id": d.get("id")})
    for a in approved_links(log):             # the user's link settles the field (F25)
        ev = a["evidence"]
        if ev["field"] in gaps and ev["field"] not in {x["field"] for x in out}:
            out.append({"field": ev["field"], "who": "user", "when": a.get("at"),
                        "reason": f"the user approved {ev['url']} as proof (not machine-checked)",
                        "decision_id": a.get("id")})
    return out


def build_page(programme: dict, fact_doc: dict, runner, *, settings: dict, build_cfg: dict,
               **kw) -> dict:
    """The build loop (_build_page), then the open checks: every check still failing or not
    run, with what was tried, why it wasn't fixed and the user's one action
    (pipeline/build/open_checks.py; the user, 2026-12-02)."""
    from pipeline.build.open_checks import open_checks
    accepted = list(kw.pop("accepted", None) or [])          # the user's accepts (accepted.py)
    accept_inputs = kw.pop("accept_inputs", None)
    names = frozenset(a["name"] for a in accepted)
    result = _build_page(programme, fact_doc, runner, settings=settings, build_cfg=build_cfg,
                         accepted=names, **kw)
    report = result["report"]
    from pipeline.build.accepted import page_text_fingerprint
    text_fp = page_text_fingerprint(prose_html(result["page"])) if result.get("page") else None
    report["page_text_fp"] = text_fp
    # an accept tied to the page text holds only if this build produced that same text
    accepted = [a for a in accepted if (a.get("scope") != "page_text"
                or (text_fp is not None and a.get("fingerprint") == text_fp))
                and (not a.get("page_text") or a["page_text"] == text_fp)]
    kept_names = frozenset(a["name"] for a in accepted)
    dropped = names - kept_names           # accepts that were for other text: the check counts now
    names = kept_names
    held = report.pop("readability_unmet_accepted", None)
    if held and "readability" not in names:
        report["readability_unmet"] = held          # new text: the card is open again
    _reopen_dropped(result, report, dropped, build_cfg, bool(held and "readability" not in names))
    report["accepted_checks"] = accepted
    rounds = report.get("rounds") or []
    n = report.get("passed_round") or report.get("kept_round") or len(rounds)
    if rounds and 0 < n <= len(rounds):
        report["keywords_missing"] = list(rounds[n - 1].get("keywords_missing") or [])
    report["open_checks"] = open_checks(report, build_cfg, settings["max_rounds"],
                                        accepted=names,
                                        inputs={"inputs": accept_inputs, "page_text": text_fp})
    from pipeline.build.stop_card import stop_card
    card = stop_card({**report, "status": result["status"]}, build_cfg)
    if card:
        report["stop_card"] = card
    return result


def _reopen_dropped(result: dict, report: dict, dropped, build_cfg: dict, readability_held: bool) -> None:
    """An accept the user made for other page text or inputs doesn't count for this page. The
    build ran with it, so a page it released may still fail that check: then it is not released
    (exception, blocked by the gates) and the check is open again (2026-12-07 review C1)."""
    if result.get("status") != "auto_released" or not (dropped or readability_held):
        return
    rounds = report.get("rounds") or []
    n = report.get("passed_round") or report.get("kept_round") or len(rounds)
    final = rounds[n - 1] if rounds and 0 < n <= len(rounds) else {}
    required = set(build_cfg.get("required_checks") or [])
    open_ = sorted(g["name"] for g in final.get("gates") or []
                   if g.get("name") in dropped and (g.get("status") == "fail" or (
                       g.get("status") == "not_run" and g["name"] in required)))
    if readability_held:
        open_.append("readability")
    if not open_:
        return
    reason = ("not released: you accepted " + ", ".join(open_) + " for other page text or other "
              "facts and keywords; the page changed and it still fails")
    result["status"] = "exception"
    report["decision"] = {**(report.get("decision") or {}), "status": "exception",
                          "reason": reason, "blocked_by": "gates", "diagnosis": []}
    report["reason"] = reason


def _build_page(programme: dict, fact_doc: dict, runner, *, settings: dict, build_cfg: dict,
                models: dict, source_urls: dict, sources_cfg: dict,
                source_info: dict | None = None, keyword_map: dict | None = None,
                rules: dict | None = None, glossary: dict | None = None,
                decisions: list[dict] | None = None, revise_from: dict | None = None,
                accepted: frozenset = frozenset(), on_round=None, on_step=None,
                questions: dict | None = None, terms: list | None = None,
                research=None, feedback: list[dict] | None = None,
                conflicts_log=None) -> dict:
    """feedback: the user's wishes for this page (pipeline/build/feedback.wishes), given to the
    writer and reviser as `user_feedback`; never a fact (the user 2026-12-04).
    terms: the usable glossary terms (pipeline/build/terms.py), citable as "term:<id>".
    research: term research (pipeline/build/term_research.Researcher): a term the judge asks to
    explain without a glossary entry is looked up on approved hosts; a found entry is usable
    in the same build (2026-12-04).
    accepted: checks the user accepted for these inputs; they don't block or get rounds.
    revise_from = {"page": page.json, "failures": {...}}: round 1 is the reviser working
    on that page instead of the writer (e.g. fixable Lighthouse audits, STEP 7); the same
    loop, gates and max_rounds as any build.
    conflicts_log: where every "fix A broke B" pair is appended (data/conflicts.jsonl); None =
    not written (the report's `conflicts` list always has them)."""
    rules = rules or load_rules()
    glossary = glossary if glossary is not None else load_glossary()
    allowed = set(build_cfg["allowed_statuses"])
    usable = usable_facts(fact_doc, allowed)
    degree = programme.get("degree")
    # a fact for a field that doesn't apply to this degree (a Bachelor admission fact on a
    # Master page) never reaches the writer, the gaps or the gates (code review 2026-12-02)
    skip = not_for_degree(degree)
    usable = [f for f in usable if f["field"] not in skip]
    gaps = page_gaps(usable, build_cfg["sections"], degree)
    # readability measures only how we write (the user 2026-12-03): the programme name and the
    # long fact and glossary terms are left out of syllables per word
    rules = {**rules, "fixed_terms": fixed_terms(
        programme.get("name") or "", usable, glossary,
        int((rules.get("readability") or {}).get("fixed_terms_min_syllables", 4)))}
    pl = build_cfg.get("price_label") or {}
    report = {"programme": programme["slug"], "models": dict(models), "gaps": gaps,
              "usable_facts": len(usable), "rounds": [],
              "price_unlabelled": [{"fact_id": f["id"], "value": f["value"],
                                    "reason": "no evidence that this is the regular price: "
                                              "left off the page"}
                                   for f in sorted(usable, key=lambda f: f["id"])
                                   if f["field"] in (pl.get("fields") or [])
                                   and not is_regular_price(f)]}
    top = settings.get("top_facts")
    if top is not None:      # per degree: a Master's admission_first_degree stands in for the
        # Abitur (config/fact_fields.yaml); an empty filtered list stays not_run, never a pass
        from pipeline.facts import load_fields, top_facts_for
        top = top_facts_for(top, degree or "", load_fields())
    # top_facts_if_present (spec §10a.3): a top fact only when the programme's facts contain it
    top = with_present(top, settings.get("top_facts_if_present"),
                       {f.get("field") for f in fact_doc.get("facts") or []})
    all_top_gaps = sorted(set(top or []) - {f["field"] for f in usable})  # independent of sections
    report["accepted_gaps"] = accepted_gaps(decisions, programme["slug"], all_top_gaps, None)
    top_gaps = [g for g in all_top_gaps
                if g not in {a["field"] for a in report["accepted_gaps"]}]
    if not top:
        top_check = not_run("top_facts", "gate", "no top_facts list in config/settings.yaml"
                            if top is None else "the top_facts list is empty")
    else:
        top_check = CheckResult("top_facts", "gate", not top_gaps, None,
                                [f"top fact is a gap: {f}" for f in top_gaps])
    required = set(build_cfg.get("required_checks") or [])
    note = "" if top else top_check.issues[0]
    decision_not_run: list[str] = []
    excused_box: list[dict] = []

    def decide(state: str, reason: str, diagnosis: list | None = None,
               blocked_by: str | None = None) -> None:
        report["decision"] = {"status": state, "reason": reason, "top_fact_gaps": top_gaps,
                              "not_run": list(decision_not_run), "note": note}
        if state == "exception":   # what blocked release: not_run | top_fact_gap | gates
            report["decision"]["blocked_by"] = blocked_by or "gates"
        if excused_box:
            report["decision"]["excused_not_run"] = list(excused_box)
        if state == "exception":     # every exception says what lost points (review 2026-12-02)
            report["decision"]["diagnosis"] = [{"name": i["name"], "cause": i["cause"]}
                                               for i in diagnosis or []]
        if state == "exception":
            report["reason"] = reason

    if not usable:
        decide("exception", "no facts with an allowed status; nothing to write from")
        return {"status": "exception", "page": None, "html": None, "report": report}

    facts_by_id = {f["id"]: f for f in fact_doc.get("facts") or []}
    keyword_map = alias_keyword_sections(keyword_map, build_cfg.get("section_aliases"))
    terms = list(terms or [])
    if terms:       # glossary terms are citable like facts, on their approved host (2026-12-04)
        t_facts, t_urls = glossary_terms.term_facts(terms)
        facts_by_id = {**facts_by_id, **t_facts}
        source_urls = {**source_urls, **t_urls}
        allowed = allowed | {glossary_terms.STATUS}
        report["terms"] = [glossary_terms.fact_id(t) for t in terms]
    agent_terms = glossary_terms.for_agents(terms)
    source_urls = dict(source_urls)        # add_term adds to it; the caller's dict stays as given

    def add_term(entry: dict) -> None:
        """A researched glossary entry, citable from now on in this build."""
        usable_new, _ = glossary_terms.usable_terms([entry], sources_cfg)
        if not usable_new:
            return
        terms.append(usable_new[0])
        t_facts, t_urls = glossary_terms.term_facts(usable_new)
        facts_by_id.update(t_facts)
        source_urls.update(t_urls)
        allowed.add(glossary_terms.STATUS)
        agent_terms[:] = glossary_terms.for_agents(terms)
        given["terms"] = agent_terms
        report.setdefault("terms", []).append(glossary_terms.fact_id(usable_new[0]))
    tone_cfg = build_cfg.get("tone_voice") or {}
    hard_rules = tuple(tone_cfg.get("hard_rules") or ("du", "no_pressure"))
    blocking = tone_kinds.blocking_kinds(build_cfg)
    plan = (keyword_plan(keyword_map, usable, build_cfg["sections"],
                         all_facts=fact_doc.get("facts") or [], decisions=decisions)
            if keyword_map is not None else None)
    # Headings shown on this page (config template with the programme name, or the plain
    # deciding question). The base question stays in heading_base for the headings gate.
    plan_skipped = [k["keyword"] for k in (plan or {}).get("skipped", [])]
    shown, report["headings"] = [], []
    for sec in build_cfg["sections"]:
        if not sec.get("question"):
            shown.append(sec)
            continue
        heading, used, why = heading_for(sec, programme["name"], keyword_map, build_cfg,
                                         plan_skipped)
        shown.append({**sec, "heading": heading, "heading_base": sec.get("heading")})
        report["headings"].append({"section": sec["key"], "heading": heading,
                                   "template_used": used, "why": why})
    build_cfg = {**build_cfg, "sections": shown}
    skipped = {k["keyword"] for k in (plan or {}).get("skipped", [])}
    report["keywords_skipped"] = list((plan or {}).get("skipped", []))
    report["h1"] = h1_heading(programme, keyword_map, build_cfg,
                              [f for f in usable if f["field"] == "degree"])
    report["faq_dropped"] = []
    # The writer and reviser never see a price fact that isn't the regular price (review
    # 2026-12-02): it can't be told apart from a promo amount, so it can't be said either.
    writable = [f for f in usable if _price_rule(build_cfg, f)[0]]
    if build_cfg.get("basics"):     # R7: an automation-risk number never reaches the writer
        from pipeline.build.basics_checks import is_risk_fact
        report["risk_facts_held_back"] = [f["id"] for f in writable if is_risk_fact(f, build_cfg)]
        writable = [f for f in writable if not is_risk_fact(f, build_cfg)]
    # the FAQ from the questions people ask (pipeline/build/faq.py); None = no questions
    # file, so gate faq_questions is "not run" (never a pass)
    from pipeline.build.faq import pick as pick_questions
    faq_pick = pick_questions(questions, {f["id"] for f in writable}, build_cfg.get("faq") or {})
    report["faq_plan"] = faq_pick
    faq_plan = list(faq_pick["picked"]) if questions is not None else None
    faq_fails: dict = {}            # question id -> rounds its answer failed support
    given = writer_input(programme, writable, build_cfg["sections"], keyword_plan=plan,
                         faq_plan=faq_plan)
    if agent_terms:
        given["terms"] = agent_terms
    if build_cfg.get("basics"):
        given.update(_hook_interests(writable, keyword_map))
    # the user's feedback from "Improve with the agent": wording / structure wishes, never a
    # fact; each wish's change as the writer or reviser reported it goes to the rationale
    from pipeline.build.feedback import applied as _fb_applied
    fb_given = [dict(w) for w in feedback or []]
    fb_extra = {"user_feedback": fb_given} if fb_given else {}
    given.update(fb_extra)
    if fb_given:
        report["user_feedback"] = _fb_applied(fb_given, {})
    writer_facts = [f for s in given["sections"] for f in s["facts"]]
    cfg = {**build_cfg, **settings}
    question_sections = [{"key": s["key"], "heading": s.get("heading")}
                         for s in build_cfg["sections"] if s.get("question")]
    read_target = (rules.get("readability") or {}).get("target_min")
    plain_cells: dict = {}          # fact_id -> why its copied value left the box/table (tone)
    read_tried: list[dict] = []
    kw_cfg = build_cfg.get("keywords") or {}
    max_rounds = settings["max_rounds"]
    code_owned = set((build_cfg.get("diagnose") or {}).get("code_owned") or [])
    tiers = list((build_cfg.get("loop") or {}).get("tiers") or [])
    # every model call of this build, by agent (the report and the before/after proof read it)
    calls = report["calls"] = {"writer": 0, "reviser": 0, "judge": 0, "fresh_check": 0}
    report["conflicts"] = []        # every "fix A broke B" pair and every dropped rule
    last_pair: dict = {}            # the last pair; the other approach drops the lower rule
    patches: dict = {}              # round -> what the reviser was sent (for the round record)
    check_states: dict = {}         # live progress: check -> running / passed / failed
    line = {"round": 1, "max_rounds": max_rounds, "agent": "writer", "fixing": [], "open": None}

    def emit(**extra) -> None:
        """Live progress for the Workbench (progress.json via on_round): the round's line, and
        with a check event each check's state; every call replaces the line."""
        if on_round is not None:
            on_round({**line, **extra})

    def progress(event: str, **extra) -> None:
        emit(check_event=event, checks=dict(check_states), **extra)

    def gate_keys(g) -> list[str]:
        """The failing check names (config loop.checks) one gate stands for: tone_voice splits
        into tone_hard (du, no_pressure) and tone_voice (the rest)."""
        if status(g) != "fail" or g.name in accepted:
            return []
        if g.name != "tone_voice":
            return [g.name]
        found = (g.input or {}).get("findings") if isinstance(g.input, dict) else None
        hard = [tone_kinds.is_hard(f, hard_rules) for f in found or []]
        return (["tone_hard"] if any(hard) else []) + (
            ["tone_voice"] if not all(hard) or not hard else [])

    def note_readability(sc: dict, page: dict | None = None, failed=()) -> None:
        """The kept round still reads too hard after every round: say what was tried, the 3
        sentences that pull it down most, and whether tone was still open (2026-12-04)."""
        score = round(100 * sc["parts"]["readability"], 1)
        if read_target is None or "readability" in sc["not_run"] or score >= read_target:
            return
        # accepted: kept aside; build_page reopens it if the page text is not the accepted one
        key = "readability_unmet_accepted" if "readability" in accepted else "readability_unmet"
        report[key] = {
            "score": score, "target": read_target, "tried": list(read_tried),
            "why": f"{len(read_tried)} round(s) of rewriting (docs/style_guide.md: short "
                   "sentences, plain words) did not reach the target",
            "hardest": hardest_sentences(page, rules) if page else [],
            "tone_open": "tone_voice" in set(failed or ())}

    def finish(r: dict) -> dict:
        """Release decision for a round that passed every gate and the score."""
        page, html, verdict, n, sc, checks = (r[k] for k in ("page", "html", "verdict", "n",
                                                               "sc", "checks"))
        note_readability(sc, page)
        report["passed_round"] = n
        decision_not_run[:] = r["not_run"]
        report["trace"] = _trace(page, verdict, facts_by_id, source_urls, source_info or {})
        # a required check that could not run only because its input is a top-fact gap (open or
        # accepted by the user) doesn't block as "not run": the gap decides (the user
        # 2026-12-02: a missing price is "like a top-fact gap"). It stays listed in not_run.
        excuse = build_cfg.get("not_run_when_gap") or {}
        gap_fields = set(all_top_gaps)
        by_name = {c.name: c for c in checks}
        # only a check that ran with its config and found nothing (non-empty input) is excused;
        # "no config" is never excused (code review 2026-12-02)
        excused = [{"check": c, "fields": list(excuse[c]), "because": "top-fact gap"}
                   for c in decision_not_run
                   if c in required and excuse.get(c) and set(excuse[c]) <= gap_fields
                   and _ran_with_input(by_name.get(c))]
        # a not-run check the user accepted (with a reason) doesn't block either (2026-12-07)
        blocking = [c for c in decision_not_run if c in required and c not in accepted
                    and c not in {e["check"] for e in excused}]
        excused_box[:] = excused
        never = sorted(required - {c.name for c in checks} - set(sc["not_run"]))
        if blocking or never:
            why = "; ".join([f"{c} ({_missing(c, checks, sc)})" for c in blocking]
                            + [f"{c} (required check never ran)" for c in never])
            decide("exception", f"not run: {why}. A required check had no input, so the "
                                f"page can't be released (score {sc['total']}).",
                   report["rounds"][n - 1].get("diagnosis"), "not_run")
            return {"status": "exception", "page": page, "html": html, "report": report}
        if top_gaps:
            decide("exception", f"all checks passed in round {n} (score {sc['total']}), "
                                f"but top facts are gaps: {', '.join(top_gaps)}",
                   report["rounds"][n - 1].get("diagnosis"), "top_fact_gap")
            return {"status": "exception", "page": page, "html": html, "report": report}
        kw = next(c for c in checks if c.name == "keyword_fit")
        kw_note = ("" if status(kw) != "fail" else
                   f"; keywords still missing ({len(kw.issues)}), see keyword_fit")
        decide("auto_released", f"all gates passed in round {n}, no unsupported claim, "
                                f"score {sc['total']} ≥ {settings['target_score']}, "
                                f"no top-fact gap{kw_note}" + (
                                    "; top-fact gap accepted by the user: "
                                    + ", ".join(a["field"] for a in report["accepted_gaps"])
                                    if report["accepted_gaps"] else ""))
        return {"status": "auto_released", "page": page, "html": html, "report": report}

    def fresh(r: dict) -> dict:
        """The user's plan (2026-12-03), item 6: a separate judge call with a new context reads
        the finished page from scratch. It agrees when no fact sentence is unsupported, no
        framing sentence hides a claim and the tone gate passes on its findings ("partly" is
        noted, not blocking, as in the rounds)."""
        payload = {**_judge_payload(r["page"], facts_by_id, source_urls, question_sections,
                                    (build_cfg.get("price_label") or {}).get("regular"),
                                    (build_cfg.get("tone_voice") or {}).get("rubric")),
                   "fresh_check": True}
        calls["fresh_check"] += 1
        v = _complete_judge(agents.fresh_check(runner, models.get("fresh_check") or models["judge"],
                                               payload), r["page"])
        v, _ = _overrule_framing(v, r["page"], programme, keyword_map, usable, build_cfg)
        # an alternative hook is soft (Control ruling 2026-12-06): one this read flags leaves the
        # page with its interest, like at the end of the loop; only the default hook blocks
        # (2026-12-07: a page held back by one alternative hook alone)
        alt_bad = {x["id"][5:]: f"{x['verdict']}: {x.get('reason', '')}" for x in v["sentences"]
                   if str(x.get("id", "")).startswith("hook:") and x["id"] != "hook:default"
                   and x["verdict"] == "framing_has_claim"}
        if alt_bad:
            from pipeline.personalise.variants import drop_failed_hooks
            drop_failed_hooks(r["page"], alt_bad)
            r["hooks_dropped"] = {**r.get("hooks_dropped", {}), **alt_bad}
            report["hooks_dropped"] = {**report.get("hooks_dropped", {}), **alt_bad}
        findings = [f"{x['id']}: {x['verdict']}: {x.get('reason', '')}" for x in v["sentences"]
                    if x["verdict"] in ("unsupported", "framing_has_claim")
                    and not (str(x["id"]).startswith("hook:") and x["id"][5:] in alt_bad)]
        if isinstance(v.get("tone"), list):
            v["tone"] = tone_kinds.mark_iu_wording(v["tone"], r["page"], facts_by_id, blocking)
            from pipeline.build.code_settle import trim_role_cards
            r["page"], v["tone"], trims = trim_role_cards(r["page"], v["tone"], blocking)
            if trims:      # the released page is the trimmed one
                r["html"] = render(r["page"], facts_by_id, source_urls, source_info, build_cfg)
                report.setdefault("role_cards_trimmed", []).extend(
                    {"round": r["n"], "fresh_check": True, **e} for e in trims)
        tone = check_tone_voice(r["html"], rules, glossary, v,
                                (build_cfg.get("tone_voice") or {}).get("judge_rules")
                                or TONE_JUDGE_RULES, programme.get("name"), blocking)
        # only a hard rule blocks here (Control 2026-12-04): every sentence was already judged
        # in full when it was written or changed; a soft finding of this second read is a note
        notes = []
        for f in (tone.input or {}).get("findings") or [] if status(tone) == "fail" else []:
            line = f"tone {f['rule']} ({f['source']}): '{f['evidence']}'" + (
                f" – {f['fix']}" if f.get("fix") else "")
            if tone_kinds.is_hard(f, hard_rules):
                findings.append(line)
            else:
                notes.append(line)
        notes += [f"style note ({a['rule']}): '{a['evidence']}'" + (
            f" – {a['fix']}" if a.get("fix") else "")
            for a in (tone.input or {}).get("advisory") or []]
        notes += [f"alternative hook dropped ({k}): {why}" for k, why in alt_bad.items()]
        fc = {"round": r["n"], "agree": not findings, "findings": findings, "notes": notes,
              "partly": [x["id"] for x in v["sentences"] if x["verdict"] == "partly"]}
        report.setdefault("fresh_checks", []).append(fc)
        report["fresh_check"] = fc
        return fc

    def fixing_now(failures: dict | None) -> list[str]:
        """The code checks this round's reviser is sent to fix (Workbench progress line)."""
        f = failures or {}
        names = [g["name"] for g in f.get("gates") or []]
        if any(v.get("verdict") == "partly" for v in f.get("sentences") or []):
            names.append("partly_backed")
        if (f.get("readability") or {}).get("below_target"):
            names.append("readability")
        if f.get("fresh_check"):
            names.append("fresh_check")
        return list(dict.fromkeys(names))

    def note_feedback(out: dict) -> None:
        used = {str(u.get("id")): str(u.get("change") or "").strip()
                for u in (out.get("feedback_used") or []) if isinstance(u, dict)}
        for row in report.get("user_feedback") or []:
            if used.get(row["id"]):
                row["change"] = used[row["id"]]

    def extras() -> dict:
        return {**({"faq_facts": given["faq_facts"]} if given.get("faq_facts") else {}),
                **({"terms": agent_terms} if agent_terms else {}), **fb_extra}

    # ---------- the steps run_loop (pipeline/build/fix_loop.py) calls ----------

    def write_step() -> dict:
        """The writer, once (or the reviser on a given page: revise_from)."""
        first = revise_from is not None
        line.update(round=1, agent="reviser" if first else "writer",
                    fixing=fixing_now((revise_from or {}).get("failures")), open=None)
        emit()
        if first:
            calls["reviser"] += 1
            out = agents.revise(runner, models["reviser"],
                                {"programme": programme["name"],
                                 "page": _page_for_reviser(revise_from["page"]),
                                 "failures": revise_from["failures"], "facts": writer_facts,
                                 **extras()})
            out = _keep_given_hooks(out, revise_from["page"])
        else:
            calls["writer"] += 1
            out = agents.write(runner, models["writer"], given)
        note_feedback(out)
        return out

    def copied_texts(page: dict) -> dict[str, str]:
        return {vid: f"{e.get('label', e.get('field'))} ({e.get('model')}): {e.get('value')}"
                for vid, _, e in _copied_values(page)}

    def finalize(page: dict) -> dict:
        """Study-model tiles and the hero eyebrow (set before every render)."""
        page["study_models"] = study_models(
            page.get("fact_box"), fact_doc.get("model_gaps"),
            tuple((build_cfg.get("study_models") or {}).get("fields") or MODEL_FIELDS))
        brow = eyebrow(page.get("fact_box"), facts_by_id,
                       (build_cfg.get("eyebrow") or {}).get("proposed_by"))
        if brow:
            page["eyebrow"] = brow
        return page

    def gates_for(page: dict, html: str, verdict, kw) -> list:
        # a page with a variants block is checked per resolved view (one merged result per check)
        return run_view_gates(page, html, facts_by_id, allowed, source_urls, sources_cfg,
                         source_info=source_info, judge=verdict, rules=rules, glossary=glossary, keyword_map=keyword_map,
                         stuffing_max=kw_cfg.get("stuffing_max"), skipped=skipped,
                         min_fit=kw_cfg.get("min_fit"), fit=kw, build_cfg=build_cfg,
                         programme_name=programme["name"])

    def judge_step(page: dict, base: dict | None, skip: list[str]) -> tuple[dict, dict]:
        """The judge (Opus). Round 1: the whole page. After a patch: only changed sentences
        (sticky verdicts: a sentence with the same text, section and facts keeps its verdict).
        With a hard gate failing in code (skip) it is not asked at all: the page goes back to
        the reviser first. Returns the verdict (complete unless skipped) and what was asked."""
        copied = copied_texts(page)
        mem = base["vmem"] if base is not None else {}
        tone_base = base["tone_memory"] if base is not None else None
        tscope = sticky.scope(page, tone_base) if tone_base is not None else None
        scope_ = sticky.judge_scope(page, mem, copied)
        if skip:
            merged = sticky.merge_verdicts(None, page, mem, scope_, copied)
            return merged, {"call": False, "skipped": f"hard gate failed in code: {', '.join(skip)}",
                            "judged": [], "sections": []}
        payload = _judge_payload(page, facts_by_id, source_urls, question_sections,
                                 (build_cfg.get("price_label") or {}).get("regular"),
                                 (build_cfg.get("tone_voice") or {}).get("rubric"),
                                 build_cfg.get("institution"), agent_terms, tscope)
        new = None
        if base is None:
            send = None
        else:
            send = set(scope_["send"])
            payload = {**payload, "partial": True,
                       "sentences": [s for s in payload["sentences"] if s["id"] in send],
                       "question_sections": [q for q in payload["question_sections"]
                                             if q["key"] in scope_["sections"]]}
        if base is None or send:
            progress("judge_running")
            calls["judge"] += 1
            new = fix_loop.run_parallel(
                {"judge": lambda: agents.judge(runner, models["judge"], payload)})["judge"]
        merged = (sticky.merge_verdicts(new, page, mem, scope_, copied) if base is not None
                  else new)
        log = {"call": new is not None,
               "judged": "whole page" if base is None else sorted(scope_["changed"], key=str),
               "sections": scope_["sections"]}
        return merged, log

    def snapshot():
        """What a round changes outside its own record: skipped keywords, tone-plain cells, the
        FAQ swaps. A patch that is reverted puts it back (only a kept patch commits them)."""
        keep = {"skipped": set(skipped), "kw": list(report["keywords_skipped"]),
                "cells": dict(plain_cells), "fails": dict(faq_fails),
                "plan": copy.deepcopy(faq_plan), "given": copy.deepcopy(
                    {k: given[k] for k in ("faq_questions", "faq_facts") if k in given}),
                "swapped": list(report.get("faq_swapped") or []),
                "gaps": list(report.get("faq_gaps") or []),
                "plain": list(report.get("values_plain") or []),
                "reach": report.get("readability_out_of_reach")}

        def undo() -> None:
            skipped.clear()
            skipped.update(keep["skipped"])
            report["keywords_skipped"][:] = keep["kw"]
            plain_cells.clear()
            plain_cells.update(keep["cells"])
            faq_fails.clear()
            faq_fails.update(keep["fails"])
            if faq_plan is not None:
                faq_plan[:] = keep["plan"]
            for k in ("faq_questions", "faq_facts"):
                given.pop(k, None)
            given.update(copy.deepcopy(keep["given"]))
            if keep["reach"] is None:
                report.pop("readability_out_of_reach", None)
            else:
                report["readability_out_of_reach"] = keep["reach"]
            for key, old in (("faq_swapped", keep["swapped"]), ("faq_gaps", keep["gaps"]),
                             ("values_plain", keep["plain"])):
                if old:
                    report[key] = list(old)
                else:
                    report.pop(key, None)
        return undo

    def check_step(n: int, out: dict, base: dict | None) -> dict:
        """The page from the answer, the code checks, then the judge (changed text only after a
        patch), the score; the round record."""
        line["round"] = n
        check_states.clear()
        undo = snapshot()
        page = assemble(out, programme, usable, build_cfg, keyword_map=keyword_map,
                        faq_plan=faq_plan)
        faq_dropped = page.pop("faq_dropped", [])
        filled, unanswered = page.pop("faq_filled", []), page.pop("faq_unanswered", [])
        if unanswered:
            page["faq_left_out"] = list(unanswered)     # no fact answers them: gaps, not misses
        for e in filled:
            report.setdefault("faq_filled", []).append({"round": n, **e})
        page, renamed = rename_institution(page, build_cfg.get("institution"))
        if renamed:
            report.setdefault("institution_renamed", []).append({"round": n, "ids": renamed})
        page, prefixed = prefix_page(page)       # mechanical slips, fixed in code (2026-12-04)
        for e in prefixed:
            report.setdefault("prefixes", []).append({"round": n, **e})
        # an outside-world fact sentence without „laut"/„typisch": its publisher is named in
        # code, so the loop doesn't spend rounds on the writer for it (2026-12-07)
        from pipeline.build.external_frame import frame_page
        page, framed = frame_page(page, facts_by_id, build_cfg.get("external_framing"))
        for e in framed:
            report.setdefault("external_framed", []).append({"round": n, **e})
        # a fact cited in two sections: dropped where the sentence still has another (fact_once)
        from pipeline.build.code_settle import dedupe_citations, trim_role_cards
        page, deduped = dedupe_citations(page)
        for e in deduped:
            report.setdefault("citations_deduped", []).append({"round": n, **e})
        for d in faq_dropped:                       # every question dropped in any round
            if d not in report["faq_dropped"]:
                report["faq_dropped"].append(d)
        # 1. code checks first: a hard gate failing here keeps the judge (Opus) out of this round
        pre = finalize(copy.deepcopy(page))
        pre_html = render(pre, facts_by_id, source_urls, source_info, build_cfg)
        pre_gates = gates_for(pre, pre_html, None, check_keyword_fit(pre, pre_html, keyword_map,
                                                                     skipped))
        hard_now = sorted({k for g in pre_gates for k in gate_keys(g)
                           if fix_loop.tier(k, build_cfg) == fix_loop.HARD})
        for g in pre_gates:
            check_states[g.name] = {"pass": "passed", "fail": "failed"}.get(status(g), "not_run")
        progress("code_checks_done")
        # 2. the judge, only when no hard gate failed
        raw, judge_log = judge_step(page, base, hard_now)
        judged = not hard_now
        copied_now = copied_texts(page)
        vmem = sticky.verdict_memory(raw, page, copied_now)
        verdict = _complete_judge(raw, page) if judged else copy.deepcopy(raw)
        if judged:
            check_states["judge"] = "passed"
        verdict, overruled = _overrule_framing(verdict, page, programme, keyword_map, usable,
                                               build_cfg)
        if research is not None and judged:          # look up terms the glossary lacks (2026-12-04)
            for ev in glossary_terms.explain_requests(verdict.get("tone") or [], terms):
                res = research(ev)
                if res.get("result") == "found" and res.get("entry"):
                    add_term(res["entry"])
                done = report.setdefault("term_research", [])
                if not any(_term_key(d["term"]) == _term_key(ev) for d in done):
                    done.append({"round": n, **{k: v for k, v in res.items() if k != "cached"}})
        # "explain X" only with a glossary definition, else a plainer word (2026-12-04)
        verdict["tone"], explain_log = glossary_terms.rewrite_explain_fixes(
            verdict.get("tone") or [], terms)
        # IU's own term inside a cited fact never counts as a tone failure (2026-12-07)
        verdict["tone"] = tone_kinds.mark_iu_wording(verdict["tone"], page, facts_by_id, blocking)
        sticky_log = None
        if base is not None:
            verdict["tone"], sticky_log = sticky.apply(verdict["tone"], page,
                                                       base["tone_memory"], hard_rules, blocking)
        dropped = []
        if judged:
            page, dropped, verdict = _drop_unsupported_values(page, verdict)
        page, verdict, routed = route_tone_cells(page, verdict, plain_cells)
        if isinstance(verdict.get("tone"), list):     # a code-built role card can't be revised
            page, verdict["tone"], trims = trim_role_cards(page, verdict["tone"], blocking)
            for e in trims:
                report.setdefault("role_cards_trimmed", []).append({"round": n, **e})
        if faq_plan:
            _faq_swap(page, verdict, faq_plan, faq_pick, faq_fails, unanswered, given, report, n,
                      openers=build_cfg.get("faq_yes_no_openers"), facts_by_id=facts_by_id,
                      filled=[e["question"] for e in filled])
        for e in routed:
            report.setdefault("values_plain", []).append({"round": n, **e})
        finalize(page)
        html = render(page, facts_by_id, source_urls, source_info, build_cfg)
        kw = check_keyword_fit(page, html, keyword_map, skipped)
        gates = gates_for(page, html, verdict, kw)
        if not judged:     # nothing is passed from memory for text the judge has not read
            gates = [not_run(g.name, "gate", "the judge was not asked: a hard gate failed in code")
                     if status(g) == "pass" and fix_loop.cost(g.name, build_cfg) == "llm" else g
                     for g in gates]
        # tone wins over keywords (the user 2026-12-03): a keyword the judge's tone finding
        # quotes only fits as a label or stiff phrase. It is skipped from the next round on
        # (skipped, not missing; never the primary or its H1 variant) and the reviser gets
        # the judge's rewrite instead.
        tone_g = next((g for g in gates if g.name == "tone_voice"), None)
        tone_findings = [f for f in ((tone_g.input or {}).get("findings") or [] if tone_g else [])
                         if f.get("source") == "judge"]
        # Only a BLOCKING finding may skip a must_appear keyword. Engineering call 2026-12-07
        # (Control review): decision 2 says style notes never block, and dropping a keyword
        # from the page's SEO plan for a note would be a block by another door.
        for f in tone_findings:
            for k in (keyword_map or {}).get("keywords") or []:
                kwd = (k.get("keyword") or "").strip()
                if (kwd and k.get("must_appear") and kwd not in skipped
                        and k.get("priority") not in ("primary", "primary_variant")
                        and k.get("target") in ("section", "heading")
                        and kw_matches(kwd, f["evidence"])):
                    skipped.add(kwd)
                    report["keywords_skipped"].append(
                        {"keyword": kwd, "round": n, "evidence": f["evidence"],
                         "reason": "only fit as a label or stiff phrase; tone wins over "
                                   "keywords (the user 2026-12-03)"})
        sc = score(verdict, page, html, rules, glossary, cfg, keyword_map=keyword_map,
                   skipped=skipped)
        failed = [g.name for g in gates if status(g) == "fail" and g.name not in accepted]
        checks = gates + [top_check, kw]
        round_not_run = sorted({g.name for g in checks if status(g) == "not_run"}
                               | set(sc["not_run"]))
        decision_not_run[:] = round_not_run
        for g in gates:
            check_states[g.name] = {"pass": "passed", "fail": "failed"}.get(status(g), "not_run")
        warnings = [] if any(s["sentences"] for s in page["sections"] if s["key"] == "hero") \
            else ["hero has no sentences: the page opens with the H1 only"]
        prose = prose_html(page)
        prose_read = check_readability(prose, rules) if prose else None
        copied_text = " ".join(str(v["value"]) for _, _, v in _copied_values(page))
        readability_block = {
            "prose_score": prose_read.score if prose_read else None,
            "prose_score_all_words": (prose_read.input or {}).get("score_all_words")
            if prose_read else None,
            "page_score": check_readability(html, rules).score,   # IU source wording included
            "prose_words": len(visible_text(prose).split()) if prose else 0,
            "copied_words": len(copied_text.split())}
        report["rounds"].append({"round": n, "agent": "writer" if n == 1 else "reviser",
                                 "readability": readability_block,
                                 "dropped_values": dropped, "faq_dropped": faq_dropped,
                                 "warnings": warnings,
                                 "gates": [_entry(g, page, verdict, glossary, keyword_map,
                                                  facts_by_id, top) for g in checks],
                                 "failed": failed, "not_run": list(round_not_run),
                                 "score": sc, "judge": verdict, "judge_overruled": overruled,
                                 "judge_scope": judge_log, "judged": judged})
        rnd = report["rounds"][-1]
        if n in patches:
            rnd["patch"] = patches.pop(n)
        if prefixed:
            rnd["prefixes"] = prefixed
        if explain_log:
            rnd["tone_fix_rewritten"] = explain_log
        if sticky_log is not None:
            rnd["tone_sticky"] = sticky_log
        for g in rnd["gates"]:
            if g["name"] in accepted:
                g["accepted"] = True              # shown as it is, but the user accepted it
        if keyword_map:
            rnd["keywords_missing"] = [m["keyword"] if isinstance(m, dict) else m
                                       for m in missing_keywords(html, keyword_map, skipped)]
        prose_now = readability_block["prose_score"]
        score_rows = [
            {"name": "readability", "kind": "score", "score": prose_now, "target": read_target,
             "status": "not_run" if prose_now is None or read_target is None
             else "pass" if prose_now >= read_target else "fail"}]
        # the SEO basics count only when all 5 are there (merge 4, the user 2026-12-03): no
        # target-less score in the catalogue; a missing seo result is not_run, never a pass
        seo_now = check_seo(html, rules)
        score_rows.append({"name": "seo", "kind": "score", "score": seo_now.score,
                           "status": "not_run" if status(seo_now) == "not_run"
                           or seo_now.score is None
                           else "pass" if seo_now.score >= 100 else "fail"})
        from pipeline.lighthouse import without_switched_off
        shown_cfg = without_switched_off(build_cfg)       # Lighthouse off: its rows are not "not run"
        rnd["groups"] = group_checks(
            [{"name": g["name"], "status": g["status"]} for g in rnd["gates"]]
            + [{k: v for k, v in r.items()} for r in score_rows],
            shown_cfg.get("check_groups") or [], shown_cfg.get("checks"), "variants" in page)
        rnd["refinement"] = refinement(page, build_cfg)
        rnd["diagnosis"] = diagnose(rnd, page, build_cfg, rules, settings)
        weak = weak_sections(rnd["refinement"], build_cfg)
        kw_missing = len(kw.issues) if status(kw) == "fail" and "keyword_minimum" not in accepted \
            else 0
        read_score = round(100 * sc["parts"]["readability"], 1)
        # readability is a score, not a gate, but below target it still gets reviser rounds
        # until it is met or the rounds run out (the user, 2026-12-02)
        # the writer's word choice can still change: out of reach counts only after the
        # reviser had a round to pick shorter words
        reach = readability_reach(prose_html(page), rules) if n >= 2 else {"reachable": True}
        rnd["readability_reach"] = reach
        if not reach.get("reachable", True):
            report["readability_out_of_reach"] = reach
        read_gap = readability_gap(read_target, read_score, reach) \
            if "readability" not in sc["not_run"] and "readability" not in accepted else 0.0
        read_tried.append({"round": n, "score": read_score})
        # "partly" sentences come with the judge's fix: fixable, so they get reviser rounds
        # like a fail (reset rule 7, Control 2026-12-03); code-copied values are dropped instead
        partly = [v["id"] for v in verdict.get("sentences") or [] if v.get("verdict") == "partly"
                  and not str(v.get("id", "")).startswith(("box:", "table:"))]
        rnd["partly"] = partly
        # a deciding-question section that has text but doesn't answer its question
        no_answer = [c["section"] for c in verdict.get("coverage") or []
                     if c.get("answer") == "no"
                     and any(s["key"] == c["section"] and s["sentences"] for s in page["sections"])]
        r = {"page": page, "html": html, "verdict": verdict, "gates": gates, "kw": kw, "sc": sc,
             "failed": failed, "rnd": rnd, "n": n, "checks": checks, "not_run": round_not_run,
             "faq_dropped": faq_dropped, "out": out, "judged": judged, "vmem": vmem,
             "tone_memory": (sticky.remember(tone_findings, page) if judged else
                             # nothing was read: unread sentences stay "new" for the next judge
                             base["tone_memory"] if base is not None
                             else {"texts": [], "findings": []}),
             "tone_findings": tone_findings,
             "kw_missing": kw_missing, "weak": weak, "partly": partly, "read_gap": read_gap,
             "read_score": read_score, "no_answer": no_answer, "undo": undo}
        r["failing"] = failing_of(r)
        rnd["failing"] = fix_loop.order(r["failing"], build_cfg)
        line.update(open=len(r["failing"]))
        progress("checks_done")
        return r

    def failing_of(r: dict) -> dict:
        """{check name: detail} of every check this round fails, by the names of config
        loop.checks. Soft checks (partly backed, readability, weak sections, keyword fit,
        coverage, score) are in it too: the loop works on all of them, by priority."""
        out = {}
        for g in r["gates"]:
            for k in gate_keys(g):
                out[k] = {}
        if r["partly"]:
            out["partly_backed"] = {}
        if r["read_gap"]:
            out["readability"] = {}
        if r["weak"]:
            out["weak_sections"] = {}
        if r["kw_missing"]:
            out["keyword_fit"] = {}
        if r["no_answer"]:
            out["coverage"] = {}
        if r["judged"] and r["sc"]["total"] < settings["target_score"]:
            out["score"] = {}
        fc = r.get("fresh")
        if fc and not fc["agree"]:
            out[fix_loop.FRESH] = {}
        for k in out:     # a check built by code from config: the reviser can't change it
            out[k]["code_owned"] = k in code_owned
        return out

    def failures_for(r: dict) -> dict:
        """What the reviser is told about page r: every failure, the passing checks it must
        keep passing, the judge's concrete rewrites, keywords, readability targets."""
        if "failures" in r:
            return r["failures"]
        gates, kw, verdict, rnd, html, page, sc = (r[k] for k in ("gates", "kw", "verdict", "rnd",
                                                                   "html", "page", "sc"))
        f = _failures(gates + [kw], verdict)
        fc = r.get("fresh")
        if fc and not fc["agree"]:
            f["fresh_check"] = fc["findings"]
        f["faq_dropped"] = r["faq_dropped"]
        tone_skipped = [k["keyword"] for k in report["keywords_skipped"]
                        if isinstance(k, dict) and "tone wins" in str(k.get("reason"))]
        if tone_skipped:
            f["keywords_skipped_for_tone"] = tone_skipped
        rewrites = [{"id": x.get("id"), "evidence": x["evidence"], "rewrite": x["fix"]}
                    for x in r["tone_findings"] if x.get("fix")]
        tone_g = next((g for g in gates if g.name == "tone_voice"), None)
        rewrites += [{"id": None, "evidence": x["evidence"], "rewrite": x["fix"]}
                     for x in ((tone_g.input or {}).get("findings") or [] if tone_g else [])
                     if x.get("rule") == "keyword_chain"]
        if rewrites:
            f["tone_rewrites"] = rewrites
        # style notes: the reviser may improve them, never has to (the user 2026-12-07)
        notes = [{"id": x.get("id"), "evidence": x["evidence"], "kind": x.get("kind"),
                  "rewrite": x.get("fix")}
                 for x in ((tone_g.input or {}).get("advisory") or [] if tone_g else [])]
        if notes:
            f["tone_notes"] = notes
        # The reviser gets only what it can change: checks on code-built parts (config
        # diagnose.code_owned) stay in the round report but aren't sent (review 2026-12-02).
        f["diagnosis"] = [i for i in rnd["diagnosis"] if i["name"] not in code_owned]
        kw_failed = [g.name for g in gates + [kw] if status(g) == "fail"
                     and g.name in ("keyword_fit", "keyword_placement", "keyword_minimum")]
        if kw_failed:
            f["keywords"] = {
                "fit": kw.score, "min_fit": kw_cfg.get("min_fit"),
                "missing": missing_keywords(html, keyword_map, skipped),
                "failed": kw_failed,
                "placement": next((g.issues for g in gates if g.name == "keyword_placement"
                                   and status(g) == "fail"), []),
                "rules": rules_for(["keywords", *kw_failed], build_cfg)}
        if read_target is not None:
            hard = sorted((p for p in paragraph_readability(prose_html(page), rules)
                           if p["score"] is not None),
                          key=lambda p: p["score"])[:3]
            f["readability"] = {"score": r["read_score"], "target": read_target,
                                "below_target": r["read_score"] < read_target,
                                "hardest": hard,
                                # the 3 sentences to rewrite first (2026-12-04)
                                "sentences": hardest_sentences(page, rules)}
        f["score"] = {"total": sc["total"], "target": settings["target_score"]}
        # what this page already passes: a revision must keep it passing
        f["keep_passing"] = sorted(g.name for g in gates if status(g) == "pass")
        # and the rules of those checks, so a tone fix doesn't break them (2026-12-04: "Laut
        # Quelle" broke no_proof_on_page, a reworded career sentence external_framing)
        f["keep_passing_rules"] = keep_passing_rules(f["keep_passing"], build_cfg)
        r["failures"] = f
        return f

    def flag_for(base: dict, keys: list[str], whole: bool = False) -> list[str]:
        """The head lines and sections the reviser may change: where each failing check points
        (sentence ids, quoted text, section names, keyword targets), else the sections the
        check declares it reads (config loop.checks). Nothing named at all = the whole page."""
        page = base["page"]
        sec_keys = [s["key"] for s in page["sections"]]
        everything = list(fix_loop.HEAD) + sec_keys
        if whole:                    # the other approach: head lines and every section
            return everything
        gates = {g.name: g for g in base["gates"]}
        diag = base["rnd"]["diagnosis"]
        out: set[str] = set()
        for k in keys:
            gname = "tone_voice" if k in ("tone_hard", "tone_voice") else k
            ids, texts, secs = [], [], []
            g = gates.get(gname)
            if g is not None and status(g) == "fail":
                texts += list(g.issues or [])
                found = (g.input or {}).get("findings") if isinstance(g.input, dict) else None
                for x in found or []:
                    if x.get("id"):
                        ids.append(x["id"])
                    if x.get("evidence"):
                        texts.append(f"'{x['evidence']}'")
            if k == "partly_backed":
                ids += base["partly"]
            elif k == "readability":
                ids += [s["id"] for s in hardest_sentences(page, rules)]
            elif k == "weak_sections":
                secs += base["weak"]
            elif k == "coverage":
                secs += base["no_answer"]
            elif k == fix_loop.FRESH:
                texts += list((base.get("fresh") or {}).get("findings") or [])
            elif k in ("keyword_fit", "keyword_minimum", "keyword_placement"):
                for m in missing_keywords(base["html"], keyword_map, skipped):
                    t = m.get("target")
                    secs += (["title"] if t == "title" else ["meta_description"] if t == "meta"
                             else ["title", "meta_description"] if t == "head"
                             else [m.get("section")] if t in ("section", "heading", "cta") else [])
            for i in diag:
                if i["name"] in (k, gname):
                    for w in i["where"]:
                        (ids if re.fullmatch(r"s\d+", str(w)) else secs).append(w)
            hit = fix_loop.flagged_sections(page, ids=ids, texts=texts, keys=secs)
            if not hit:         # it names nothing on the page: the sections it declares
                declared = fix_loop.reads(k, build_cfg)
                hit = (everything if "all" in declared else
                       [x for d in declared for x in (["title", "meta_description"]
                                                      if d == "head" else [d]) if x in everything])
            out |= set(hit)
        return [k for k in everything if k in out] or everything

    def revise_step(n: int, base: dict, failing: dict, hints: dict) -> dict:
        """ONE reviser call: every failure ordered by priority, every passing check as a
        constraint, only the flagged sections. The answer is merged into the page it patched."""
        names = fix_loop.order(failing, build_cfg)
        rejected = hints.get("rejected")
        waived = (fix_loop.waivable(names, rejected, build_cfg) if hints["other"] else [])
        todo = [k for k in names if k not in waived]
        flagged = flag_for(base, todo, whole=hints["other"])
        fixable = [k for k in todo if not failing[k].get("code_owned")]
        line.update(round=n, agent="reviser", open=len(failing),
                    fixing=list(dict.fromkeys("tone_voice" if k == "tone_hard" else k
                                              for k in fixable)))
        emit()
        failures = fix_loop.without_waived(failures_for(base), waived,
                                           _tone_split(next((x for x in base["gates"] if x.name == "tone_voice"), None), hard_rules))
        failures["priority"] = [{"check": k, "tier": fix_loop.tier(k, build_cfg)} for k in todo]
        if waived:
            reason = (f"the other approach: {', '.join(waived)} rank lower than "
                      f"{', '.join(rejected['broke'])}, which every patch for them broke; "
                      "left out of this one call")
            failures["waived_checks"] = [{"check": k, "why": reason} for k in waived]
            entry = {"event": "dropped_rule", "round": n, "dropped": waived,
                     "because": rejected["broke"], "reason": reason}
            report["conflicts"].append(entry)
            fix_loop.log_conflict(conflicts_log, {"slug": programme["slug"], **entry})
        payload = {"programme": programme["name"],     # written exactly as given (8r)
                   "page": fix_loop.partial_page(_page_for_reviser(base["page"]), flagged,
                                                  base["out"].get("faq")),
                   "failures": failures, "facts": writer_facts, **extras(), "attempt": n,
                   "flagged": flagged,
                   **({"rejected_attempt": rejected} if rejected else {}),
                   **({"try_other_approach": {
                       "why": "the same failures came back; the whole page is open to you",
                       "instruction": "Fix them another way: other wording, or another section. "
                                      "If the only way breaks a check of higher priority, leave "
                                      "the lower-priority check out and say why."}}
                      if hints["other"] else {})}
        calls["reviser"] += 1
        fix_out = agents.revise(runner, models["reviser"], payload)
        note_feedback(fix_out)
        patches[n] = {"flagged": flagged, "fixing": todo, "waived": waived,
                      "other_approach": hints["other"], "retry": bool(rejected)}
        return fix_loop.merge(base["out"], fix_out, flagged)

    def guard_step(n: int, base: dict, r: dict, failing_old: dict) -> tuple[bool, dict | None]:
        """The regression guard: keep the patch or go back to the page before it. A judge
        check the base could not run (it was not asked) is a new finding of this round, not a
        break: it goes to the reviser with the rest."""
        # (a round that is unjudged too ran every code check on both pages: nothing is unknown)
        unknown = {k for k in r["failing"] if r["judged"] and not base["judged"]
                   and k not in failing_old and fix_loop.cost(k, build_cfg) == "llm"}
        tone_g = next((g for g in r["gates"] if g.name == "tone_voice"), None)
        hard_found = [f for f in ((tone_g.input or {}).get("findings") or []
                                  if tone_g is not None and isinstance(tone_g.input, dict) else [])
                      if tone_kinds.is_hard(f, hard_rules)]
        if ("tone_hard" in r["failing"] and r["judged"] and not base["judged"]
                and "tone_hard" not in failing_old and hard_found
                and all(f.get("source") == "judge" for f in hard_found)):
            unknown.add("tone_hard")       # only the judge saw it: new to the base, not a break
        res = fix_loop.guard(failing_old, r["failing"], build_cfg, unknown)
        keep, why = res["keep"], res["reason"]
        new_stand = fix_loop.standing(set(r["failing"]) - unknown, r["sc"]["total"], build_cfg)
        old_stand = fix_loop.standing(failing_old, base["sc"]["total"], build_cfg)
        # a programme name is a name: a patch that declines or rewrites it is undone, whatever
        # else it fixed (the user 2026-12-07)
        name_hit = tone_kinds.altered_name(base["page"], r["page"], programme["name"],
                                            facts_by_id)
        if name_hit:
            keep = False
            why = (f"the patch changed the programme name „{programme['name']}“ "
                   f"({', '.join(name_hit)}); it is written exactly as given")
        if keep and fix_loop.worse(new_stand, old_stand):
            keep, why = False, "the page got worse (the score never drops)"
        r["improved"] = keep and fix_loop.better(new_stand, old_stand)
        rnd = r["rnd"]
        rnd["guard"] = {**res, "keep": keep, "reason": why, "improved": r["improved"]}
        note = None
        for b in res["broke"]:
            entry = {"round": n, "fixed": res["top"], "broke": b, "fixed_all": res["fixed"],
                     "result": "kept" if keep else "reverted",
                     "tiers": {k: fix_loop.tier(k, build_cfg) for k in [res["top"], b] if k},
                     "why": (f"{b} ranks lower than {res['top']}: it goes on the next round's "
                             "list" if keep else why)}
            report["conflicts"].append(entry)
            fix_loop.log_conflict(conflicts_log, {"slug": programme["slug"], **entry})
            last_pair.update(entry)
        if not keep:
            rnd["rejected"] = (f"{why}" + (f": {', '.join(res['broke'])}" if res["broke"] else ""))
            rnd["broke"] = res["broke"]
            gates = {g.name: g for g in r["gates"]}

            def gate_of(b):
                return gates.get("tone_voice" if b.startswith("tone") else b)
            note = {"round": n, "why": rnd["rejected"], "broke": res["broke"],
                    "issues": [{"check": b, "issues": (gate_of(b).issues[:5] if gate_of(b)
                                                       and status(gate_of(b)) == "fail" else [])}
                               for b in res["broke"]],
                    "instruction": (
                        "Your last attempt " + (f"broke {', '.join(res['broke'])}" if res["broke"]
                                                else "made the page worse")
                        + " (a check of equal or higher priority than what it fixed). Revise "
                        "the page below again; fix its failures and keep every check in "
                        "keep_passing passing."
                        if res["broke"] or not name_hit else "")
                    + ((" " if res["broke"] else "")
                       + f"Your last attempt also changed the programme name. Write „{programme['name']}“ "
                       "exactly as given, never inflected, declined or reworded; build the "
                       "sentence around it instead. Revise the page below again and fix its failures."
                       if name_hit else "")}
        if not keep:
            r["undo"]()
        check_states["patch"] = "kept" if keep else "reverted"
        progress("patch_kept" if keep else "patch_reverted")
        return keep, note

    def fresh_step(r: dict) -> dict:
        check_states["fresh_check"] = "running"
        progress("fresh_check_running")
        fc = fresh(r)
        r["fresh"] = fc
        r["failing"] = failing_of(r)
        check_states["fresh_check"] = "passed" if fc["agree"] else "failed"
        progress("fresh_check_done")
        return fc

    def without_failed_hooks(base: dict) -> dict:
        """Alternative hooks are soft (Control ruling 2026-12-06, plan A3): the reviser works on them each round,
        but one still failing when the loop ends never blocks the page. Here the page is checked
        again without them (the judge reads only what changed), and they go to `skipped`. Only
        the default hook blocks."""
        alts = _failed_hooks(base["page"], base["verdict"], build_cfg, base.get("gates"))
        default_why = alts.pop("default", None)
        fallback = (_default_hook_fallback(programme)
                    if default_why and build_cfg.get("hook_fallback", True) else None)
        if not alts and not fallback:
            return base
        if alts and not base["page"].get("variants") and not fallback:
            return base
        hooks = {k: v for k, v in _out_hooks(base["out"]).items() if k not in alts}
        if fallback:          # the default hook still carries a claim: a plain question instead
            hooks["default"] = fallback
        out = {**base["out"], "hooks": hooks}
        r = check_step(len(report["rounds"]) + 1, out, base)
        # never worse than the page before (the same rule as the regression guard)
        if fix_loop.worse(fix_loop.standing(set(r["failing"]), r["sc"]["total"], build_cfg),
                          fix_loop.standing(set(base["failing"]), base["sc"]["total"], build_cfg)):
            return base
        from pipeline.personalise.variants import drop_failed_hooks
        drop_failed_hooks(r["page"], alts)       # the reason: why it failed, not "no hook written"
        r["hooks_dropped"] = alts
        report["hooks_dropped"] = {**report.get("hooks_dropped", {}), **alts}
        if fallback:
            report["default_hook_fallback"] = {"why": default_why, "hook": fallback}
            r["hooks_dropped"] = {**alts, "default": default_why}
        return r

    def keep_best_step(base: dict, kind: str) -> dict:
        """No release: the best page is kept. A page with only soft checks open and the score
        reached is still released when the fresh check agrees; else the user is asked.
        kind: rounds | oscillation | code_owned (pipeline/build/fix_loop.run_loop)."""
        base = without_failed_hooks(base)
        if base.get("hooks_dropped") and not base["failing"] and fresh_step(base)["agree"]:
            return finish(base)         # only alternative hooks were open: they are dropped
        failing = base["failing"]
        open_now = fix_loop.order(failing, build_cfg)
        if kind == "rounds":
            report["stopped"] = f"rounds ran out ({max_rounds})"
        elif kind == "code_owned":
            report["stopped"] = ("only checks built by code from config are open "
                                 f"({', '.join(open_now)}): the reviser can't change them")
        else:                    # the same failures again after another approach: escalate
            pair = {k: v for k, v in last_pair.items() if k in ("fixed", "broke", "result", "round")}
            # named only while it is a live conflict: the check we want fixed is still open and
            # either the check it broke is open too (kept patch) or the patch was reverted
            still_open = pair.get("fixed") in failing and (
                pair.get("broke") in failing or pair.get("result") == "reverted")
            report["stopped"] = ("no progress: the same failures again after another approach "
                                 f"({', '.join(open_now)})")
            report["escalation"] = {"why": "the same failures again after another approach",
                                    "open": open_now, "conflict": pair if still_open else None}
        if (not base["failed"] and base["sc"]["total"] >= settings["target_score"]
                and base["judged"] and "fresh" not in base and fresh_step(base)["agree"]):
            return finish(base)
        kept = report["rounds"][base["n"] - 1]
        note_readability(kept["score"], base["page"], kept["failed"])
        decision_not_run[:] = kept["not_run"]
        below = next((g["issues"][0] for g in kept["gates"] if g["name"] == "keyword_minimum"
                      and g["status"] == "fail" and g.get("issues")), None)
        reason = (f"no pass after {len(report['rounds'])} rounds ({report['stopped']}); kept round "
                  f"{base['n']} (failed gates: {', '.join(kept['failed']) or 'none'}; not run: "
                  f"{', '.join(kept['not_run']) or 'none'}; score "
                  f"{kept['score']['total']}, target {settings['target_score']})")
        fc = report.get("fresh_check")
        if fc and not fc["agree"]:
            reason = (f"the fresh check disagreed on round {fc['round']} "
                      f"({'; '.join(fc['findings'][:3])}); " + reason)
        decide("exception", f"{below}; {reason}" if below else reason, kept.get("diagnosis"))
        report["kept_round"] = base["n"]
        report["trace"] = _trace(base["page"], base["verdict"], facts_by_id, source_urls,
                                 source_info or {})
        return {"status": "exception", "page": base["page"], "html": base["html"],
                "report": report}

    steps = fix_loop.LoopSteps(
        write=write_step, check=check_step, failing=lambda r: r["failing"], fresh=fresh_step,
        finish=finish, revise=revise_step, guard=guard_step, keep_best=keep_best_step,
        on_step=on_step)
    return fix_loop.run_loop(steps, max_rounds)

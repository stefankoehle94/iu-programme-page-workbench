"""Writer → render → coded gates → judge → score → reviser, until pass or max_rounds.

Pass = every gate passes (no 'unsupported' verdict among them) AND total ≥ target_score.
The pipeline then decides on its own and logs why (Stefan 2026-12-02):
auto_released = pass and no top fact (config/settings.yaml `top_facts`) is a gap;
exception     = anything else; the best round (fewest failed gates, then highest total) is kept
                and the user is asked.
"""
from __future__ import annotations

import copy
import re
from html import escape as html_escape
from dataclasses import asdict, dataclass
from typing import Callable

from pipeline.build import agents
from pipeline.build.gates import (TONE_JUDGE_RULES, check_keyword_fit, check_tone_voice,
                                  missing_keywords, not_run, run_gates, status, visible_text)
from pipeline.build.diagnose import diagnose, refinement, weak_sections
from pipeline.build.keyword_match import matches as kw_matches
from pipeline.build.guidelines import rules_for
from pipeline.build.inputs import (field_labels, heading_for, is_regular_price, keyword_plan, model_fields, not_for_degree, page_gaps, usable_facts,
                                   writer_input)
from pipeline.build.render import render
from pipeline.build import sticky, terms as glossary_terms
from pipeline.build.tone_prefix import prefix_page
from pipeline.checks.text import CheckResult, check_glossary, paragraph_readability, check_readability, check_seo, fixed_terms, load_glossary, load_rules, readability_reach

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


def catalogue_rows(rows: list[dict], catalogue: dict) -> list[dict]:
    """Code check rows → catalogue rows (config build.yaml `checks`, the user 2026-12-03): one row
    per catalogue check, status = worst member, a member without a row = not_run (never a pass).
    A hidden_unless_fail row is dropped only while it passes (not_run still shows); it is marked pipeline_error.
    Code rows no catalogue check lists stay as they are (never silently dropped)."""
    by_name = {r.get("name"): r for r in rows}
    out, used = [], set()
    for key, c in catalogue.items():
        members = []
        for m in c.get("members") or []:
            used.add(m)
            members.append(by_name.get(m) or {"name": m, "status": "not_run"})
        worst = _worst([m.get("status") or "not_run" for m in members])
        if c.get("hidden_unless_fail") and worst == "pass":   # not_run still shows (no vacuous pass)
            continue
        out.append({"name": key, "label": c.get("label", key), "status": worst,
                    "members": members, "owner": c.get("owner"),
                    "pipeline_error": bool(c.get("hidden_unless_fail")),
                    **{f: c.get(f) for f in ("ui_line", "threshold", "pass_example",
                                              "fail_example")}})
    return out + [r for r in rows if r.get("name") not in used]


def round_rank(*, failed, not_run, kw_missing, total, invented_gates) -> tuple:
    """Which round is best (lower = better): fewest invented claims first (a failed
    nothing_invented gate, config build.yaml release_worthy), then fewest failed gates, not
    run checks, missing keywords, then the higher score (the user 2026-12-03: "without
    inventing anything")."""
    invented = sum(1 for g in failed if g in set(invented_gates or []))
    return (invented, len(failed), len(not_run), kw_missing, -total)


def readability_gap(target, score, reach: dict) -> float:
    """Points below the readability target that are worth a reviser round. 0 when there is
    no target, the target is met, or the subject's words put it out of reach (readability_reach)."""
    if target is None or score is None or not (reach or {}).get("reachable", True):
        return 0.0
    return round(max(0.0, target - score), 1)


def group_checks(rows: list[dict], groups: list[dict], catalogue: dict | None = None) -> list[dict]:
    """Check rows ({name, status, …}) into config check_groups, in config order. With a catalogue
    the rows are first merged into catalogue rows (catalogue_rows). A group's status is its
    worst member (fail > not_run > pass); a group with no member here is not_run. A row no
    group lists goes into a last group "ungrouped" (never silently dropped)."""
    if catalogue:
        rows = catalogue_rows(rows, catalogue)
    out, seen = [], set()
    for g in groups or []:
        listed = list(g.get("checks") or [])
        members = sorted((r for r in rows if r.get("name") in set(listed)),
                         key=lambda r: listed.index(r["name"]))
        seen |= {r.get("name") for r in members}
        out.append({"key": g["key"], "label": g["label"],
                    "status": _worst([r.get("status") or "not_run" for r in members]),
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
        sents = code_answer(p, by_fact)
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
        attach_images(page, image_log(programme["slug"], _root()))
        from pipeline.build.seo import set_seo
        set_seo(page, usable, programme, build_cfg)
    return page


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
            **({"hero": {**({"hook": {"text": out["hook"].strip()}}
                            if str(out.get("hook") or "").strip() else {}),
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
        from pipeline.build.blocks import drop_rejected
        drop_rejected(page, rejected)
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


def _faq_swap(page, verdict, plan, pick, fails, unanswered, given, report, n) -> None:
    """An FAQ answer that fails support gets one retry; the second failure (or no answer at
    all) swaps the question for the next reserve pick from the NEXT round on, logged (Control
    2026-12-03). Mutates plan, fails, given and report."""
    from pipeline.build.faq import norm as _norm
    bad = {v["id"] for v in verdict.get("sentences") or []
           if v.get("verdict") in ("partly", "unsupported", "framing_has_claim")}
    sec = next((s for s in page["sections"] if s["key"] == "faq"), None) or {}
    failing = {_norm(i["question"]).lower() for i in sec.get("faq") or []
               if set(i.get("sentence_ids") or []) & bad}
    out = []
    for p in list(plan):
        if _norm(p["question"]).lower() in failing:
            fails[p["id"]] = fails.get(p["id"], 0) + 1
        why = ("no answer from the writer and no quote that reads as a sentence"
               if p["id"] in unanswered else
               "its answer failed the support check twice" if fails.get(p["id"], 0) >= 2 else None)
        if why:
            out.append((p, why))
    used = {p["id"] for p in plan} | {s["id"] for s in report.get("faq_swapped") or []}
    for p, why in out:
        nxt = next((r for r in pick.get("skipped") or [] if r.get("reserve") and r["id"] not in used), None)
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
    if out:
        given["faq_questions"] = [q for q in given.get("faq_questions") or []
                                  if q not in {p["question"] for p, _ in out}]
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
    hook = ((page.get("hero") or {}).get("hook") or {}).get("text")
    if hook:                 # the hero hook is framing: the judge checks it for claims and hype
        head.append({"id": "hook", "section": "hero", "text": hook, "type": "framing",
                     "cited_facts": []})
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
    if ((page.get("hero") or {}).get("hook") or {}).get("text"):
        items.append(("hook", "framing"))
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


def _failures(gates: list, judge: dict) -> dict:
    return {"gates": [{"name": g.name, "issues": g.issues} for g in gates if status(g) == "fail"],
            "sentences": [v for v in judge["sentences"]
                          if v["verdict"] not in ("supported", "framing_ok")],
            "coverage": [c for c in judge["coverage"] if c["answer"] != "yes"]}


def _page_for_reviser(page: dict) -> dict:
    hook = ((page.get("hero") or {}).get("hook") or {}).get("text")
    return {"title": page["title"], "meta_description": page["meta_description"],
            **({"hook": hook} if hook else {}),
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
    extra = ({"findings": [{k: f.get(k) for k in ("rule", "source", "id", "evidence", "fix")}
                           for f in (g.input or {}).get("findings") or []]}
             if g.name == "tone_voice" and isinstance(g.input, dict) else {})
    return {**asdict(g), "status": status(g), "checked": about[0], "input": about[1], **extra}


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


def top_facts_check(top, top_if_present, usable_fields: set, all_fields: set) -> CheckResult:
    """Gate top_facts on its own (the loop adds accepted gaps): every top fact, and every
    top_facts_if_present field the facts contain, must be usable."""
    want = with_present(top, top_if_present, all_fields) or []
    gaps = sorted(set(want) - set(usable_fields))
    return CheckResult("top_facts", "gate", not gaps, None, [f"top fact is a gap: {f}" for f in gaps])


def accepted_gaps(decisions: list[dict] | None, slug: str, gaps: list[str],
                  model: str | None = None) -> list[dict]:
    """Top-fact gaps the user accepted in the Workbench ("Accept as gap"; Stefan: "Publish
    without it"): a who=user resolve that overrules a top_fact_gap exception of that field and
    programme. A pipeline resolve, another field, programme or exception kind doesn't count."""
    log = [d for d in decisions or [] if d.get("slug") == slug]
    by_id = {d.get("id"): d for d in log}
    out = []
    for d in log:
        if d.get("who") != "user" or d.get("action") != "resolve":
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
    accepted = [a for a in accepted if a.get("scope") != "page_text"
                or (text_fp is not None and a.get("fingerprint") == text_fp)]
    names = frozenset(a["name"] for a in accepted)
    held = report.pop("readability_unmet_accepted", None)
    if held and "readability" not in names:
        report["readability_unmet"] = held          # new text: the card is open again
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


def glossary_terms_key(term) -> str:
    return " ".join(str(term or "").lower().split())


def _build_page(programme: dict, fact_doc: dict, runner, *, settings: dict, build_cfg: dict,
                models: dict, source_urls: dict, sources_cfg: dict,
                source_info: dict | None = None, keyword_map: dict | None = None,
                rules: dict | None = None, glossary: dict | None = None,
                decisions: list[dict] | None = None, revise_from: dict | None = None,
                accepted: frozenset = frozenset(), on_round=None, on_step=None,
                questions: dict | None = None, terms: list | None = None,
                research=None, feedback: list[dict] | None = None) -> dict:
    """feedback: the user's wishes for this page (pipeline/build/feedback.wishes), given to the
    writer and reviser as `user_feedback`; never a fact (the user 2026-12-04).
    terms: the usable glossary terms (pipeline/build/terms.py), citable as "term:<id>".
    research: term research (pipeline/build/term_research.Researcher): a term the judge asks to
    explain without a glossary entry is looked up on approved hosts; a found entry is usable
    in the same build (2026-12-04).
    accepted: checks the user accepted for these inputs; they don't block or get rounds.
    revise_from = {"page": page.json, "failures": {...}}: round 1 is the reviser working
    on that page instead of the writer (e.g. fixable Lighthouse audits, STEP 7); the same
    loop, gates and max_rounds as any build."""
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
    best, candidate, prev_page, prev_failures = None, None, None, None
    # release-worthy loop (the user 2026-12-03): stop after N rounds without progress
    invented_gates = (build_cfg.get("release_worthy") or {}).get("nothing_invented") or []
    stop_after = int((build_cfg.get("loop") or {}).get("stop_after_no_progress") or 2)
    best_progress, stale, best_base = None, 0, None
    plain_cells: dict = {}          # fact_id -> why its copied value left the box/table (tone)
    base_failed = None              # failed gates of the page this round revises
    rejected_note = None
    read_tried: list[dict] = []
    kw_cfg = build_cfg.get("keywords") or {}
    tone_base = None                # what the judge found on the page this round revises
    best_base_tone = None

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
                   and getattr(by_name.get(c), "input", None)]
        blocking = [c for c in decision_not_run if c in required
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
        v = _complete_judge(agents.fresh_check(runner, models.get("fresh_check") or models["judge"],
                                               payload), r["page"])
        v, _ = _overrule_framing(v, r["page"], programme, keyword_map, usable, build_cfg)
        findings = [f"{x['id']}: {x['verdict']}: {x.get('reason', '')}" for x in v["sentences"]
                    if x["verdict"] in ("unsupported", "framing_has_claim")]
        tone = check_tone_voice(r["html"], rules, glossary, v,
                                (build_cfg.get("tone_voice") or {}).get("judge_rules")
                                or TONE_JUDGE_RULES, programme.get("name"))
        # only a hard rule blocks here (Control 2026-12-04): every sentence was already judged
        # in full when it was written or changed; a soft finding of this second read is a note
        notes = []
        for f in (tone.input or {}).get("findings") or [] if status(tone) == "fail" else []:
            line = f"tone {f['rule']} ({f['source']}): '{f['evidence']}'" + (
                f" – {f['fix']}" if f.get("fix") else "")
            if f["source"] == "code" or f["rule"] in hard_rules:
                findings.append(line)
            else:
                notes.append(line)
        fc = {"round": r["n"], "agree": not findings, "findings": findings, "notes": notes,
              "partly": [x["id"] for x in v["sentences"] if x["verdict"] == "partly"]}
        report.setdefault("fresh_checks", []).append(fc)
        report["fresh_check"] = fc
        return fc

    def release(r: dict) -> dict | None:
        """finish() only when the fresh check agrees; else None (the loop goes on)."""
        return finish(r) if fresh(r)["agree"] else None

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

    # The loop's steps (Control 2026-12-03, from the LangGraph trial): the round body cut into
    # named steps that run_plain calls. Code moved unchanged; round-local values pass from step
    # to step in one dict, the rest stays in this function as before.
    def write_step(n: int):
        """Writer (round 1) or reviser (later rounds): one model call."""
        if on_round is not None:        # live progress for the Workbench (iu13, 2026-12-03)
            last = report["rounds"][-1] if report["rounds"] else None
            on_round({"round": n, "max_rounds": settings["max_rounds"],
                      "agent": "writer" if n == 1 and revise_from is None else "reviser",
                      "fixing": fixing_now(prev_failures if n > 1 else
                                           (revise_from or {}).get("failures")),
                      "open": (len(last.get("failed") or []) + len(last.get("not_run") or []))
                      if last else None})
        if n == 1 and revise_from is not None:
            out = agents.revise(runner, models["reviser"],
                                {"page": _page_for_reviser(revise_from["page"]),
                                 "failures": revise_from["failures"], "facts": writer_facts,
                                 **({"faq_facts": given["faq_facts"]} if given.get("faq_facts") else {}),
                                 **({"terms": agent_terms} if agent_terms else {}), **fb_extra})
        elif n == 1:
            out = agents.write(runner, models["writer"], given)
        else:
            # every attempt differs (attempt number, and why the last one was rejected), so a
            # retry is a new model call, never the cached answer to the same prompt
            out = agents.revise(runner, models["reviser"],
                                {"page": _page_for_reviser(prev_page),
                                 "failures": prev_failures, "facts": writer_facts,
                                 **({"faq_facts": given["faq_facts"]} if given.get("faq_facts") else {}),
                                 **({"terms": agent_terms} if agent_terms else {}),
                                 "attempt": n, **fb_extra,
                                 **({"rejected_attempt": rejected_note} if rejected_note else {})})
        used = {str(u.get("id")): str(u.get("change") or "").strip()
                for u in (out.get("feedback_used") or []) if isinstance(u, dict)}
        for row in report.get("user_feedback") or []:
            if used.get(row["id"]):
                row["change"] = used[row["id"]]
        return out

    def check_step(n: int, out) -> dict:
        """The page from the answer, the judge, the code checks and the score; the round record."""
        nonlocal best, best_progress, stale
        page = assemble(out, programme, usable, build_cfg, keyword_map=keyword_map,
                        faq_plan=faq_plan)
        faq_dropped = page.pop("faq_dropped", [])
        filled, unanswered = page.pop("faq_filled", []), page.pop("faq_unanswered", [])
        for e in filled:
            report.setdefault("faq_filled", []).append({"round": n, **e})
        page, renamed = rename_institution(page, build_cfg.get("institution"))
        if renamed:
            report.setdefault("institution_renamed", []).append({"round": n, "ids": renamed})
        page, prefixed = prefix_page(page)       # mechanical slips, fixed in code (2026-12-04)
        for e in prefixed:
            report.setdefault("prefixes", []).append({"round": n, **e})
        scope = sticky.scope(page, tone_base) if tone_base is not None else None
        for d in faq_dropped:                       # every question dropped in any round
            if d not in report["faq_dropped"]:
                report["faq_dropped"].append(d)
        verdict = _complete_judge(agents.judge(runner, models["judge"],
                                               _judge_payload(page, facts_by_id, source_urls,
                                                              question_sections,
                                                              (build_cfg.get("price_label") or {})
                                                              .get("regular"),
                                                              (build_cfg.get("tone_voice") or {})
                                                              .get("rubric"),
                                                              build_cfg.get("institution"),
                                                              agent_terms, scope)), page)
        verdict, overruled = _overrule_framing(verdict, page, programme, keyword_map, usable,
                                               build_cfg)
        if research is not None:          # look up terms the glossary lacks (2026-12-04)
            for ev in glossary_terms.explain_requests(verdict.get("tone") or [], terms):
                res = research(ev)
                if res.get("result") == "found" and res.get("entry"):
                    add_term(res["entry"])
                done = report.setdefault("term_research", [])
                if not any(glossary_terms_key(d["term"]) == glossary_terms_key(ev) for d in done):
                    done.append({"round": n, **{k: v for k, v in res.items() if k != "cached"}})
        # "explain X" only with a glossary definition, else a plainer word (2026-12-04)
        verdict["tone"], explain_log = glossary_terms.rewrite_explain_fixes(
            verdict.get("tone") or [], terms)
        sticky_log = None
        if tone_base is not None:
            verdict["tone"], sticky_log = sticky.apply(verdict["tone"], page, tone_base, hard_rules)
        page, dropped, verdict = _drop_unsupported_values(page, verdict)
        page, verdict, routed = route_tone_cells(page, verdict, plain_cells)
        if faq_plan:
            _faq_swap(page, verdict, faq_plan, faq_pick, faq_fails, unanswered, given, report, n)
        for e in routed:
            report.setdefault("values_plain", []).append({"round": n, **e})
        page["study_models"] = study_models(
            page.get("fact_box"), fact_doc.get("model_gaps"),
            tuple((build_cfg.get("study_models") or {}).get("fields") or MODEL_FIELDS))
        brow = eyebrow(page.get("fact_box"), facts_by_id,
                       (build_cfg.get("eyebrow") or {}).get("proposed_by"))
        if brow:
            page["eyebrow"] = brow
        html = render(page, facts_by_id, source_urls, source_info, build_cfg)
        kw = check_keyword_fit(page, html, keyword_map, skipped)
        gates = run_gates(page, html, facts_by_id, allowed, source_urls, sources_cfg,
                          judge=verdict, rules=rules, glossary=glossary, keyword_map=keyword_map,
                          stuffing_max=kw_cfg.get("stuffing_max"), skipped=skipped,
                          min_fit=kw_cfg.get("min_fit"), fit=kw, build_cfg=build_cfg,
                          programme_name=programme["name"])
        # tone wins over keywords (the user 2026-12-03): a keyword the judge's tone finding
        # quotes only fits as a label or stiff phrase. It is skipped from the next round on
        # (skipped, not missing; never the primary or its H1 variant) and the reviser gets
        # the judge's rewrite instead.
        tone_g = next((g for g in gates if g.name == "tone_voice"), None)
        tone_findings = [f for f in ((tone_g.input or {}).get("findings") or [] if tone_g else [])
                         if f.get("source") == "judge"]
        tone_skip_now = []
        for f in tone_findings:
            for k in (keyword_map or {}).get("keywords") or []:
                kwd = (k.get("keyword") or "").strip()
                if (kwd and k.get("must_appear") and kwd not in skipped
                        and k.get("priority") not in ("primary", "primary_variant")
                        and k.get("target") in ("section", "heading")
                        and kw_matches(kwd, f["evidence"])):
                    skipped.add(kwd)
                    tone_skip_now.append(kwd)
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
                                 "score": sc, "judge": verdict, "judge_overruled": overruled})
        rnd = report["rounds"][-1]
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
        rnd["groups"] = group_checks(
            [{"name": g["name"], "status": g["status"]} for g in rnd["gates"]]
            + [{k: v for k, v in r.items()} for r in score_rows],
            build_cfg.get("check_groups") or [], build_cfg.get("checks"))
        rnd["refinement"] = refinement(page, build_cfg)
        rnd["diagnosis"] = diagnose(rnd, page, build_cfg, rules, settings)
        weak = weak_sections(rnd["refinement"], build_cfg)
        kw_missing = len(kw.issues) if status(kw) == "fail" and "keyword_minimum" not in accepted \
            else 0
        rank = round_rank(failed=failed, not_run=round_not_run, kw_missing=kw_missing,
                          total=sc["total"], invented_gates=invented_gates)
        # a rewrite that invents a claim (more failed nothing_invented gates than the best
        # round) is rejected: the next round revises the best round, not this one
        rnd["rejected"] = (f"adds an unbacked claim ({', '.join(g for g in failed if g in invented_gates)})"
                           if best is not None and rank[0] > best[0][0] else None)
        # no thrashing (Control 2026-12-03): a revision that breaks a check the page it revised
        # had passed, without failing fewer checks, is rejected; the base is revised again
        broke = sorted(set(failed) - base_failed) if base_failed is not None else []
        if broke and len(failed) >= len(base_failed) and not rnd["rejected"]:
            rnd["rejected"] = (f"breaks {', '.join(broke)} that passed in the page it revised")
            rnd["broke"] = broke
        is_best = (best is None or rank < best[0]) and not rnd.get("broke")
        this = {"page": page, "html": html, "verdict": verdict, "n": n, "sc": sc,
                "checks": checks, "not_run": round_not_run, "faq_dropped": faq_dropped}
        if is_best:
            best = (rank, page, html, n, verdict)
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
        progress = rank[:4] + (len(weak), len(partly), read_gap, rank[4])
        if best_progress is None or progress < best_progress:
            best_progress, stale = progress, 0
        else:
            stale += 1
        tone_memory = sticky.remember(tone_findings, page)
        return {"page": page, "html": html, "verdict": verdict, "gates": gates, "kw": kw,
                "tone_memory": tone_memory,
                "sc": sc, "failed": failed, "rnd": rnd, "this": this, "is_best": is_best,
                "tone_findings": tone_findings, "faq_dropped": faq_dropped,
                "kw_missing": kw_missing, "weak": weak, "partly": partly, "read_gap": read_gap,
                "read_score": read_score}

    def decide_step(n: int, r: dict) -> dict | None:
        """Release (fresh check agrees) or not; r["fresh_said"] for the next step."""
        nonlocal candidate
        this, failed, sc, kw_missing, weak, read_gap, partly = (
            r[k] for k in ("this", "failed", "sc", "kw_missing", "weak", "read_gap", "partly"))
        if not failed and sc["total"] >= settings["target_score"]:
            fresh_said = None
            if not kw_missing and not weak and not read_gap and not partly:
                out = release(this)
                if out:
                    return out
                fresh_said = report["fresh_check"]
            # passes, but keywords are missing, a section is weak (refinement rubric), a
            # sentence is only partly backed or the page reads too hard: keep the best such
            # round and try again while rounds remain
            cand_rank = (kw_missing, len(weak), len(partly), read_gap, -sc["total"])
            if fresh_said is None and (candidate is None or cand_rank < candidate[0]):
                candidate = (cand_rank, this)      # a round the fresh check rejected never is
            if stale >= stop_after and candidate is not None:
                # rounds that fixed nothing (no keyword, weak section, partly sentence or
                # readability point): stop spending and release the best candidate
                report["stopped"] = f"no progress in {stop_after} rounds after round {n - stop_after}"
                out = release(candidate[1])
                if out:
                    return out
                candidate = None
        else:
            fresh_said = None
        r["fresh_said"] = fresh_said
        return None

    def prepare_step(n: int, r: dict) -> bool:
        """What the reviser gets next round; True = stop (no progress)."""
        nonlocal prev_page, prev_failures, rejected_note, best_base, base_failed
        nonlocal tone_base, best_base_tone
        page, html, verdict, gates, kw, sc, failed, rnd, is_best = (
            r[k] for k in ("page", "html", "verdict", "gates", "kw", "sc", "failed", "rnd",
                           "is_best"))
        tone_findings, faq_dropped, read_score, fresh_said = (
            r[k] for k in ("tone_findings", "faq_dropped", "read_score", "fresh_said"))
        prev_page, prev_failures = page, _failures(gates + [kw], verdict)
        if fresh_said is not None:
            prev_failures["fresh_check"] = fresh_said["findings"]
        prev_failures["faq_dropped"] = faq_dropped
        tone_skipped = [k["keyword"] for k in report["keywords_skipped"]
                        if isinstance(k, dict) and "tone wins" in str(k.get("reason"))]
        if tone_skipped:
            prev_failures["keywords_skipped_for_tone"] = tone_skipped
        rewrites = [{"id": f.get("id"), "evidence": f["evidence"], "rewrite": f["fix"]}
                    for f in tone_findings if f.get("fix")]
        tone_g = next((g for g in gates if g.name == "tone_voice"), None)
        rewrites += [{"id": None, "evidence": f["evidence"], "rewrite": f["fix"]}
                     for f in ((tone_g.input or {}).get("findings") or [] if tone_g else [])
                     if f.get("rule") == "keyword_chain"]
        if rewrites:
            prev_failures["tone_rewrites"] = rewrites
        # The reviser gets only what it can change: checks on code-built parts (config
        # diagnose.code_owned) stay in the round report but aren't sent (review 2026-12-02).
        code_owned = set((build_cfg.get("diagnose") or {}).get("code_owned") or [])
        prev_failures["diagnosis"] = [i for i in rnd["diagnosis"] if i["name"] not in code_owned]
        kw_failed = [g.name for g in gates + [kw] if status(g) == "fail"
                     and g.name in ("keyword_fit", "keyword_placement", "keyword_minimum")]
        if kw_failed:
            prev_failures["keywords"] = {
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
            prev_failures["readability"] = {"score": read_score, "target": read_target,
                                            "below_target": read_score < read_target,
                                            "hardest": hard,
                                            # the 3 sentences to rewrite first (2026-12-04)
                                            "sentences": hardest_sentences(page, rules)}
        prev_failures["score"] = {"total": sc["total"], "target": settings["target_score"]}
        # what this page already passes: a revision must keep it passing
        prev_failures["keep_passing"] = sorted(g.name for g in gates if status(g) == "pass")
        # and the rules of those checks, so a tone fix doesn't break them (2026-12-04: "Laut
        # Quelle" broke no_proof_on_page, a reworded career sentence external_framing)
        prev_failures["keep_passing_rules"] = keep_passing_rules(prev_failures["keep_passing"],
                                                                 build_cfg)
        rejected_note = None
        this_failed = set(failed)
        if is_best:
            best_base = (page, prev_failures, this_failed)
            best_base_tone = r["tone_memory"]
        if not rnd["rejected"]:
            base_failed = this_failed
            tone_base = r["tone_memory"]
        elif best_base is not None:
            prev_page, prev_failures, base_failed = best_base
            tone_base = best_base_tone
            names = set(rnd.get("broke") or []) or set(invented_gates)
            rejected_note = {"round": n, "why": rnd["rejected"],
                             "issues": [{"check": g.name, "issues": g.issues[:5]} for g in gates
                                        if status(g) == "fail" and g.name in names],
                             "instruction": (
                                 "Your last attempt broke checks that passed before ("
                                 + ", ".join(rnd["broke"]) + "). Revise the page below again; "
                                 "fix its failures and keep every check in keep_passing passing."
                                 if rnd.get("broke") else
                                 "Your last attempt added a claim no cited fact backs. Revise "
                                 "the page below again; fix its failures without adding any "
                                 "claim.")}
        if stale >= stop_after:
            report["stopped"] = f"no progress in {stop_after} rounds after round {n - stop_after}"
            return True
        return False

    def keep_best_step() -> dict:
        """No release: the best round is kept and the user is asked (exception)."""
        report.setdefault("stopped", f"rounds ran out ({settings['max_rounds']})")

        if candidate is not None:
            out = release(candidate[1])
            if out:
                return out
        kept = report["rounds"][best[3] - 1]
        note_readability(kept["score"], best[1], kept["failed"])
        decision_not_run[:] = kept["not_run"]
        below = next((g["issues"][0] for g in kept["gates"] if g["name"] == "keyword_minimum"
                      and g["status"] == "fail" and g.get("issues")), None)
        reason = (f"no pass after {len(report['rounds'])} rounds ({report['stopped']}); kept round {best[3]} "
                  f"(failed gates: {', '.join(kept['failed']) or 'none'}; not run: "
                  f"{', '.join(kept['not_run']) or 'none'}; score "
                  f"{kept['score']['total']}, target {settings['target_score']})")
        fc = report.get("fresh_check")
        if fc and not fc["agree"]:
            reason = (f"the fresh check disagreed on round {fc['round']} "
                      f"({'; '.join(fc['findings'][:3])}); " + reason)
        decide("exception", f"{below}; {reason}" if below else reason, kept.get("diagnosis"))
        report["kept_round"] = best[3]
        report["trace"] = _trace(best[1], best[4], facts_by_id, source_urls, source_info or {})
        return {"status": "exception", "page": best[1], "html": best[2], "report": report}

    steps = LoopSteps(write=write_step, check=check_step, decide=decide_step,
                      prepare=prepare_step, keep_best=keep_best_step, on_step=on_step)
    return run_plain(steps, settings["max_rounds"])


# ---------- the loop's steps and how it moves between them (Control 2026-12-03) ----------

# The diagram reads these (pipeline/build/loop_diagram.py, Workbench "How the agents work").
# tests/test_loop_steps.py runs the loop and fails when a step it marks, or a move from one
# step to the next, is missing here: a step added in code must be added here too.
LOOP_STEPS = {"write": "Writer writes", "checks": "Judge and code checks",
              "decide": "Release or revise?", "revise": "Reviser fixes",
              "keep_best": "Keep the best round"}
LOOP_EDGES = (("start", "write", None), ("write", "checks", None), ("checks", "decide", None),
              ("decide", "done", "all checks pass"), ("decide", "revise", "fix and retry"),
              ("decide", "keep_best", "rounds used or no progress"),
              ("revise", "checks", None), ("keep_best", "done", "best round kept"))


@dataclass(frozen=True)
class LoopSteps:
    """The build loop's steps (_build_page); run_plain calls them in order."""
    write: Callable[[int], dict]                    # n -> the writer's / reviser's answer
    check: Callable[[int, dict], dict]              # n, answer -> this round's values
    decide: Callable[[int, dict], dict | None]      # n, round -> released result or None
    prepare: Callable[[int, dict], bool]            # n, round -> stop now?
    keep_best: Callable[[], dict]                   # -> exception result with the best round
    on_step: Callable[[str], None] | None = None    # Workbench: the step running now

    def mark(self, step: str) -> None:
        if self.on_step is not None:
            self.on_step(step)


def run_plain(steps: LoopSteps, max_rounds: int) -> dict:
    """The rounds: write, checks, decide; revise until released, out of rounds or no progress.
    Every mark() is a step in LOOP_STEPS, every move between marks an edge in LOOP_EDGES."""
    for n in range(1, max_rounds + 1):
        steps.mark("write" if n == 1 else "revise")
        out = steps.write(n)
        steps.mark("checks")
        r = steps.check(n, out)
        steps.mark("decide")
        done = steps.decide(n, r)
        if done:
            return done
        if steps.prepare(n, r):
            break
    steps.mark("keep_best")
    return steps.keep_best()

"""Writer → render → coded gates → judge → score → reviser, until pass or max_rounds.

Pass = every gate passes (no 'unsupported' verdict among them) AND total ≥ target_score.
Otherwise the best round goes to a human: fewest failed gates, then highest total.
"""
from __future__ import annotations

import copy
from dataclasses import asdict

from pipeline.build import agents
from pipeline.build.gates import run_gates
from pipeline.build.inputs import model_fields, page_gaps, usable_facts, writer_input
from pipeline.build.render import render
from pipeline.checks.text import check_glossary, check_readability, check_seo, load_glossary, load_rules

COVERAGE = {"yes": 1.0, "partly": 0.5, "no": 0.0}
SUPPORT = {"supported": 1.0, "partly": 0.5}


def score(judge: dict, page: dict, html: str, rules: dict, glossary: dict, cfg: dict) -> dict:
    """Quality and SEO, 0–100 each (docs/verification_rubric.md §5)."""
    w = cfg["quality_weights"]
    verdicts = {v["id"]: v["verdict"] for v in judge.get("sentences") or []}
    facts = [s["id"] for sec in page["sections"] for s in sec["sentences"] if s["type"] == "fact"]
    support = sum(SUPPORT.get(verdicts.get(i), 0.0) for i in facts) / len(facts) if facts else 0.0
    questions = [s["key"] for s in cfg["sections"] if s.get("question")]
    answers = {c["section"]: c["answer"] for c in judge.get("coverage") or []}
    for sec in page["sections"]:     # an empty section answers nothing, whatever the judge says
        if not sec["sentences"] and not sec.get("table"):
            answers[sec["key"]] = "no"
    coverage = sum(COVERAGE.get(answers.get(q, "no"), 0.0) for q in questions) / len(questions)
    readability = (check_readability(html, rules).score or 0.0) / 100
    gloss = 1.0 if check_glossary(html, glossary).passed else 0.0
    quality = 100 * (w["support"] * support + w["coverage"] * coverage
                     + w["readability"] * readability + w["glossary"] * gloss)
    seo = check_seo(html, rules).score or 0.0
    weights = cfg["weights"]
    return {"quality": round(quality, 1), "seo": round(seo, 1),
            "total": round(weights["quality"] * quality + weights["seo"] * seo, 1),
            "parts": {"support": round(support, 3), "coverage": round(coverage, 3),
                      "readability": round(readability, 3), "glossary": gloss}}


def _tables(section: dict, usable: list[dict], labels: dict) -> list[dict]:
    """Per-study-model rows for this section's model-scoped fields, straight from facts."""
    rows, seen = [], set()
    for f in sorted(usable, key=lambda f: f["id"]):
        if f["field"] in (section.get("fields") or []) and f["field"] in labels and f.get("model"):
            if (f["model"], f["field"]) in seen:
                continue
            seen.add((f["model"], f["field"]))
            rows.append({"model": f["model"], "field": f["field"], "label": labels[f["field"]],
                         "value": f["value"], "fact_id": f["id"]})
    return rows


def assemble(out: dict, programme: dict, usable: list[dict], build_cfg: dict) -> dict:
    """Writer output → page.json: fixed headings, sentence ids s1…sN, code-built tables, CTA."""
    by_key = {s["key"]: s for s in out["sections"]}
    labels = model_fields()
    sections, n = [], 0
    for sec in build_cfg["sections"]:
        sentences = []
        for s in (by_key.get(sec["key"]) or {}).get("sentences") or []:
            n += 1
            sentences.append({"id": f"s{n}", "text": s["text"], "type": s["type"],
                              "fact_ids": list(s.get("fact_ids") or [])})
        sections.append({"key": sec["key"], "heading": sec.get("heading"),
                         "sentences": sentences, "table": _tables(sec, usable, labels)})
    degree = sorted((f for f in usable if f["field"] == "degree"), key=lambda f: f["id"])
    h1 = (build_cfg["h1_with_degree"].format(name=programme["name"], degree=degree[0]["value"])
          if degree else build_cfg["h1"].format(name=programme["name"]))
    return {"programme": programme["slug"], "title": out["title"],
            "meta_description": out["meta_description"], "h1": h1,
            "h1_fact_ids": [degree[0]["id"]] if degree else [],
            "sections": sections, "cta": dict(build_cfg["cta"])}


def _judge_payload(page: dict, facts_by_id: dict, source_urls: dict) -> dict:
    def cited(ids):
        return [{"id": i, "field": facts_by_id[i]["field"], "model": facts_by_id[i].get("model"),
                 "quote": facts_by_id[i]["quote"], "source_url": source_urls.get(facts_by_id[i].get("source_id"))}
                for i in ids if i in facts_by_id]
    head = [{"id": key, "section": "head", "text": page[key], "type": "framing", "cited_facts": []}
            for key in ("title", "meta_description")]
    return {"sections": [{"key": sec["key"], "heading": sec["heading"]} for sec in page["sections"]],
            "sentences": head + [{"id": s["id"], "section": sec["key"], "text": s["text"],
                                  "type": s["type"], "cited_facts": cited(s["fact_ids"])}
                                 for sec in page["sections"] for s in sec["sentences"]]}


FACT_VERDICTS = {"supported", "partly", "unsupported"}
FRAMING_VERDICTS = {"framing_ok", "framing_has_claim"}


def _complete_judge(judge: dict, page: dict) -> dict:
    """Un-checked is not passed: a missing verdict, or one that doesn't fit the sentence type,
    becomes the failing verdict (fact → unsupported, framing/title/meta → framing_has_claim)."""
    given = {v["id"]: v for v in judge["sentences"]}
    items = [(k, "framing") for k in ("title", "meta_description")]
    items += [(s["id"], s["type"]) for sec in page["sections"] for s in sec["sentences"]]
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
    return {"sentences": out, "coverage": copy.deepcopy(judge["coverage"])}


def _failures(gates: list, judge: dict) -> dict:
    return {"gates": [{"name": g.name, "issues": g.issues} for g in gates if not g.passed],
            "sentences": [v for v in judge["sentences"]
                          if v["verdict"] not in ("supported", "framing_ok")],
            "coverage": [c for c in judge["coverage"] if c["answer"] != "yes"]}


def _page_for_reviser(page: dict) -> dict:
    return {"title": page["title"], "meta_description": page["meta_description"],
            "sections": [{"key": s["key"], "sentences": s["sentences"]} for s in page["sections"]]}


def build_page(programme: dict, fact_doc: dict, runner, *, settings: dict, build_cfg: dict,
               models: dict, source_urls: dict, sources_cfg: dict,
               rules: dict | None = None, glossary: dict | None = None) -> dict:
    rules = rules or load_rules()
    glossary = glossary if glossary is not None else load_glossary()
    allowed = set(build_cfg["allowed_statuses"])
    usable = usable_facts(fact_doc, allowed)
    gaps = page_gaps(usable, build_cfg["sections"])
    report = {"programme": programme["slug"], "models": dict(models), "gaps": gaps,
              "usable_facts": len(usable), "rounds": []}
    if not usable:
        report["reason"] = "no facts with an allowed status; nothing to write from"
        return {"status": "needs_human", "page": None, "html": None, "report": report}

    facts_by_id = {f["id"]: f for f in fact_doc.get("facts") or []}
    given = writer_input(programme, usable, build_cfg["sections"])
    writer_facts = [f for s in given["sections"] for f in s["facts"]]
    cfg = {**build_cfg, **settings}
    best, prev_page, prev_failures = None, None, None
    for n in range(1, settings["max_rounds"] + 1):
        if n == 1:
            out = agents.write(runner, models["writer"], given)
        else:
            out = agents.revise(runner, models["reviser"],
                                {"page": _page_for_reviser(prev_page),
                                 "failures": prev_failures, "facts": writer_facts})
        page = assemble(out, programme, usable, build_cfg)
        html = render(page, facts_by_id, source_urls)
        verdict = _complete_judge(agents.judge(runner, models["judge"],
                                               _judge_payload(page, facts_by_id, source_urls)), page)
        gates = run_gates(page, html, facts_by_id, allowed, source_urls, sources_cfg,
                          judge=verdict, rules=rules, glossary=glossary)
        sc = score(verdict, page, html, rules, glossary, cfg)
        failed = [g.name for g in gates if not g.passed]
        report["rounds"].append({"round": n, "agent": "writer" if n == 1 else "reviser",
                                 "gates": [asdict(g) for g in gates], "failed": failed,
                                 "score": sc, "judge": verdict})
        rank = (len(failed), -sc["total"])
        if best is None or rank < best[0]:
            best = (rank, page, html, n)
        if not failed and sc["total"] >= settings["target_score"]:
            report["passed_round"] = n
            return {"status": "in_review", "page": page, "html": html, "report": report}
        prev_page, prev_failures = page, _failures(gates, verdict)
        prev_failures["score"] = {"total": sc["total"], "target": settings["target_score"]}

    report["reason"] = (f"no pass after {settings['max_rounds']} rounds; kept the round with the "
                        f"fewest failed gates, then the highest score")
    report["kept_round"] = best[3]
    return {"status": "needs_human", "page": best[1], "html": best[2], "report": report}

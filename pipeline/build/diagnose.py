"""Diagnose → targeted reviser loop (spec "Diagnose → targeted reviser loop + refinement rubric").

After every round, code (no model) says what lost points and why, with the guideline rows that
tell a writer how to fix it, quoted word for word (pipeline/build/guidelines.py). The reviser gets
the items in failures.diagnosis. Stefan: loops "need to run without specific promting".

  refinement(page, build_cfg) -> {score, sections: {key: {score, failed: [check names]}}}
  diagnose(round_entry, page, build_cfg, rules, settings) -> [{kind, name, cause, where,
                                                               instruction, rules}]
"""
from __future__ import annotations

import re

from pipeline.build.guidelines import rules_for
from pipeline.checks.text import paragraph_readability

QUESTION_CHECKS = ("answer_first", "short_sentences", "scannable", "concrete_fact")
SENTENCE_ID = re.compile(r"\bs\d+\b")
SUPPORT_OK = {"supported", "framing_ok"}

INSTRUCTIONS = {
    "support": "Cut each named sentence down to what its cited quote says, or delete it. "
               "Never add a fact, a condition or a hedge.",
    "coverage": "Make the first sentence of each named section answer its heading's question "
                "directly, with a cited fact. Never add a fact.",
    "readability": "Split the sentences of the named sections: under {max_words} words each, "
                   "one idea per sentence, no nested clauses. Keep every fact and its fact_ids.",
    "keyword_fit": "Work each missing keyword into its target in natural German, only in a "
                   "sentence a cited quote backs. Never add a claim for a keyword.",
    "answer_first": "Open the section with a fact sentence that answers its heading.",
    "short_sentences": "Split every sentence over {max_words} words.",
    "scannable": "Give the section {min_sentences} to {max_sentences} short sentences, using "
                 "only the facts it already has.",
    "concrete_fact": "Say at least one concrete fact of the section, with its fact_ids.",
    "cta_clarity": "Keep exactly one framing sentence that invites the reader to the next step.",
}
GATE_INSTRUCTION = ("Fix what the check names, in the named sentences or sections. Never add a "
                    "fact, a number or a claim to pass it.")


def _rubric(build_cfg: dict) -> dict:
    r = build_cfg.get("rubric") or {}
    return {"max_words": r.get("max_words", 12), "min_sentences": r.get("min_sentences", 2),
            "max_sentences": r.get("max_sentences", 5), "min_section": r.get("min_section", 75)}


def refinement(page: dict, build_cfg: dict) -> dict:
    """The coded refinement rubric. Question sections with sentences get the four question
    checks; next_step gets cta_clarity only. A question section without sentences is a gap (it
    is not scored, so it can't score full marks). Hero and FAQ are not scored."""
    rb = _rubric(build_cfg)
    questions = {s["key"] for s in build_cfg.get("sections") or [] if s.get("question")}
    out = {}
    for sec in page.get("sections") or []:
        sents = sec.get("sentences") or []
        if sec["key"] in questions and sents:
            failed = []
            if sents[0].get("type") != "fact":
                failed.append("answer_first")
            if any(len((s.get("text") or "").split()) > rb["max_words"] for s in sents):
                failed.append("short_sentences")
            if not rb["min_sentences"] <= len(sents) <= rb["max_sentences"]:
                failed.append("scannable")
            if not any(s.get("type") == "fact" for s in sents):
                failed.append("concrete_fact")
            out[sec["key"]] = {"score": round(100 * (4 - len(failed)) / 4),
                               "failed": [c for c in QUESTION_CHECKS if c in failed]}
        elif sec["key"] == (build_cfg.get("end_section") or "next_step"):
            # the closing section: one framing sentence (contact, 2026-12-04: or none, its
            # block comes from facts)
            clear = (len(sents) == 1 or (build_cfg.get("basics") and not sents)) and all(
                s.get("type") == "framing" for s in sents)
            out[sec["key"]] = {"score": 100 if clear else 0,
                               "failed": [] if clear else ["cta_clarity"]}
    scores = [v["score"] for v in out.values()]
    # nothing scored → no score (never a number that looks like a result)
    return {"score": round(sum(scores) / len(scores), 1) if scores else None, "sections": out}


def weak_sections(refined: dict, build_cfg: dict) -> list[str]:
    """Sections strictly below rubric.min_section."""
    limit = _rubric(build_cfg)["min_section"]
    return [k for k, v in refined["sections"].items() if v["score"] < limit]


def _where(issues: list[str], page: dict) -> list[str]:
    keys = [s["key"] for s in page.get("sections") or []]
    found: list[str] = []
    for text in issues:
        for sid in SENTENCE_ID.findall(text):
            if sid not in found:
                found.append(sid)
        for k in keys:
            if re.search(rf"\b{re.escape(k)}\b", text) and k not in found:
                found.append(k)
    return found


def _item(kind, name, cause, where, instruction, rules) -> dict:
    return {"kind": kind, "name": name, "cause": cause, "where": list(where),
            "instruction": instruction, "rules": list(rules)}


def _hardest_sections(page: dict, rules: dict, n: int = 3) -> list[str]:
    scored = []
    for sec in page.get("sections") or []:
        text = " ".join(s["text"] for s in sec.get("sentences") or [])
        paras = paragraph_readability(f"<p>{text}</p>", rules) if text else []
        if paras and paras[0]["score"] is not None:
            scored.append((paras[0]["score"], sec["key"]))
    return [k for _, k in sorted(scored)[:n]]


def diagnose(round_entry: dict, page: dict, build_cfg: dict, rules: dict,
             settings: dict) -> list[dict]:
    """One item per failing gate, per score part below full marks, and per weak section."""
    rb = _rubric(build_cfg)
    items = []
    gates = {g["name"]: g for g in round_entry.get("gates") or []}
    for name in round_entry.get("failed") or []:
        issues = (gates.get(name) or {}).get("issues") or []
        items.append(_item("gate", name, "; ".join(issues) or f"{name} failed",
                           _where(issues, page), GATE_INSTRUCTION, rules_for([name], build_cfg)))
    judge = round_entry.get("judge") or {}
    bad = [v for v in judge.get("sentences") or [] if v.get("verdict") not in SUPPORT_OK
           and SENTENCE_ID.fullmatch(str(v.get("id")))]
    if bad:
        items.append(_item("score", "support",
                           "; ".join(f"{v['id']}: {v.get('verdict')} ({v.get('reason')})"
                                     for v in bad),
                           [v["id"] for v in bad], INSTRUCTIONS["support"],
                           rules_for(["support"], build_cfg)))
    on_page = {sec["key"] for sec in page.get("sections") or []}
    weak_cov = [c for c in judge.get("coverage") or []
                if c.get("answer") != "yes" and c.get("section") in on_page]
    if weak_cov:
        items.append(_item("score", "coverage",
                           "; ".join(f"{c['section']}: {c.get('answer')} ({c.get('reason')})"
                                     for c in weak_cov),
                           [c["section"] for c in weak_cov], INSTRUCTIONS["coverage"],
                           rules_for(["coverage"], build_cfg)))
    target = (rules.get("readability") or {}).get("target_min")
    prose = (round_entry.get("readability") or {}).get("prose_score")
    if target is not None and prose is not None and prose < target:
        items.append(_item("score", "readability",
                           f"readability of our sentences {prose} < target {target}",
                           _hardest_sections(page, rules),
                           INSTRUCTIONS["readability"].format(**rb),
                           rules_for(["readability"], build_cfg)))
    kw = gates.get("keyword_fit")
    if kw and kw.get("status") == "fail":
        items.append(_item("score", "keyword_fit", "; ".join(kw.get("issues") or []),
                           _where(kw.get("issues") or [], page), INSTRUCTIONS["keyword_fit"],
                           rules_for(["keywords", "keyword_fit"], build_cfg)))
    refined = round_entry.get("refinement") or refinement(page, build_cfg)
    for key in weak_sections(refined, build_cfg):
        failed = refined["sections"][key]["failed"]
        items.append(_item("rubric", "refinement",
                           f"section {key} scores {refined['sections'][key]['score']} "
                           f"< {rb['min_section']}: {', '.join(failed)}",
                           [key], " ".join(INSTRUCTIONS[c].format(**rb) for c in failed),
                           rules_for(failed, build_cfg)))
    return items

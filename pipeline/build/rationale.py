"""'Why this page' rationale: why the pipeline built the page the way it did.

Spec: docs/superpowers/specs/2026-12-02-page-build-design.md, section '"Why this page" rationale'.
Reader: app/rationale.py. Template text only, no model: every row comes from logged data
(report.json incl. trace, page.json, facts, keyword map, decision log, config).

A missing input makes that part one row "not run: <what is missing>", never an invented reason.
Every number the builder computes itself (counts, points, lost points, question index) is listed
in `derived` with how it was computed; check_rationale() fails on any other number that is not
in the inputs.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline.checks.text import CheckResult

TLDR_MAX = 5
ROUTINE = ("pick", "accept", "merge")
SCORE_PARTS = ("support", "coverage", "readability", "glossary")
NO_LOG = "not run: no decision log"
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\d.])")   # "7pts" counts; "s1", "H1" don't


def _fmt(x) -> str:
    """1900 → "1900", 93.94 → "93.9" (never "1e+06")."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return str(x)
    x = round(float(x), 1)
    return str(int(x)) if x.is_integer() else f"{x:.1f}"


def _final_round(report: dict) -> dict | None:
    rounds = report.get("rounds") or []
    if not rounds:
        return None
    n = report.get("passed_round") or report.get("kept_round") or len(rounds)
    return rounds[n - 1] if 0 < n <= len(rounds) else rounds[-1]


def _used_ids(report: dict) -> list[str]:
    seen = []
    for item in report.get("trace") or []:
        for f in item.get("facts") or []:
            if f.get("fact_id") not in seen:
                seen.append(f.get("fact_id"))
    return seen


def _log_reason(decisions: list, did) -> str:
    if not decisions:
        return NO_LOG
    if not did:
        return "not run: the keyword has no decision_id"
    hit = [d for d in decisions if d.get("id") == did]
    if not hit:
        return f"not run: decision {did} is not in the decision log"
    return hit[-1].get("reason") or ""


def _headline(reason: str) -> str:
    """The first clause of a logged reason ('Picked as primary'), for the one-line TL;DR."""
    return re.split(r"[:.]", reason, maxsplit=1)[0].strip()


def _keyword_where(entry: dict) -> str:
    target, sec = entry.get("target"), entry.get("section")
    if target in ("head", "title", "h1") or sec == "head":
        return "head (title, H1, meta)"
    if target == "faq":
        return "faq (question heading)"
    return f"section {sec or target}"


def _gate(rnd: dict | None, name: str) -> dict | None:
    return next((g for g in (rnd or {}).get("gates") or [] if g.get("name") == name), None)


def _on_page(keyword: str, gate: dict | None, skipped: dict) -> str:
    if keyword.lower() in skipped:
        return f"skipped: {skipped[keyword.lower()]}"
    if gate is None or gate.get("status") == "not_run":
        return "not run: no keyword_fit result"
    if any(f"'{keyword}' missing" in i for i in gate.get("issues") or []):
        return "missing"
    return "found"


def _keywords(report, keyword_map, decisions, rnd) -> list:
    if not isinstance(keyword_map, dict) or not keyword_map.get("keywords"):
        return ["not run: no keyword file (data/keywords/<slug>.json): no keyword was planned"]
    gate = _gate(rnd, "keyword_fit")
    skipped = {s["keyword"].lower(): s.get("reason") or "no fact"
               for s in report.get("keywords_skipped") or []}
    rows = []
    for k in keyword_map["keywords"]:
        vol = k.get("volume")
        rows.append({"keyword": k.get("keyword"), "where": _keyword_where(k),
                     "volume": vol if isinstance(vol, (int, float)) else "no volume data",
                     "reason": _log_reason(decisions, k.get("decision_id")),
                     "intent": k.get("search_intent"), "priority": k.get("priority"),
                     "on_page": _on_page(k.get("keyword") or "", gate, skipped)})
    for d in decisions or []:
        if d.get("step") == "seo" and d.get("action") == "drop":
            rows.append({"keyword": d.get("subject"), "where": "dropped", "volume": "—",
                         "reason": d.get("reason") or "", "intent": "—", "priority": "—",
                         "on_page": "not planned"})
    return rows


def _chosen(key, sec, ids, question, report, fact_doc, keyword_map, build_cfg) -> dict:
    """What was chosen for one section and why: the facts it says (with their quotes), the
    keywords that ended up in it, the guideline rows that shaped it, and why its heading."""
    from pipeline.build.guidelines import rules_for
    from pipeline.build.keyword_match import matches
    facts = {f.get("id"): f for f in (fact_doc or {}).get("facts") or []}
    text = " ".join([sec.get("heading") or ""]
                    + [s.get("text") or "" for s in sec.get("sentences") or []])
    kws = [k.get("keyword") for k in (keyword_map or {}).get("keywords") or []
           if k.get("keyword") and (k.get("section") == key or k.get("target") == key)
           and matches(k["keyword"], text)]
    kind = "question" if question else key
    keys = (build_cfg.get("rationale_guidelines") or {}).get(kind) or []
    heading = next((h for h in report.get("headings") or [] if h.get("section") == key), {})
    return {"facts": [{"id": i, "field": facts[i].get("field"), "quote": facts[i].get("quote")}
                      for i in ids if i in facts],
            "keywords": kws,
            "guidelines": rules_for(keys, build_cfg),
            "heading_why": heading.get("why")}


def _sections(report, page, build_cfg, derived, fact_doc=None, keyword_map=None) -> list:
    if not page:
        return [f"not run: no page was built ({report.get('reason') or 'no page.json'})"]
    cfg = {s["key"]: s for s in build_cfg.get("sections") or []}
    order = [s["key"] for s in build_cfg.get("sections") or [] if s.get("question")]
    rows = []
    head = report.get("h1") or {}
    rows.append({"section": "h1", "heading": page.get("h1"),
                 "why": head.get("why") or "not run: the report has no H1 decision",
                 "question": None, "fact_ids": list(page.get("h1_fact_ids") or [])})
    for sec in page.get("sections") or []:
        key = sec["key"]
        ids = []
        for s in sec.get("sentences") or []:
            ids += [i for i in s.get("fact_ids") or [] if i not in ids]
        for item in sec.get("faq") or []:
            for s in item.get("sentences") or []:
                ids += [i for i in s.get("fact_ids") or [] if i not in ids]
        ids += [t["fact_id"] for t in sec.get("table") or [] if t.get("fact_id") not in ids]
        question = sec.get("heading") if cfg.get(key, {}).get("question") else None
        if key == "hero":
            why = "opens the page: what you study, the degree and the study models"
        elif question:
            i = order.index(key) + 1
            derived.append({"value": i, "what": f"index of section {key} in the question "
                                                f"sections of config/build.yaml"})
            why = f"answers deciding question #{i} in config order"
        elif key == "faq":
            fp = report.get("faq_plan") or {}
            picks = "; ".join(f"'{p['question']}': {p.get('why', '')}" for p in fp.get("picked") or [])
            why = ("questions people ask (data/questions), each answered only from its matched "
                   f"facts. Picked: {picks}" if picks else
                   "questions come from the keyword map (target faq), answered from facts"
                   + (f"; {fp['note']}" if fp.get("note") else ""))
        elif key == ((build_cfg or {}).get("end_section") or "next_step"):
            why = f"holds the one primary CTA: {(page.get('cta') or {}).get('label', 'none')}"
        else:
            why = "section listed in config/build.yaml"
        rows.append({"section": key, "heading": sec.get("heading"), "why": why,
                     "question": question, "fact_ids": ids,
                     "chosen": _chosen(key, sec, ids, question, report, fact_doc, keyword_map,
                                       build_cfg)})
        if key == "hero" and page.get("fact_box"):
            rows.append({"section": "fact_box", "heading": build_cfg.get("fact_box", {}).get(
                "heading"), "why": "built by code from verified facts, no model",
                "question": None, "fact_ids": [b["fact_id"] for b in page["fact_box"]]})
    return rows


def _facts(report, fact_doc, decisions, build_cfg) -> list:
    allowed = set(build_cfg.get("allowed_statuses") or [])
    used = set(_used_ids(report))
    rows = []
    for f in (fact_doc or {}).get("facts") or []:
        st = f.get("status")
        row = {"field": f.get("field"), "value": f.get("value"), "source": f.get("source_id"),
               "status": st, "used": f.get("id") in used}
        if row["used"]:
            row["note"] = "used on the page"
        elif st in allowed:
            row["note"] = "usable, not used by the writer"
        elif not decisions:
            row["note"] = f"{st}: {NO_LOG}"
        else:
            hit = [d for d in decisions if d.get("subject") == f.get("id")]
            row["note"] = f"{st}: " + (hit[-1].get("reason") if hit else
                                       "not run: no decision for this fact in the log")
        rows.append(row)
    accepted = {a["field"] for a in report.get("accepted_gaps") or []}
    for g in report.get("gaps") or []:
        note = f"{g.get('reason')} (section {g.get('section')})"
        if g.get("field") in accepted:
            note += "; gap accepted by the user"
        rows.append({"field": g.get("field"), "value": "gap", "source": "—", "status": "gap",
                     "used": False, "note": note})
    return rows or ["not run: no facts in data/facts/<slug>.json"]


def _decisions(slug, report, decisions, derived) -> list:
    rows: list = []
    if not decisions:
        rows.append(f"{NO_LOG} (data/decisions/{slug}.jsonl)")
    else:
        counts = {a: 0 for a in ROUTINE}
        for d in decisions:
            if d.get("action") in ROUTINE:
                counts[d["action"]] += 1
            else:
                rows.append({"subject": d.get("subject"), "action": d.get("action"),
                             "reason": d.get("reason"), "step": d.get("step")})
        for action, n in counts.items():
            if n:
                derived.append({"value": n, "what": f"count of routine '{action}' decisions "
                                                    f"in the decision log"})
                rows.append({"subject": f"routine {action} decisions", "action": action,
                             "reason": f"{n} routine {action} decisions, not listed one by one",
                             "step": "summary"})
    for f in report.get("prefixes") or []:      # coded pre-fixes before the judge (2026-12-04)
        rows.append({"subject": f.get("id"), "action": f"pre-fix {f.get('rule')}",
                     "reason": f"„{f.get('before')}“ → „{f.get('after')}“ (round {f.get('round')})",
                     "step": "build"})
    for t in report.get("term_research") or []:   # glossary lookups during the build (2026-12-04)
        rows.append({"subject": t.get("term"), "action": f"term research: {t.get('result')}",
                     "reason": f"{t.get('why') or ''} (round {t.get('round')})", "step": "build"})
    for a in report.get("accepted_gaps") or []:
        rows.append({"subject": a["field"], "action": "gap accepted",
                     "reason": a.get("reason") or "", "step": "facts"})
    dec = report.get("decision") or {}
    rows.append({"subject": f"page {slug}", "action": dec.get("status") or report.get("status"),
                 "reason": dec.get("reason") or report.get("reason") or "", "step": "build"})
    return rows


def _checks(report, rnd, build_cfg, settings, derived) -> list:
    if rnd is None:
        return [f"not run: no check round ran ({report.get('reason') or 'no rounds'})"]
    rows = []
    for g in rnd.get("gates") or []:
        why = g.get("checked") if g.get("status") == "pass" else "; ".join(g.get("issues") or [])
        rows.append({"name": g.get("name"), "status": g.get("status"), "why": why or ""})
    sc = rnd.get("score") or {}
    weights = build_cfg.get("quality_weights") or {}
    not_run = set(sc.get("not_run") or [])
    for part in SCORE_PARTS:
        v, w = (sc.get("parts") or {}).get(part), weights.get(part)
        if v is None or w is None:
            rows.append({"name": f"score:{part}", "status": "not_run",
                         "why": "not run: no value or weight"})
            continue
        pts, lost = round(100 * v * w, 1), round(100 * w - 100 * v * w, 1)
        derived.append({"value": pts, "what": f"{part} points = 100 × {v} × {w}"})
        derived.append({"value": lost, "what": f"{part} points lost = 100 × {w} − {pts}"})
        rows.append({"name": f"score:{part}",
                     "status": "not_run" if part in not_run else "scored",
                     "why": f"{v} × {w} = {_fmt(pts)} points, lost {_fmt(lost)}"
                            + (" (input missing: not run)" if part in not_run else "")})
    wq, ws = (settings.get("weights") or {}).get("quality"), (settings.get("weights") or {}).get("seo")
    rows.append({"name": "score:total", "status": "scored",
                 "why": f"{_fmt(wq)} × quality {_fmt(sc.get('quality'))} + {_fmt(ws)} × SEO "
                        f"{_fmt(sc.get('seo'))} = {_fmt(sc.get('total'))} "
                        f"(target {_fmt(settings.get('target_score'))})"})
    return rows


def _tldr(report, page, keyword_map, decisions, build_cfg, settings, rnd, derived) -> list:
    lines = []
    kws = (keyword_map or {}).get("keywords") if isinstance(keyword_map, dict) else None
    main = next((k for k in kws or [] if k.get("priority") == "primary"), None)
    if not kws:
        lines.append("Main keyword: not run: no keyword file.")
    elif main is None:
        lines.append("Main keyword: not run: no primary keyword in the keyword map.")
    else:
        vol = main.get("volume")
        vol_text = (f"{_fmt(vol)} searches per month" if isinstance(vol, (int, float))
                    else "no volume data")
        reason = _log_reason(decisions, main.get("decision_id"))
        why = reason if reason.startswith("not run") else _headline(reason)
        lines.append(f"Main keyword \"{main.get('keyword')}\" ({vol_text}): {why}.")
    if page:
        qs = {s["key"] for s in build_cfg.get("sections") or [] if s.get("question")}
        first = next((s for s in page.get("sections") or [] if s["key"] in qs), None)
        lines.append(f"First deciding question: \"{first['heading']}\"." if first else
                     "First deciding question: none on the page.")
    else:
        lines.append("First deciding question: not run: no page was built.")
    used, gaps = len(_used_ids(report)), len(report.get("gaps") or [])
    derived.append({"value": used, "what": "facts used = distinct fact ids in report trace"})
    derived.append({"value": gaps, "what": "gaps = entries in report gaps"})
    lines.append(f"Facts: {used} used, {report.get('usable_facts', 0)} usable, {gaps} gaps.")
    status = report.get("status") or (report.get("decision") or {}).get("status")
    if rnd is None:
        lines.append(f"Score: not run: no round ran. Status {status}.")
    else:
        sc = rnd.get("score") or {}
        lines.append(f"Score {_fmt(sc.get('total'))} (quality {_fmt(sc.get('quality'))}, "
                     f"SEO {_fmt(sc.get('seo'))}, target {_fmt(settings.get('target_score'))}): "
                     f"{status}.")
    reason = report.get("reason") if status == "exception" else None
    lines.append(f"Open exception: {reason or (report.get('decision') or {}).get('reason')}"
                 if status == "exception" else "Open exception: none.")
    return lines[:TLDR_MAX]


def build_rationale(slug, report, page, fact_doc, keyword_map, decisions, build_cfg,
                    settings) -> dict:
    """The Workbench 'Why this page' data. Does not change its inputs."""
    report, decisions = report or {}, list(decisions or [])
    rnd = _final_round(report)
    derived: list = []
    tldr = _tldr(report, page, keyword_map, decisions, build_cfg, settings, rnd, derived)
    return {"slug": slug, "tldr": tldr,
            "keywords": _keywords(report, keyword_map, decisions, rnd),
            "sections": _sections(report, page, build_cfg, derived, fact_doc, keyword_map),
            "facts": _facts(report, fact_doc, decisions, build_cfg),
            "decisions": _decisions(slug, report, decisions, derived),
            "checks": _checks(report, rnd, build_cfg, settings, derived),
            "feedback": _feedback(report),
            "derived": derived}


def _feedback(report: dict) -> list[dict]:
    """The user's feedback behind the changes (Improve with the agent, the user 2026-12-04):
    per wish, the change the writer or reviser reported for it, as logged in report.json."""
    return [{"feedback": str(w.get("text") or ""), "section": str(w.get("section") or ""),
             "change": str(w.get("change") or "") or
             "no change reported for it by the writer or reviser"}
            for w in report.get("user_feedback") or [] if isinstance(w, dict)]


def _numbers(text: str) -> set[float]:
    return {float(n) for n in NUMBER.findall(text)}


def check_rationale(rationale: dict, inputs_text: str) -> CheckResult:
    """Guards: no number from nowhere, no picked keyword without a reason, TL;DR ≤ 5 lines.

    Known limit (logged in the spec): a number passes when it occurs anywhere in the inputs
    or as a `value` in `derived`, so a wrong count that happens to equal some other input
    number is not caught here. The exact counts are pinned by tests/test_build_rationale.py."""
    issues = []
    tldr = rationale.get("tldr") or []
    if len(tldr) > TLDR_MAX:
        issues.append(f"tldr has {len(tldr)} lines (max {TLDR_MAX})")
    for row in rationale.get("keywords") or []:
        if isinstance(row, dict) and row.get("where") != "dropped" \
                and not str(row.get("reason") or "").strip():
            issues.append(f"picked keyword '{row.get('keyword')}' has an empty reason")
    body = {k: v for k, v in rationale.items() if k != "derived"}
    body["checks"] = [c for c in body.get("checks") or []
                      if not (isinstance(c, dict) and c.get("name") == "rationale")]
    # guideline rows are quoted word for word from the rule docs (guidelines.rules_for), not
    # numbers the builder made: they are not scanned
    body["sections"] = [{**r, "chosen": {**r["chosen"], "guidelines": []}}
                        if isinstance(r, dict) and isinstance(r.get("chosen"), dict) else r
                        for r in body.get("sections") or []]
    text = json.dumps(body, ensure_ascii=False, default=str)
    derived = {float(d["value"]) for d in rationale.get("derived") or []
               if isinstance(d, dict) and isinstance(d.get("value"), (int, float))}
    known = _numbers(inputs_text) | derived            # only derived values, never its text
    found = NUMBER.findall(text)
    invented = sorted({n for n in found if float(n) not in known}, key=float)
    issues += [f"number {n} is in no input and not in derived" for n in invented]
    checked = (f"{len(found)} numbers, {len(tldr)} TL;DR lines" if found else
               f"no numbers to check, {len(tldr)} TL;DR lines")
    return CheckResult("rationale", "gate", not issues, None, issues,
                       input="rationale + its input files", checked=checked)


def _md_cell(v) -> str:
    v = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    return v.replace("|", "\\|").replace("\n", " ")


def _markdown(r: dict) -> str:
    out = [f"# Why this page: {r.get('slug', '')}", "", "## TL;DR", ""]
    out += [f"- {line}" for line in r.get("tldr") or []]
    for part in ("keywords", "sections", "facts", "decisions", "checks", "feedback", "derived"):
        out += ["", f"## {part.capitalize()}", ""]
        rows = r.get(part) or []
        dict_rows = [x for x in rows if isinstance(x, dict)]
        out += [f"- {x}" for x in rows if not isinstance(x, dict)]
        if dict_rows:
            cols = list(dict.fromkeys(k for x in dict_rows for k in x))
            out += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
            out += ["| " + " | ".join(_md_cell(x.get(c, "")) for c in cols) + " |"
                    for x in dict_rows]
    return "\n".join(out) + "\n"


def write_rationale(out_dir, rationale: dict) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rationale.json").write_text(json.dumps(rationale, ensure_ascii=False, indent=2,
                                                   default=str), encoding="utf-8")
    (out / "rationale.md").write_text(_markdown(rationale), encoding="utf-8")

"""Facts decide themselves (Stefan, 2026-12-02): the pipeline accepts, trims, rejects or
records a gap for every fact, with a plain-words reason and its evidence in the decision log
(docs/decision_log.md). Only top-fact gaps and unresolved conflicts go to the user.

The checks here are the same ones the workbench shows as proof (app/review.py imports them).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline.source_evals import sources_config   # + eval-approved hosts

from pipeline.facts import (_match_norm, apply_valid_until, load_rules, model_page_model,
                            visible_text)

STOP = {"und", "oder", "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "mit",
        "für", "von", "bei", "nach", "auch", "nur", "ist", "sind", "wird", "werden", "als",
        "auf", "aus", "zum", "zur", "im", "in", "an", "am", "je", "pro", "bis", "ab", "mind",
        # common paraphrase words that add no information
        "möglich", "plus", "alternativ", "zusätzlich", "jeweils", "sowie", "bzw"}


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-zÄÖÜäöüß]{4,}", text or "") if w.lower() not in STOP]


# "Deinen Master", "zum Masterstudium": the fact is about a Master programme. "Bachelor oder
# Master", "Mastercard", "nach dem Bachelor den Master" are not.
MASTER = re.compile(r"\b(Deinen|Dein|einen|zum|ins|im|für den)\s+Master(studium|studiengang|"
                    r"programm)?\b")
NEGATION = re.compile(r"\b(kein|keine|keinen|keiner|nicht|ohne)\b", re.I)
# on the page, "no" is also said as "verzichtet auf", "entfällt", "frei von"
PAGE_NEGATION = re.compile(r"\b(kein\w*|nicht|ohne|verzicht\w*|entf[äa]llt|frei von)\b", re.I)


def warning_codes(fact: dict, degree: str, context: str | None = None) -> list[tuple]:
    """(code, message) pairs: 'extra' (value says more than the quote), 'negation', 'master'.
    context = page text around the quote. It counts only for low-risk fields; high-risk
    values must be covered by the quote itself."""
    out = []
    quote = fact.get("quote") or ""
    # high-risk values and outside-world claims must be covered by the quote itself
    strict = fact.get("risk") == "high" or fact.get("authority") == "external"
    known = quote if strict else f"{quote} {context or ''}"
    extra = [w for w in _words(fact.get("value")) if w.lower()[:5] not in known.lower()]
    if extra:
        out.append(("extra", "The value says more than the quote: "
                    + ", ".join(dict.fromkeys(extra))))
    if NEGATION.search(fact.get("value") or "") and not PAGE_NEGATION.search(known):
        out.append(("negation", "The value says no/not, but the page text does not."))
    from pipeline.facts import degree_level
    is_bachelor = degree_level(degree) == "bachelor"
    if is_bachelor and MASTER.search(f"{fact.get('value', '')} {quote}"):
        out.append(("master", "Mentions a Master programme, but this page is a Bachelor."))
    return out


def value_warnings(fact: dict, degree: str, context: str | None = None) -> list[str]:
    """The warning messages only (shown on cards and in proof)."""
    return [msg for _code, msg in warning_codes(fact, degree, context)]


def quote_context(quote: str, source_id: str, sources_dir: Path, width: int = 160):
    """(before, quote, after) from the page's visible text, or None if not found."""
    text = visible_text(source_id, sources_dir)
    if not text:
        return None
    page, q = _match_norm(text), _match_norm(quote)
    m = re.search(rf"(?<!\w){re.escape(q)}(?!\w)", page)
    if not m:
        return None
    return page[max(0, m.start() - width):m.start()], m.group(0), page[m.end():m.end() + width]


# ---------- proof + recommendation (Stefan, 2026-12-02: trust through proof, minimum review) --

def _meta(source_id: str, sources_dir: Path) -> dict:
    p = Path(sources_dir) / str(source_id) / "meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def proof(fact: dict, sources_dir: Path) -> list[dict]:
    """The coded checks behind a fact, re-run now against the saved page: check, passed, detail."""
    from pipeline.facts import MODEL_NAMES, numbers_missing
    meta = _meta(fact.get("source_id"), sources_dir)
    from pipeline.facts import load_fields as _lf
    shaped = next((f for f in _lf() if f["key"] == fact.get("field") and f.get("value_shape")),
                  None)
    if shaped is not None:                  # structured basics value: its own gates
        import yaml
        from pipeline.facts import ROOT, _source_dir, structured_problems
        cfg = sources_config()
        bad = structured_problems(shaped, fact.get("value"), fact.get("quote", ""),
                                  _source_dir(fact.get("source_id"), sources_dir), meta, cfg,
                                  fact.get("exception"), programme=fact.get("programme"))
        return [{"check": "structured", "passed": not bad,
                 "detail": "; ".join(bad) or "shape, quote on the page, every value word in "
                 "the quote, who may prove it: all pass"}]
    url = meta.get("url", "?")
    found = quote_context(fact.get("quote", ""), fact.get("source_id"), sources_dir) is not None
    missing = numbers_missing(fact.get("value", ""), fact.get("quote", ""))
    model = fact.get("model")
    from pipeline.facts import load_fields, scope_problems
    field = next((f for f in load_fields() if f["key"] == fact.get("field")), None)
    scope_bad = scope_problems(field, meta, fact.get("programme")) if field else \
        [f"unknown field {fact.get('field')!r}"]
    kind = "the programme's own page" if meta.get("programme") else (
        "an IU-wide page" if meta.get("role") == "iu_wide" else
        "an independent official page" if meta.get("role") == "independent" else "an outside page")
    # authority rule (Stefan, 2026-12-02): IU proves only its own offer
    import yaml
    from pipeline.facts import (ROOT, authority_problems, external_claim_problems,
                                marketing_problems, model_claim_problems, price_problems,
                                institution_problems, time_limit_problems)
    sources_cfg = sources_config()
    authority_bad = (authority_problems(field, url, sources_cfg) if url != "?" else
                     ["source page not found"]) if field else []
    authority_bad += external_claim_problems(field, fact.get("value", "")) if field else []
    marketing_bad = marketing_problems(fact.get("value", ""), fact.get("quote", ""))
    claim_bad = model_claim_problems(fact.get("value", ""), model, fact.get("quote", ""),
                                     meta.get("model") or model_page_model(meta))
    promo_bad = price_problems(field, fact.get("value", ""), fact.get("quote", ""),
                               fact.get("source_id"), sources_dir) if field else []
    if field and field["key"] == "price" and not model:
        promo_bad.append("price: a price needs its study model")
    time_bad = time_limit_problems(fact.get("value", ""), fact.get("quote", "")) \
        if field and field.get("authority") == "external" else []
    inst_bad = institution_problems(field, fact.get("quote", ""), fact.get("value", "")) \
        if field else []
    return [
        {"check": "quote on page", "passed": found,
         "detail": f"found word for word on {url}" if found else f"not found on {url} any more"},
        {"check": "allowed source", "passed": not authority_bad,
         "detail": ("IU's own page, for IU's own offer" if field and field.get("authority") != "external"
                    else "independent official source listed for this field")
         if not authority_bad else authority_bad[0]},
        {"check": "no marketing", "passed": not marketing_bad,
         "detail": "plain wording" if not marketing_bad else marketing_bad[0]},
        {"check": "names the university", "passed": not inst_bad,
         "detail": "names IU, or not about the institution" if not inst_bad else inst_bad[0]},
        {"check": "still valid", "passed": not time_bad,
         "detail": "no time limit, or still running" if not time_bad else time_bad[0]},
        {"check": "no promo price", "passed": not promo_bad,
         "detail": "regular price (or not a price)" if not promo_bad else promo_bad[0]},
        {"check": "model named in quote", "passed": not claim_bad,
         "detail": "the quote or the page shows the study model" if not claim_bad
         else claim_bad[0]},
        {"check": "right page kind", "passed": not scope_bad,
         "detail": f"from {kind}: " + ("allowed for this field" if not scope_bad
                                       else scope_bad[0])},
        {"check": "numbers match", "passed": not missing,
         "detail": "every number in the value is in the quote" if not missing
         else "missing in quote: " + ", ".join(missing)},
        {"check": "study model", "passed": model is None or model in MODEL_NAMES,
         "detail": f"'{model}' is on the fixed list" if model else "applies to all study models"},
    ]


def _context(f: dict, sources_dir: Path) -> str:
    ctx = quote_context(f.get("quote", ""), f.get("source_id"), sources_dir, width=300)
    return " ".join(ctx) if ctx else ""



# ---------- the decision step ----------

def _rules() -> dict:
    """config/fact_fields.yaml rules (one loader: pipeline.facts.load_rules; kept as a name so
    tests can switch single rules off)."""
    return load_rules()


KIND_RANK = {k: i for i, k in enumerate(_rules().get("conflict_page_order",
                                                    ["programme", "iu", "external"]))}
ACCEPTED = {"auto_accepted", "approved"}
HARD = {"master", "negation"}


def _kind(f: dict, sources_dir: Path) -> str:
    from pipeline.facts import page_kind
    return page_kind(_meta(f.get("source_id"), sources_dir))


def _evidence(f: dict, checks: list[dict], sources_dir: Path) -> dict:
    by = {c["check"]: c for c in checks}
    return {"field": f.get("field"), "model": f.get("model"), "value": f.get("value"),
            "quote": f.get("quote"), "source_id": f.get("source_id"), "tier": f.get("tier"),
            "page_kind": _kind(f, sources_dir),
            "quote_found": by["quote on page"]["passed"],
            "numbers_match": by["numbers match"]["passed"],
            "scope_ok": by["right page kind"]["passed"]}


def closeness(f: dict) -> float:
    """Share of the value's words and numbers that stand in its quote (1.0 = all)."""
    tokens = re.findall(r"[\wÄÖÜäöüß]+", (f.get("value") or "").lower())
    tokens = [t for t in tokens if len(t) > 1 or t.isdigit()]
    if not tokens:
        return 0.0
    quote = set(re.findall(r"[\wÄÖÜäöüß]+", (f.get("quote") or "").lower()))
    return round(sum(t in quote for t in tokens) / len(tokens), 3)


def _dec(subject, action, reason, evidence, kind=None) -> dict:
    d = {"step": "facts", "subject": subject, "action": action, "reason": reason,
         "evidence": evidence}
    if kind:
        d["exception_kind"] = kind
    return d


def _trim_blocked(f: dict, sources_dir: Path) -> list[str]:
    """What the gates say about the quote used as the value (the 'trim' outcome)."""
    from pipeline.facts import load_fields, value_problems
    field = next((x for x in load_fields() if x["key"] == f.get("field")), None)
    meta = _meta(f.get("source_id"), sources_dir)
    return value_problems(field, f.get("quote", ""), f.get("quote", ""), f.get("model"),
                          f.get("source_id"), sources_dir, meta.get("model") or model_page_model(meta)) \
        + apply_valid_until({**f, "value": f.get("quote", "")})   # trimmed value already over


def _day(f: dict, sources_dir: Path) -> str:
    return (f.get("fetched_at") or _meta(f.get("source_id"), sources_dir).get("fetched_at")
            or "")


def _settle(group: list[dict], c: dict, sources_dir: Path):
    """Apply config conflict_rules in order until the remaining facts agree.
    -> (facts left, [(lost fact, reason)], [(fact set aside, model)])."""
    from pipeline.facts import detect_conflicts
    left, lost, yielded = list(group), [], []
    tier_rank = {int(t): i for i, t in enumerate(_rules().get("conflict_tier_order") or [1, 2, 3])}

    def keep(best: list[dict], rule: str, why) -> None:
        nonlocal left
        if not best or len(best) == len(left):
            return
        for f in left:
            if f not in best:
                lost.append((f, f"Lost a conflict by rule {rule}: {why(f, best[0])}"))
        left = best

    for rule in _rules().get("conflict_rules") or []:
        if not detect_conflicts(left):
            break
        if rule == "same_page_newer":
            newest = {}
            for f in left:
                u = f.get("url") or f.get("source_id")
                newest[u] = max(newest.get(u, ""), _day(f, sources_dir))
            keep([f for f in left if _day(f, sources_dir) == newest[f.get("url") or f.get("source_id")]],
                 rule, lambda f, w: f"a newer snapshot of the same page ({_day(w, sources_dir)[:10]}) "
                                    f"says {w['value']!r}; this one is from {_day(f, sources_dir)[:10]}.")
        elif rule == "model_specific":
            specific = [f for f in left if f.get("model")]
            if specific and len(specific) < len(left):
                for f in left:
                    if not f.get("model"):
                        yielded.append((f, c.get("model")))
                left = specific
        elif rule == "page_order":
            rank = {f["id"]: KIND_RANK.get(_kind(f, sources_dir), 9) for f in left}
            best = min(rank.values())
            keep([f for f in left if rank[f["id"]] == best], rule,
                 lambda f, w: f"{w['value']!r} comes from a stronger source "
                              f"({_kind(w, sources_dir)} page beats {_kind(f, sources_dir)} page).")
        elif rule == "tier_order":
            def tier(f):
                try:
                    return int(f.get("tier"))
                except (TypeError, ValueError):
                    return None
            if any(tier(f) not in tier_rank for f in left):
                continue                  # an unknown tier can't be ranked: no guess
            rank = {f["id"]: tier_rank[tier(f)] for f in left}
            best = min(rank.values())
            keep([f for f in left if rank[f["id"]] == best], rule,
                 lambda f, w: f"{w['value']!r} comes from tier {w.get('tier')}, this one from "
                              f"tier {f.get('tier')} (config conflict_tier_order).")
        elif rule == "newer_date":
            days = {f["id"]: _day(f, sources_dir)[:10] for f in left}
            if not all(days.values()):
                continue                  # a fact without a date: can't tell which is newer
            best = max(days.values())
            keep([f for f in left if days[f["id"]] == best], rule,
                 lambda f, w: f"{w['value']!r} was read on {days[w['id']]}, this one on "
                              f"{days[f['id']]} (the newer page wins).")
    return left, lost, yielded


def _user_fact(f: dict) -> bool:
    return bool(f.get("decided_by")) and f.get("status") in ACCEPTED


def _decide_structured(f: dict, field: dict, sources_dir: Path, decisions: dict) -> None:
    """A structured basics fact (career roles, locations, contact, brochure, rating, award):
    its gates (shape, quote on the page, every value word in the quote, authority or the named
    exception) are re-run on the saved page; pass -> accepted with the reason, else rejected."""
    import yaml
    from pipeline.facts import ROOT, _source_dir, load_exceptions, structured_problems
    d = _source_dir(f.get("source_id"), sources_dir)
    meta = _meta(f.get("source_id"), sources_dir)
    cfg = sources_config()
    problems = structured_problems(field, f.get("value"), f.get("quote", ""), d, meta, cfg,
                                   f.get("exception"), programme=f.get("programme"))
    ev = {"quote": f.get("quote"), "url": meta.get("url"), "value": f.get("value"),
          **({"exception": f["exception"]} if f.get("exception") else {})}
    if problems:
        f["status"] = "rejected"
        decisions[f["id"]] = _dec(f["id"], "reject", "Rejected: " + "; ".join(problems), ev)
        return
    f["status"] = "auto_accepted"
    exc = load_exceptions().get(f.get("exception") or "")
    reason = (f"Accepted by the named exception {f['exception']}: {exc['reason']}. The value is "
              "shown as the page shows it; quote word for word on the page." if exc else
              "All checks pass: value in its quote, quote word for word on IU's own page, "
              "valid shape.")
    decisions[f["id"]] = _dec(f["id"], "accept", reason, ev)


def auto_decide(doc: dict, fields: list[dict], sources_dir: Path, degree: str,
                top_facts: list[str]) -> tuple[dict, list[dict]]:
    """Decide every undecided fact. Returns (doc with new statuses, decisions to log).

    1. Each fact: a failing check or a Master/negation warning -> reject; a value that says
       more than its quote -> trimmed to the quote; otherwise accepted.
    2. Conflicts (recomputed after step 1, incl. the user's own facts): a fact the user
       approved always wins; else the page-kind order in config (independent > programme >
       IU-wide); no single
       winner -> held as 'conflict', exception 'unresolved_conflict'. Each fact gets ONE
       outcome across all its groups: held beats lost beats won.
    3. Same meaning (same numbers, months and yes/no): keep the user's fact or the version
       closest to its quote; the others are merged into it.
    4. Fields without an accepted fact are gaps; a top-fact gap is an exception (unless an
       unresolved conflict already asks the user about it).
    The user's own decisions (decided_by) are never changed.
    """
    from pipeline.facts import detect_conflicts, find_variants
    facts = doc.get("facts", [])
    decisions: dict[str, dict] = {}
    mine = {f["id"]: f for f in facts if not f.get("decided_by")}
    shapes = {fl["key"]: fl for fl in fields if fl.get("value_shape")}
    for f in mine.values():
        if f["field"] in shapes:            # structured basics value (the user 2026-12-04)
            _decide_structured(f, shapes[f["field"]], sources_dir, decisions)
            continue
        ctx = _context(f, sources_dir)
        checks = proof(f, sources_dir)
        ev = _evidence(f, checks, sources_dir)
        failed = [c["detail"] for c in checks if not c["passed"]]
        warns = warning_codes(f, degree, ctx)
        hard = [msg for code, msg in warns if code in HARD]
        if failed or hard:
            f["status"] = "rejected"
            decisions[f["id"]] = _dec(f["id"], "reject", "Rejected: " + "; ".join(failed + hard),
                                      ev)
        elif warns and _trim_blocked(f, sources_dir):
            # value = quote would put something on the page the gates forbid
            f["status"] = "rejected"
            decisions[f["id"]] = _dec(f["id"], "reject", "Rejected: " + warns[0][1] + "; the "
                                      "quote itself fails a check (" + _trim_blocked(f, sources_dir)[0]
                                      + "), so the value cannot be trimmed to it.", ev)
        elif warns:
            original = f["value"]
            f["value"], f["status"] = f["quote"], "auto_accepted"
            apply_valid_until(f)                  # the date follows the trimmed value
            ev.update(original_value=original, value=f["value"])
            decisions[f["id"]] = _dec(f["id"], "trim", warns[0][1] + ". Value set to the exact "
                                      "quote, so it says nothing the page doesn't.", ev)
        else:
            f["status"] = "auto_accepted"
            role = _meta(f.get("source_id"), sources_dir).get("provided_by") \
                if _meta(f.get("source_id"), sources_dir).get("role") == "brief" else None
            why = (f"Brief fact: stated by {role} in the Workbench (programme brief); its "
                   "sentence is quoted word for word, numbers match, known study model."
                   if role else "All checks pass: quote word for word on an allowed page, "
                   "numbers match, known study model.")
            decisions[f["id"]] = _dec(f["id"], "accept", why, ev)

    # 2. conflicts, recomputed on what is live now (trimmed values, the user's facts)
    live = [f for f in facts if f.get("status") in ACCEPTED]
    for f in live:
        f.pop("superseded_for", None)             # recomputed on every run
    outcome: dict[str, set] = {}
    note: dict[str, str] = {}
    held_groups = []
    for c in detect_conflicts(live):
        group = [f for f in live if f["id"] in c["fact_ids"]]
        users = [f for f in group if _user_fact(f)]
        if users:
            for f in group:
                if f["id"] in mine:
                    outcome.setdefault(f["id"], set()).add("lost")
                    note[f["id"]] = (f"Contradicts {users[0]['value']!r}, which the user "
                                     "approved.")
            continue
        pref = (load_rules().get("conflict_preferences") or {}).get(c["field"])
        liked = [f for f in group if pref and re.search(pref["prefer"], f.get("value") or "",
                                                        re.IGNORECASE)]
        if liked and len(liked) < len(group):        # the user's one-time rule settles it
            for f in group:
                if f in liked:
                    outcome.setdefault(f["id"], set()).add("won")
                else:
                    outcome.setdefault(f["id"], set()).add("lost")
                    note[f["id"]] = (f"Lost a conflict by rule: {pref['decided']} "
                                     f"(kept {liked[0]['value']!r}).")
            continue
        # E3 (the user approved "All core evals" 2026-12-04): settle by the rules in
        # config conflict_rules, in order; only what no rule settles reaches the user
        left, lost, yielded = _settle(group, c, sources_dir)
        for f, why in lost:
            outcome.setdefault(f["id"], set()).add("lost")
            note[f["id"]] = why
        for f, model in yielded:
            if model and model not in f.setdefault("superseded_for", []):
                f["superseded_for"].append(model)
            if f["id"] in decisions:
                decisions[f["id"]].setdefault("evidence", {})["superseded_for"] = \
                    f["superseded_for"]
                decisions[f["id"]]["reason"] += (f" For {model} a model-specific value wins "
                                                 "(rule model_specific); kept for the others.")
        if detect_conflicts(left):
            for f in left:
                outcome.setdefault(f["id"], set()).add("held")
            held_groups.append(c)
        else:
            for f in left:
                outcome.setdefault(f["id"], set()).add("won")
    # a general fact that every model of its field replaces with its own value says nothing
    # that is still true for any model: rejected (rule model_specific); otherwise it stays for
    # the models without their own value, marked superseded_for the others
    for f in live:
        if f.get("superseded_for") and f["id"] in mine:
            models = {g.get("model") for g in live if g["field"] == f["field"] and g.get("model")}
            if models and models <= set(f["superseded_for"]):
                outcome.setdefault(f["id"], set()).add("lost")
                note[f["id"]] = ("Lost a conflict by rule model_specific: every study model "
                                 f"({', '.join(sorted(models))}) has its own value.")
    unresolved = set()
    for fid, outs in outcome.items():
        f = mine[fid]
        if "held" in outs:
            f["status"] = "conflict"
            unresolved.add(fid)
            decisions[fid].update(action="hold", reason="Conflict with equally strong sources; "
                                  "no guess, waits for the user.")
        elif "lost" in outs:
            f["status"] = "rejected"
            decisions[fid].update(action="reject", reason=note[fid])
    for c in held_groups:
        ids = [i for i in c["fact_ids"] if i in unresolved]
        if len(ids) < 2:
            continue
        decisions[f"conflict:{c['field']}:{c.get('model')}"] = _dec(
            f"conflict:{c['field']}:{c.get('model')}", "exception",
            f"{c['field']} ({c.get('model') or 'all models'}): sources of the same strength "
            "contradict each other.",
            {"values": sorted({mine[i]["value"] for i in ids}), "fact_ids": ids},
            "unresolved_conflict")

    # 3. same meaning: keep the user's fact or the closest version
    live = [f for f in facts if f.get("status") in ACCEPTED]
    keep, drop = set(), {}
    for v in find_variants(live):
        group = [f for f in live if f["id"] in v["fact_ids"]]
        if len(group) < 2:
            continue
        users = [f for f in group if _user_fact(f)]
        best = users[0] if users else sorted(group, key=lambda f: (
            -closeness(f), KIND_RANK.get(_kind(f, sources_dir), 9),
            f["id"]))[0]
        keep.add(best["id"])
        for f in group:
            if f is not best and f["id"] in mine:
                drop.setdefault(f["id"], best)
    for fid, best in drop.items():
        if fid in keep:
            continue
        mine[fid]["status"] = "rejected"
        decisions[fid].update(action="merge", reason=f"Same meaning as {best['value']!r}; kept "
                              "that version (the user's, or the one closest to its quote).")
        decisions[fid]["evidence"]["merged_into"] = best["id"]

    # 3b. overview limit (reset 2026-12-02): a field keeps at most overview_max live facts per
    # study model; the user's facts first, then the stronger source, then page order
    limits = {f["key"]: f["overview_max"] for f in fields if isinstance(f.get("overview_max"), int)}
    order = {f["id"]: i for i, f in enumerate(facts)}
    groups: dict[tuple, list] = {}
    for f in facts:
        if f.get("status") in ACCEPTED and f["field"] in limits:
            groups.setdefault((f["field"], f.get("model") or None), []).append(f)
    for (key, model), group in groups.items():
        if len(group) <= limits[key]:
            continue
        group.sort(key=lambda f: (not _user_fact(f), KIND_RANK.get(_kind(f, sources_dir), 9),
                                  order[f["id"]]))
        for f in group[limits[key]:]:
            if f["id"] not in mine or _user_fact(f):
                continue
            f["status"] = "rejected"
            decisions[f["id"]].update(
                action="limit", reason=f"The overview shows at most {limits[key]} "
                f"{key} facts{' for ' + model if model else ''}; kept the stronger or earlier ones "
                "(config/fact_fields.yaml overview_max).")

    # 4. gaps
    accepted = {f["field"] for f in facts if f.get("status") in ACCEPTED}
    conflicted = {mine[i]["field"] for i in unresolved}
    gaps = []
    for fld in fields:
        subject = f"field:{fld['key']}"
        if fld["key"] in accepted:
            decisions[subject] = _dec(subject, "filled", f"{fld['label']} has an accepted fact "
                                      "now.", {"field": fld["key"]})
            continue
        from pipeline.facts import _gap_reason
        why = "conflict unresolved" if fld["key"] in conflicted else \
            _gap_reason(fld, [f for f in facts if f.get("status") in ACCEPTED],
                        doc.get("rejected", []), doc.get("independent_checked"),
                        doc.get("waiting_for_hand_saved"), doc.get("independent_unfetched"),
                        doc.get("discovery_none"))
        gaps.append({"field": fld["key"], "label": fld["label"], "question": fld["question"],
                     "authority": fld.get("authority", "iu"), "risk": fld.get("risk"),
                     "reason": why})
        evidence = {"field": fld["key"], "facts_checked": len(facts), "why": why,
                    "authority": fld.get("authority", "iu")}
        decisions[subject] = _dec(subject, "gap", f"No accepted fact for {fld['label']} ({why}); "
                                  "the page shows it as a gap, never a guess.", evidence)
        if fld["key"] in top_facts and why != "conflict unresolved":
            wait = (doc.get("waiting_for_hand_saved") or {}).get(fld["key"])
            ask = (f" To fill it: open {wait[0]['url']} in your browser, save the page as "
                   f"{wait[0]['file']} (Save as… > Web page, HTML only), then run the facts step "
                   "again." if wait else "")
            exc_ev = {**evidence, **({"url": wait[0]["url"], "file": wait[0]["file"]} if wait else {})}
            decisions[subject + ":exception"] = _dec(
                subject, "exception", f"Top fact missing: {fld['label']}. The page can't "
                "answer its deciding question without it." + ask, exc_ev, "top_fact_gap")
    doc["gaps"] = gaps
    # gaps per study model (high-risk, model-scoped fields): logged, never an exception
    from pipeline.facts import model_gaps, offered_models
    doc["model_gaps"] = model_gaps(facts, fields, offered_models(facts))
    for g in doc["model_gaps"]:
        subject = f"field:{g['field']}:{g['model']}"
        decisions[subject] = _dec(subject, "gap", f"No accepted fact for {g['label']} in the "
                                  f"study model {g['model']}; the page shows it as a gap for "
                                  "that model, never a guess.",
                                  {"field": g["field"], "model": g["model"], "why": g["reason"]})
    # only conflicts that are still open (settled-by-rank ones are decisions, not conflicts)
    doc["conflicts"] = [{**c, "fact_ids": [i for i in c["fact_ids"] if i in unresolved]}
                        for c in held_groups
                        if sum(i in unresolved for i in c["fact_ids"]) >= 2]
    for f in facts:                 # reasons for the old manual queue no longer apply
        if f.get("status") in ACCEPTED | {"rejected"}:
            f.pop("review_reasons", None)
    return doc, list(decisions.values())


# evidence keys that change on every facts run without changing the question: a settled card
# must not reopen because of them (the user 2026-12-07: Staatliche Anerkennung asked again)
_VOLATILE_EVIDENCE = ("facts_checked", "why")


def _evidence_key(evidence: dict) -> str:
    return json.dumps({k: v for k, v in (evidence or {}).items() if k not in _VOLATILE_EVIDENCE},
                      sort_keys=True, ensure_ascii=False)


def log_new_decisions(base_dir: Path, slug: str, decisions: list[dict]) -> int:
    """Append only what changed since the last run. A 'filled' line is written only when a
    gap closes. An exception the user already resolved stays closed unless its evidence
    changed. Only open FACTS exceptions that no longer apply are closed by the pipeline.
    Returns the number of lines written."""
    from pipeline.decisions import append_decision, latest, load_decisions, open_exceptions
    old = load_decisions(base_dir, slug)
    now = latest([d for d in old if d["step"] == "facts"])
    seen_exc = {(d["subject"], d.get("exception_kind"), _evidence_key(d["evidence"]))
                for d in old if d["action"] == "exception"}
    still = {(d["subject"], d.get("exception_kind")) for d in decisions
             if d["action"] == "exception"}
    n = 0
    for d in decisions:
        prev = now.get(d["subject"])
        if d["action"] == "exception":
            key = (d["subject"], d["exception_kind"], _evidence_key(d["evidence"]))
            if key in seen_exc:
                continue
        elif d["action"] == "filled":
            if not (prev and prev["action"] == "gap"):
                continue
        else:
            if prev and prev["who"] == "user":
                continue                          # the user's overrule stands
            if prev and prev["action"] == d["action"] and \
                    prev["evidence"].get("value") == d["evidence"].get("value") and \
                    (d["action"] != "gap" or prev["reason"] == d["reason"]):
                continue                          # a gap whose reason changed is logged again
        append_decision(base_dir, slug, **d)
        n += 1
    for e in open_exceptions(old):
        if e["step"] == "facts" and e["who"] == "pipeline" and \
                (e["subject"], e.get("exception_kind")) not in still:
            append_decision(base_dir, slug, step="facts", subject=e["subject"],
                            action="resolve", reason="No longer applies after the latest run.",
                            evidence={}, overrules=e["id"])
            n += 1
    # a copy the user had already settled (same question, only volatile evidence changed): close
    settled = {}
    closed_by_user = {d["overrules"]: d for d in old if d.get("who") == "user" and d.get("overrules")}
    for d in old:
        if d["action"] == "exception" and d["id"] in closed_by_user:
            settled[(d["subject"], d.get("exception_kind"), _evidence_key(d["evidence"]))] = \
                closed_by_user[d["id"]]
    for e in open_exceptions(load_decisions(base_dir, slug)):
        user = settled.get((e["subject"], e.get("exception_kind"), _evidence_key(e["evidence"])))
        if e["step"] == "facts" and e["who"] == "pipeline" and user:
            append_decision(base_dir, slug, step="facts", subject=e["subject"], action="resolve",
                            reason=f"Already settled by the user ({user['id']}); only the fact "
                            "count changed.", evidence={"settled_by": user["id"]},
                            overrules=e["id"])
            n += 1
    # one open copy per exception: a newer one (changed evidence) replaces the older ones
    newest: dict[tuple, dict] = {}
    for e in open_exceptions(load_decisions(base_dir, slug)):
        if e["step"] == "facts" and e["who"] == "pipeline":
            key = (e["subject"], e.get("exception_kind"))
            if key in newest:
                append_decision(base_dir, slug, step="facts", subject=e["subject"],
                                action="resolve", reason="Replaced by a newer copy of the "
                                "same exception (changed evidence).", evidence={},
                                overrules=newest[key]["id"])
                n += 1
            newest[key] = e
    return n

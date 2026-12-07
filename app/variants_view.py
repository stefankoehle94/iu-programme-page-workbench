"""The personalisation journey map for one page (Part E, task E1; mockup approved 2026-12-06).

Rows = interests, columns = stages, every cell a link that selects one view of the page. Every
word about interests, stages, entry conditions, buttons and tools is read from the spec
(config/personalisation.yaml), page_types (next steps) and the page's own `variants` block;
nothing about them is hard-coded here (tests/test_app_variants_view.py plants a drift).
No streamlit in this module: main.py draws the pieces.
"""
from __future__ import annotations

import re
from html import escape
from urllib.parse import quote

from pipeline.personalise.resolve import DEFAULT, STAGES, reachable_views, resolve

# kept for personalisation spec §6.5: same_facts_every_view makes this true, resolve only
# reorders and frames
NEVER_CHANGES = ["the facts", "the sections", "the lead block"]
_GAP = "not built; no reason was logged (a gap)"


def _words(key) -> str:
    return str(key).replace("_", " ")


def _page_types(page_types):
    if page_types is None:
        from pipeline.build.request import load_page_types
        page_types = load_page_types()
    return page_types


def _step(page_types: dict, key) -> dict | None:
    return (page_types.get("next_steps") or {}).get(key) if key and key != "none" else None


def _stage_secondary(spec: dict, page_types: dict, stage: str) -> str | None:
    step = _step(page_types, ((spec.get("stages") or {}).get(stage) or {}).get("secondary"))
    return step.get("label") if step else None


def _ad_rows(spec: dict, interest: str) -> list[str]:
    out = []
    for row in spec.get("ad_keyword_interest") or []:
        if isinstance(row, dict) and row.get("interest") == interest:
            word = f" + „{row['contains']}“" if row.get("contains") else ""
            out.append(f"topic {row.get('topic')}{word}")
    return out


# ---------- check status per view (from the last report) ----------

def _get(r, key, default=None):
    return r.get(key, default) if isinstance(r, dict) else getattr(r, key, default)


def _status_of(r) -> str:
    st = _get(r, "status")
    if st in ("pass", "fail", "not_run"):
        return st
    return "pass" if _get(r, "passed") else "fail"


def _fails(results: list, interest: str, stage: str) -> int:
    """Failing issues that name this view: "view i × s: …", "views a, b: …" or "in all views: …"."""
    label = f"{interest} × {stage}"
    n = 0
    for r in results:
        if _status_of(r) != "fail":
            continue
        for issue in _get(r, "issues") or []:
            issue = str(issue)
            if issue.startswith("in all views:") or issue.startswith(f"view {label}:"):
                n += 1
            elif issue.startswith("views ") and ":" in issue:
                if label in [v.strip() for v in issue[len("views "):issue.index(":")].split(", ")]:
                    n += 1
    return n


def results_from_report(report) -> list[dict]:
    """The kept round's check results of a report.json as plain {name, status, issues} rows;
    [] when there is no usable report (every cell then reads "not run")."""
    rounds = [r for r in (report or {}).get("rounds") or [] if isinstance(r, dict)] \
        if isinstance(report, dict) and isinstance(report.get("rounds"), list) else []
    if not rounds:
        return []
    kept = report.get("passed_round") or report.get("kept_round") or len(rounds)
    kept = kept if isinstance(kept, int) and 0 < kept <= len(rounds) else len(rounds)
    out = []
    for g in rounds[kept - 1].get("gates") or []:
        if isinstance(g, dict) and isinstance(g.get("name"), str):
            out.append({"name": g["name"], "status": _status_of(g),
                        "issues": [str(i) for i in g.get("issues") or []]})
    return out


# ---------- the map ----------

def _href(slug: str, interest: str, stage: str, arms: dict | None) -> str:
    arm = "".join(f"&arm={quote(k, safe='')}={quote(str(v), safe='')}" for k, v in (arms or {}).items())
    return f"?screen=workspace&page={quote(slug, safe='')}&view={quote(interest, safe='')}.{quote(stage, safe='')}{arm}"


def journey_map(page: dict, spec: dict, results: list, *, slug: str = "", selected=None,
                arms: dict | None = None, page_types: dict | None = None) -> dict:
    pt = _page_types(page_types)
    stages = list((spec.get("stages") or {}))
    reach = set(reachable_views(page))
    skipped = {s.get("interest"): s.get("reason") for s in (page.get("variants") or {}).get("skipped") or []
               if isinstance(s, dict)}
    cols = [{"key": s, "label": f"{n} · {_words(s).capitalize()}",
             "secondary": _stage_secondary(spec, pt, s)} for n, s in enumerate(stages, 1)]
    rows = []
    for interest in (spec.get("interests") or {}):
        row = {"interest": interest, "cells": [], "skipped": None,
               "entry": {"intent": None if interest == DEFAULT else f"?intent={interest}",
                         "ads": _ad_rows(spec, interest)}}
        built = [s for s in stages if (interest, s) in reach]
        if not built:
            row["skipped"] = str(skipped.get(interest) or _GAP)
        for s in built:
            fails = _fails(results, interest, s)
            row["cells"].append({
                "interest": interest, "stage": s, "fails": fails,
                "status": "fail" if fails else ("pass" if results else "not_run"),
                "selected": tuple(selected or ()) == (interest, s),
                "href": _href(slug, interest, s, arms)})
        rows.append(row)
    return {"stages": cols, "rows": rows, "explainer": _explainer(spec)}


def _explainer(spec: dict) -> list[str]:
    """One line per stage: which entries start there and which actions move a visitor up to it."""
    rules = (spec.get("signals") or {}).get("stage_rules") or {}
    out = []
    for n, stage in enumerate(spec.get("stages") or {}, 1):
        start = [_words(k) for k, v in (rules.get("start") or {}).items() if v == stage]
        up = [_words(k) for k, v in (rules.get("moves_up") or {}).items() if v == stage]
        bits = ([f"starts from: {', '.join(start)}"] if start else []) + \
               ([f"moves up on: {', '.join(up)}"] if up else [])
        out.append(f"{n} = {_words(stage)}: " + ("; ".join(bits) or "no entry in the stage rules"))
    return out


def _status_html(c: dict) -> str:
    if c["status"] == "fail":
        return f"<span class='wb-jbad'>✗ {int(c['fails'])} failing</span>"
    if c["status"] == "pass":
        return "<span class='wb-jok'>✓ pass</span>"
    return "<span class='wb-jnr'>not run</span>"


def map_html(m: dict) -> str:
    head = "<th>How the visitor arrives → interest</th>" + "".join(
        f"<th class='wb-jstage'>{escape(s['label'])}<small>"
        f"{escape('secondary: ' + s['secondary'] if s['secondary'] else 'no secondary')}</small></th>"
        for s in m["stages"])
    body = ""
    for r in m["rows"]:
        ent = f"<b>{escape(r['interest'])}</b>"
        if r["entry"]["intent"]:
            ent += f"<br><code>{escape(r['entry']['intent'])}</code>"
        for ad in r["entry"]["ads"]:
            ent += f"<br>ad keyword {escape(ad)}"
        if r["interest"] == DEFAULT:
            ent += "<br>no signal; the page Google sees"
        row = f"<tr><td class='wb-jentry'>{ent}</td>"  # html-safe: ent is built above with escape()
        if r["skipped"] is not None:
            row += (f"<td colspan='{escape(str(max(len(m['stages']), 1)))}' class='wb-jskip'>"
                    f"Not built: {escape(r['skipped'])}</td>")
        else:
            by = {c["stage"]: c for c in r["cells"]}
            for s in m["stages"]:
                c = by.get(s["key"])
                if c is None:
                    row += "<td class='wb-jskip'>no view</td>"
                    continue
                row += (f"<td><a class='wb-jcell{' wb-jon' if c['selected'] else ''}' "
                        f"href='{escape(c['href'], quote=True)}' target='_self'>"
                        f"{escape(c['interest'])} × {escape(c['stage'])}<br>{_status_html(c)}</a></td>")  # html-safe: status html is built from numbers and fixed words
        body += f"{row}</tr>"  # html-safe: row is built above with escape()
    why = "<br>".join(escape(x) for x in m["explainer"])
    body += (f"<tr><td class='wb-jentry' colspan='{len(m['stages']) + 1}'><b>Stage comes from:</b><br>"
             f"{why}<br>The stage only moves up.</td></tr>")  # html-safe: lines escaped above
    return f"<table class='wb-jmap'><tr>{head}</tr>{body}</table>"  # html-safe: head and body are built with escape()


# ---------- the conditions of one view ----------

def view_conditions(spec: dict, interest: str, stage: str, *, page: dict | None = None,
                    page_types: dict | None = None) -> dict:
    pt = _page_types(page_types)
    rules = (spec.get("signals") or {}).get("stage_rules") or {}
    rule = (spec.get("interests") or {}).get(interest) or {}
    ads = _ad_rows(spec, interest)
    if interest == DEFAULT:
        when_i = "no interest signal, or one this page does not offer"
    else:
        when_i = ", or ".join([f"?intent={interest}"] + ([f"an ad keyword with {' / '.join(ads)}"] if ads else [])
                              + ["a saved profile that carries it"])
    start = [_words(k) for k, v in (rules.get("start") or {}).items() if v == stage]
    up = [_words(k) for k, v in (rules.get("moves_up") or {}).items() if v == stage]
    when_s = ", or ".join([f"?stage={stage}"] + ([f"an entry of kind {', '.join(start)}"] if start else [])
                          + ([f"in the visit: {', '.join(up)}"] if up else []))
    hook = ((((page or {}).get("variants") or {}).get("slots") or {}).get("hero_hook") or {}) \
        .get("alternatives", {}).get(interest, {}).get("text") if page else None
    if interest == DEFAULT:
        order, tool = "unchanged: sections stay in the page's order", "as the page has it"
    else:
        up_key = rule.get("move_up")
        order = (f"section {up_key} moves up right after the hero" if up_key
                 else "unchanged: sections stay in the page's order")
        slot = rule.get("slot") or {}
        preset = ", ".join(f"{k} = {v}" for k, v in (slot.get("preset") or {}).items())
        tool = str(slot.get("kind") or "as the page has it") + (f" (pre-filled: {preset})" if preset else "")
    primary = (_step(pt, "secure_place") or {}).get("label")
    sec = _stage_secondary(spec, pt, stage)
    primary = primary or "the page's own"
    buttons = f"Primary: {primary} · Secondary: {sec or 'none (no 2nd button)'}"
    return {"when_interest": when_i, "when_stage": when_s,
            "changes": {"hook": hook or (f"about: {(rule.get('hook') or {}).get('topic')}" if rule else
                                         "the page's own hook"),
                        "order": order, "tool": tool, "buttons": buttons},
            "never_changes": list(NEVER_CHANGES)}


def conditions_html(c: dict) -> str:
    ch = c["changes"]
    items = "".join(f"<li>{escape(label)}: {escape(str(v))}</li>" for label, v in (
        ("Hook", ch["hook"]), ("Section order", ch["order"]), ("Tool", ch["tool"]), ("Buttons", ch["buttons"])))
    return ("<div class='wb-jbox'><b>Conditions for this version</b><ul>"
            f"<li><b>Interest</b> when: {escape(c['when_interest'])}</li>"
            f"<li><b>Stage</b> when: {escape(c['when_stage'])}</li></ul>"
            f"<b>What changes</b><ul>{items}</ul>"
            f"<b>Never changes:</b> {escape(', '.join(c['never_changes']))}.</div>")  # html-safe: every dynamic part is escaped


# ---------- test arms, choosing a view, preview ----------

def arm_links(page: dict) -> list[dict]:
    """The non-default test arms the page holds: {slot, arm, label}. Preview only."""
    slots = (page.get("variants") or {}).get("slots") or {}
    out = []
    for name, slot in slots.items():
        if name == "slot_tool":
            default_kind = (((slot.get("alternatives") or {}).get(DEFAULT) or {}).get("block") or {}).get("kind")
            arms = [k for k, b in (slot.get("arm_blocks") or {}).items()
                    if not (default_kind and ((b or {}).get("kind") or k) == default_kind)]
        elif slot.get("group") == "test":
            arms = [a for a in (slot.get("alternatives") or {}) if a != DEFAULT]
        else:
            continue
        out += [{"slot": name, "arm": str(a), "label": f"{_words(name)}: {a}"} for a in arms]
    return out


def pick_view(page: dict, view, arm) -> tuple[str, str, dict]:
    """(interest, stage, arms) from the ?view= / ?arm= values; anything that is not a reachable
    view or a real arm falls back to the default view (default × first stage) / no arm."""
    interest, stage = DEFAULT, STAGES[0]
    if isinstance(view, str) and view.count(".") == 1:
        i, s = view.split(".")
        if (i, s) in set(reachable_views(page)):
            interest, stage = i, s
    arms: dict = {}
    if isinstance(arm, str) and arm.count("=") == 1:
        slot, value = arm.split("=")
        if any(a["slot"] == slot and a["arm"] == value for a in arm_links(page)):
            arms = {slot: value}
    return interest, stage, arms


def arms_html(page: dict, slug: str, interest: str, stage: str, arms: dict) -> str:
    def link(label, target):
        on = " wb-jon" if target == arms else ""
        return (f"<a class='wb-jarm{escape(on)}' href='{escape(_href(slug, interest, stage, target), quote=True)}' "
                f"target='_self'>{escape(label)}</a>")
    return "<div class='wb-jarms'>" + link("standard", {}) + "".join(
        link(a["label"], {a["slot"]: a["arm"]}) for a in arm_links(page)) + "</div>"  # html-safe: links escaped in link()


def preview_html(page: dict, interest: str, stage: str, arms: dict) -> str:
    """Exactly the view a visitor gets: render(resolve(page, interest, stage, arms))."""
    from pipeline.build.render import render
    return render(resolve(page, interest, stage, arms))


def try_path(slug: str, interest: str, stage: str) -> str:
    """The local-server path that shows this view (pipeline/serve/server.py reads intent, stage)."""
    q = ([f"intent={quote(interest, safe='')}"] if interest != DEFAULT else []) + [f"stage={quote(stage, safe='')}"]
    return f"/p/{quote(slug, safe='')}/?" + "&".join(q)

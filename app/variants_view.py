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

from pipeline.personalise.place import _norm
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


_VIEWISH = re.compile(r"\bviews? [^\s:,]+ ×|in all views")


def _names_view(issue: str, label: str) -> bool:
    """The issue names the view `label` ("i × s"; an arm view carries "[slot=arm]")."""
    if issue.startswith("in all views:"):
        return True
    if issue.startswith("views ") and ":" in issue:
        return label in [v.strip() for v in issue[len("views "):issue.index(":")].split(", ")]
    return bool(re.search(rf"view {re.escape(label)}(?= |:|,|\)|$)", issue)) and \
        not re.search(rf"view {re.escape(label)} \[", issue)


def _classify(results: list, interests: set) -> dict:
    """Sort every non-pass issue: onto views ("view"), onto an interest row ("<interest>: …",
    "row") or page-wide ("wide": no view named). Keys: fail, not_run -> [(check, issue, kind)]."""
    out: dict = {"fail": [], "not_run": []}
    for r in results:
        st = _status_of(r)
        if st == "pass":
            continue
        for i in [str(x) for x in _get(r, "issues") or []] or [""]:
            kind = ("row" if ": " in i and i.split(": ", 1)[0] in interests
                    else "view" if _VIEWISH.search(i) else "wide")
            out[st].append((str(_get(r, "name") or ""), i, kind))
    return out


def _wide_fails(c: dict) -> list[str]:
    return list(dict.fromkeys(n for n, _, k in c["fail"] if k == "wide"))


def _wide_not_run(c: dict) -> list[str]:
    """Checks that did not run on the whole page (no view named): inputs missing, e.g. the stand date."""
    return list(dict.fromkeys(n for n, _, k in c["not_run"] if k == "wide"))


def _checked_labels(results: list) -> set[str]:
    """The view labels ("view i × s") the checks of this report say they looked at."""
    out: set[str] = set()
    for r in results:
        inp = _get(r, "input")
        labels = _get(r, "view_labels") or (inp.get("view_labels") if isinstance(inp, dict) else None)
        out |= {x for x in labels or [] if isinstance(x, str)}
    return out


def _cell_state(c: dict, interest: str, stage: str, checked: set[str]) -> tuple[str, int, bool]:
    """(status, the view's own failing checks, a page-wide check fails too). A cell is a tick
    only when a check names its view as looked at (`checked`) and no not-run names that view:
    else it is "not run". Page-wide not-run checks do not grey a cell (they have their own line)."""
    label = f"{interest} × {stage}"
    fails = len({n for n, i, k in c["fail"] if (k == "row" and i.split(": ", 1)[0] == interest)
                 or (k == "view" and _names_view(i, label))})
    wide = bool(_wide_fails(c))
    if fails or wide:
        return "fail", fails, wide
    if f"view {label}" not in checked:
        return "not_run", 0, False
    # a check that did not run in this view, or in no view in particular, is never a pass
    if any(_names_view(i, label) or (k == "row" and i.split(": ", 1)[0] == interest)
           for _, i, k in c["not_run"]):
        return "not_run", 0, False
    return "pass", 0, False


def _when(text):
    from datetime import datetime, timezone
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _layout_shift_row(report, recheck) -> dict | None:
    """The layout-shift gate's latest word on the page's views: the Lighthouse audit in
    report.json, or recheck.json's row when that is newer (a recheck audits again)."""
    row, at = None, None
    lh = report.get("lighthouse") if isinstance(report, dict) else None
    ls = lh.get("no_layout_shift") if isinstance(lh, dict) else None
    if isinstance(ls, dict) and ls.get("status") in ("pass", "fail", "not_run"):
        row, at = {"name": "no_layout_shift", "status": ls["status"],
                   "issues": [str(i) for i in ls.get("issues") or []]}, _when(lh.get("at"))
    for c in (recheck.get("checks") or []) if isinstance(recheck, dict) else []:
        if isinstance(c, dict) and c.get("name") == "no_layout_shift" \
                and c.get("status") in ("pass", "fail", "not_run"):
            t = _when(recheck.get("checked_at"))
            if row is None or (t is not None and (at is None or t > at)):
                row = {"name": "no_layout_shift", "status": c["status"],
                       "issues": [str(i) for i in c.get("issues") or []]}
    return row


def results_from_report(report, recheck=None, page_sha256=None) -> list[dict]:
    """The kept round's check results of a report.json as plain {name, status, issues} rows,
    plus the layout-shift gate (report.json's Lighthouse audit, or recheck.json when newer);
    [] when there is no usable report or no recorded kept round (every cell then reads "not run")."""
    from app.loop_view import kept_round
    rnd = kept_round(report) if isinstance(report, dict) else None
    out = []
    for g in (rnd or {}).get("gates") or []:
        if isinstance(g, dict) and isinstance(g.get("name"), str):
            out.append({"name": g["name"], "status": _status_of(g),
                        "issues": [str(i) for i in g.get("issues") or []],
                        "view_labels": g.get("view_labels")})
    if page_sha256 and isinstance(recheck, dict) and recheck.get("page_sha256") != page_sha256:
        recheck = None                       # made on another version of the page: not its verdict
    from pipeline.lighthouse import lighthouse_enabled   # switched off (the user 2026-12-07): no row
    shift = _layout_shift_row(report, recheck) if rnd and lighthouse_enabled() else None
    from app.page_checks import nothing_to_check
    out = [r for r in out if not nothing_to_check(r["name"], r["status"], r["issues"])]
    return out + [shift] if shift else out


# ---------- the map ----------

def _href(slug: str, interest: str, stage: str) -> str:
    return f"?screen=workspace&page={quote(slug, safe='')}&view={quote(interest, safe='')}.{quote(stage, safe='')}"


def _examples(spec: dict, interest: str, keyword_map) -> list[str]:
    """One example keyword per ad row of this interest: the first row of the programme's keyword
    map with that topic (and the row's `contains`). None found: nothing is shown."""
    out = []
    for row in spec.get("ad_keyword_interest") or []:
        if isinstance(row, dict) and row.get("interest") == interest:
            hit = next((r.get("keyword") for r in keyword_map or [] if isinstance(r, dict)
                        and r.get("topic") == row.get("topic") and isinstance(r.get("keyword"), str)
                        and _norm(row.get("contains")) in _norm(r["keyword"])), None)
            if hit:
                out.append(hit)
    return out


def journey_map(page: dict, spec: dict, results: list, *, slug: str = "", selected=None,
                page_types: dict | None = None, keyword_map: list | None = None) -> dict:
    pt = _page_types(page_types)
    stages = list((spec.get("stages") or {}))
    interests = set(spec.get("interests") or {})
    reach = set(reachable_views(page))
    skipped = {s.get("interest"): s.get("reason") for s in (page.get("variants") or {}).get("skipped") or []
               if isinstance(s, dict)}
    cls = _classify(results, interests)
    cols = [{"key": s, "label": f"{n} · {_words(s).capitalize()}",
             "secondary": _stage_secondary(spec, pt, s)} for n, s in enumerate(stages, 1)]
    rows = []
    checked = _checked_labels(results)
    for interest in (spec.get("interests") or {}):
        row = {"interest": interest, "cells": [], "skipped": None,
               "entry": {"intent": None if interest == DEFAULT else f"?intent={interest}",
                         "ads": _ad_rows(spec, interest),
                         "examples": _examples(spec, interest, keyword_map)}}
        built = [s for s in stages if (interest, s) in reach]
        row["skipped_fails"] = 0
        if not built:
            row["skipped"] = str(skipped.get(interest) or _GAP)
            # a failing "<interest>: …" issue of a row with no view shows on its Not built cell
            mine = [(n, i) for n, i, k in cls["fail"] if k == "row" and i.split(": ", 1)[0] == interest]
            row["skipped_fails"] = len({n for n, _ in mine})
            # config hide_when_not_built: e.g. Master-only on a Bachelor page is no gap, no row
            if ((spec["interests"][interest] or {}).get("hide_when_not_built")
                    and not row["skipped_fails"]):
                continue
        for s in built:
            status, fails, wide = _cell_state(cls, interest, s, checked)
            row["cells"].append({
                "interest": interest, "stage": s, "fails": fails, "wide": wide, "wide_nr": len(_wide_not_run(cls)), "status": status,
                "text": f"{interest} · {_stage_secondary(spec, pt, s) or 'no 2nd button'}",
                "selected": tuple(selected or ()) == (interest, s),
                "href": _href(slug, interest, s)})
        rows.append(row)
    off = sorted(f"{i} × {s}" for i, s in reach if i not in interests or s not in stages)
    return {"stages": cols, "rows": rows, "explainer": _explainer(spec),
            "page_wide": list(dict.fromkeys(_wide_fails(cls))),
            "page_not_run": _wide_not_run(cls), "off_spec": off}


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
        own = f"{int(c['fails'])} failing" if c["fails"] else ""
        both = " + " if c["fails"] and c.get("wide") else ""
        out = f"<span class='wb-jbad'>✗ {own}{both}{'page-wide' if c.get('wide') else ''}</span>"  # html-safe: own and both are a number and fixed words
    elif c["status"] == "pass":
        out = "<span class='wb-jok'>✓ pass</span>"
    else:
        out = "<span class='wb-jnr'>not run</span>"
    if c.get("wide_nr"):
        out += f" <span class='wb-jnr'>· page-wide: {int(c['wide_nr'])} not run</span>"  # html-safe: a number and fixed words
    return out


def notes_html(m: dict) -> str:
    """The lines above the map: page-wide fails, page-wide not run, views without a cell."""
    notes = ""
    if m.get("page_wide"):
        notes += (f"<p class='wb-small'><span class='wb-jbad'>{len(m['page_wide'])} page-wide checks failing</span>: "
                  f"{escape(', '.join(m['page_wide']))} (they apply to every version).</p>")  # html-safe: names escaped, count is a number
    if m.get("page_not_run"):
        notes += (f"<p class='wb-small'><span class='wb-jnr'>{len(m['page_not_run'])} checks not run on the whole page</span>: "
                  f"{escape(', '.join(m['page_not_run']))} (an input is missing; the cells below are not greyed by this).</p>")  # html-safe: names escaped, count is a number
    if m.get("off_spec"):
        notes += ("<p class='wb-small'>Warning: these views are on the page but not in "
                  f"config/personalisation.yaml, so they have no cell: {escape(', '.join(m['off_spec']))}.</p>")  # html-safe: escaped
    return notes


def stage_head_html(s: dict) -> str:
    return (f"{escape(s['label'])}<small>"
            f"{escape('secondary: ' + s['secondary'] if s['secondary'] else 'no secondary')}</small>")  # html-safe: escaped


def entry_html(r: dict) -> str:
    """The row header: the interest's name; how a visitor arrives in it shows on hover (the map
    stays one line a row; the user, 2026-12-07)."""
    how = [r["entry"]["intent"]] if r["entry"]["intent"] else []
    how += [f"ad keyword {ad}" for ad in r["entry"]["ads"]]
    how += [f"e.g. „{ex}“" for ex in r["entry"].get("examples") or []]
    if r["interest"] == DEFAULT:
        how.append("no signal; the page Google sees")
    return (f"<span title='{escape(' · '.join(how), quote=True)}'>"
            f"<b>{escape(r['interest'])}</b></span>")  # html-safe: both parts escaped


def skipped_html(r: dict) -> str:
    return (f"Not built: {escape(r['skipped'])}"
            + (f" <span class='wb-jbad'>✗ {int(r['skipped_fails'])} failing</span>" if r.get("skipped_fails") else ""))  # html-safe: escaped, a number


def explainer_html(m: dict) -> str:
    return f"<b>Stage comes from:</b><br>{'<br>'.join(escape(x) for x in m['explainer'])}<br>The stage only moves up."  # html-safe: lines escaped


def cell_label(c: dict) -> str:
    """The text of one cell button. Only this version's own result: what fails or did not run on
    the whole page is said once above the map, never on every button (the user, 2026-12-07)."""
    word = "Showing" if c["selected"] else "Show"
    if c["fails"]:
        return f"{word} · ✗ {int(c['fails'])}"
    return f"{word} · not run" if c["status"] == "not_run" else word


def view_value(c: dict) -> str:
    return f"{c['interest']}.{c['stage']}"


def map_html(m: dict) -> str:
    """The whole map as one static table (cells are links). The Workbench draws the same pieces
    with a button per cell instead (main.page_and_versions)."""
    head = "<th>How the visitor arrives → interest</th>" + "".join(
        f"<th class='wb-jstage'>{stage_head_html(s)}</th>" for s in m["stages"])
    body = ""
    for r in m["rows"]:
        row = f"<tr><td class='wb-jentry'>{entry_html(r)}</td>"  # html-safe: built with escape()
        if r["skipped"] is not None:
            row += (f"<td colspan='{escape(str(max(len(m['stages']), 1)))}' class='wb-jskip'>"
                    f"{skipped_html(r)}</td>")
        else:
            by = {c["stage"]: c for c in r["cells"]}
            for s in m["stages"]:
                c = by.get(s["key"])
                if c is None:
                    row += "<td class='wb-jskip'>no view</td>"
                    continue
                row += (f"<td><a class='wb-jcell{' wb-jon' if c['selected'] else ''}' "
                        f"href='{escape(c['href'], quote=True)}' target='_self'>"
                        f"{escape(c['text'])}<br>{_status_html(c)}</a></td>")  # html-safe: status html is built from numbers and fixed words
        body += f"{row}</tr>"  # html-safe: row is built above with escape()
    body += (f"<tr><td class='wb-jentry' colspan='{len(m['stages']) + 1}'>{explainer_html(m)}</td></tr>")  # html-safe: built with escape()
    return f"{notes_html(m)}<table class='wb-jmap'><tr>{head}</tr>{body}</table>"  # html-safe: notes, head and body are built with escape()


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
    primary = (_step(pt, "secure_place") or {}).get("label") or "the page's own"
    sec = _stage_secondary(spec, pt, stage) or "none (no 2nd button)"
    return {"interest": interest, "stage": stage,
            "when_interest": when_i, "when_stage": when_s,
            "changes": {"hook": hook or (f"about: {(rule.get('hook') or {}).get('topic')}" if rule else
                                         "the page's own hook"),
                        "order": order, "tool": tool, "buttons": f"Primary: {primary} · Secondary: {sec}"},
            "never_changes": list(NEVER_CHANGES)}


def conditions_html(c: dict) -> str:
    ch = c["changes"]
    items = "".join(f"<li>{escape(label)}: {escape(str(v))}</li>" for label, v in (
        ("Hook", ch["hook"]), ("Section order", ch["order"]), ("Tool", ch["tool"]), ("Buttons", ch["buttons"])))
    return ("<div class='wb-jbox'>"
            f"<b>Conditions for this version: {escape(c['interest'])} × {escape(c['stage'])}</b><ul>"
            f"<li><b>Interest {escape(c['interest'])}</b> when: {escape(c['when_interest'])}</li>"
            f"<li><b>Stage {escape(c['stage'])}</b> when: {escape(c['when_stage'])}</li></ul>"
            f"<b>What changes</b><ul>{items}</ul>"
            f"<b>Never changes:</b> {escape(', '.join(c['never_changes']))}.</div>")  # html-safe: every dynamic part is escaped


# ---------- choosing a view, preview ----------

def pick_view(page: dict, view) -> tuple[str, str]:
    """(interest, stage) from the ?view= value; anything that is not a reachable view falls back
    to the default view (default × first stage)."""
    if isinstance(view, str) and view.count(".") == 1:
        i, s = view.split(".")
        if (i, s) in set(reachable_views(page)):
            return i, s
    return DEFAULT, STAGES[0]


def preview_html(page: dict, interest: str, stage: str, spec: dict | None = None) -> str:
    """Exactly the view a visitor gets: render(with_moves(resolve(page, interest, stage), spec))."""
    from pipeline.build.render import render
    from pipeline.personalise.resolve import with_moves
    from pipeline.personalise.spec import load_spec
    return render(with_moves(resolve(page, interest, stage), spec if spec is not None else load_spec()))


# ---------- what this version changed (Workbench preview only; never in a served page) ----------

HIGHLIGHT_ID = "wb-pz-hl"
_HL = "background:#fff6c2 !important;outline:2px solid #e8c84a;outline-offset:2px"
_KEY = re.compile(r"[A-Za-z0-9_-]+")


def changes_vs_default(page: dict, interest: str, stage: str) -> dict:
    """What the selected version changes against the default view (default x first stage), read
    from the two resolved views: {hook, moved (section keys that sit higher), secondary, tool}."""
    sel, base = resolve(page, interest, stage), resolve(page, DEFAULT, STAGES[0])

    def hook(p):
        return ((p.get("hero") or {}).get("hook") or {}).get("text")

    def order(p):
        return {s.get("key"): n for n, s in enumerate(p.get("sections") or []) if isinstance(s, dict)}
    was, now = order(base), order(sel)
    return {"hook": hook(sel) != hook(base),
            "moved": [k for k, n in now.items() if k in was and n < was[k]],
            "secondary": (sel.get("cta") or {}).get("secondary") != (base.get("cta") or {}).get("secondary"),
            "tool": sel.get("interactive") != base.get("interactive")}


def highlighted_preview_html(page: dict, interest: str, stage: str, spec: dict | None = None) -> str:
    """The Workbench preview: preview_html plus a light-yellow highlight on each part this version
    changed (the user, 2026-12-07). The only place the highlight exists: served pages never have it."""
    html = preview_html(page, interest, stage, spec)
    c = changes_vs_default(page, interest, stage)
    sel = ((["[data-hook]"] if c["hook"] else [])
           + [f'section[data-section="{k}"]' for k in c["moved"] if _KEY.fullmatch(str(k))]
           + (['section [data-cta="secondary"]'] if c["secondary"] else [])
           + (["section [data-interactive]"] if c["tool"] else []))
    if not sel:
        return html
    style = f'<style id="{HIGHLIGHT_ID}">{",".join(sel)}{{{_HL}}}</style>'  # html-safe: selectors are fixed or [A-Za-z0-9_-] keys
    return html.replace("</head>", style + "</head>", 1) if "</head>" in html else style + html  # html-safe: style holds fixed selectors only; html is the page render

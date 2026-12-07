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


def _arm_label(slot: str, arm: str) -> str:
    return f"default × {STAGES[0]} [{slot}={arm}]"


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
    shift = _layout_shift_row(report, recheck) if rnd else None
    return out + [shift] if shift else out


# ---------- the map ----------

def _href(slug: str, interest: str, stage: str, arms: dict | None) -> str:
    arm = "".join(f"&arm={quote(k, safe='')}={quote(str(v), safe='')}" for k, v in (arms or {}).items())
    return f"?screen=workspace&page={quote(slug, safe='')}&view={quote(interest, safe='')}.{quote(stage, safe='')}{arm}"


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
                arms: dict | None = None, page_types: dict | None = None,
                keyword_map: list | None = None, tried=None, live=None, changed=None) -> dict:
    """live: the programme's live interests (live_segments); None = not known (no live links).
    changed: interests marked live whose hook or rule changed since (changed_live)."""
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
        row["live"] = None if live is None or interest == DEFAULT or not built else interest in live
        row["changed"] = bool(changed) and interest in changed
        row["live_href"] = (f"?screen=workspace&page={quote(slug, safe='')}&pz_" +
                            ("unlive" if row["live"] else "live") + f"={quote(interest, safe='')}"
                            if row["live"] is not None and slug else None)
        if not built:
            row["skipped"] = str(skipped.get(interest) or _GAP)
            # a failing "<interest>: …" issue of a row with no view shows on its Not built cell
            mine = [(n, i) for n, i, k in cls["fail"] if k == "row" and i.split(": ", 1)[0] == interest]
            row["skipped_fails"] = len({n for n, _ in mine})
        for s in built:
            status, fails, wide = _cell_state(cls, interest, s, checked)
            row["cells"].append({
                "interest": interest, "stage": s, "fails": fails, "wide": wide, "wide_nr": len(_wide_not_run(cls)), "status": status,
                "text": f"{interest} · {_stage_secondary(spec, pt, s) or 'no 2nd button'}",
                "selected": tuple(selected or ()) == (interest, s),
                "tried": tuple(tried or ()) == (interest, s),
                "href": _href(slug, interest, s, arms)})
        rows.append(row)
    arm_fails = {}
    for a in arm_links(page):
        label = _arm_label(a["slot"], a["arm"])
        n = sum(1 for _, i, k in cls["fail"] if k == "view" and _names_view(i, label))
        # not run only in this arm's view: "not_run" (never a tick, never a fail)
        arm_fails[f"{a['slot']}={a['arm']}"] = n or (
            "not_run" if any(k == "view" and _names_view(i, label) for _, i, k in cls["not_run"]) else 0)
    off = sorted(f"{i} × {s}" for i, s in reach if i not in interests or s not in stages)
    return {"stages": cols, "rows": rows, "explainer": _explainer(spec), "arm_fails": arm_fails,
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


def status_text(c: dict) -> str:
    """The same status as _status_html, as plain words for a button label."""
    if c["status"] == "fail":
        own = f"{int(c['fails'])} failing" if c["fails"] else ""
        both = " + " if c["fails"] and c.get("wide") else ""
        out = f"✗ {own}{both}{'page-wide' if c.get('wide') else ''}"
    elif c["status"] == "pass":
        out = "✓ pass"
    else:
        out = "not run"
    if c.get("wide_nr"):
        out += f" · page-wide: {int(c['wide_nr'])} not run"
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
    """The row header: the interest and how a visitor arrives in it."""
    ent = f"<b>{escape(r['interest'])}</b>"
    if r["entry"]["intent"]:
        ent += f"<br><code>{escape(r['entry']['intent'])}</code>"
    for ad in r["entry"]["ads"]:
        ent += f"<br>ad keyword {escape(ad)}"
    for ex in r["entry"].get("examples") or []:
        ent += f"<br>e.g. „{escape(ex)}“"
    if r["interest"] == DEFAULT:
        ent += "<br>no signal; the page Google sees"
    if r.get("live") is not None:
        ent += f"<br>Live: {'yes' if r['live'] else 'no'}"
        if r.get("changed"):
            ent += "<br><span class='wb-jbad'>Changed since marked live — mark live again</span>"
        if r.get("live_href"):
            ent += (f" · <a class='wb-jlive' href='{escape(r['live_href'], quote=True)}' target='_self'>"
                    f"{'Unmark' if r['live'] else 'Mark live (local test only)'}</a>")
    return ent  # html-safe: built above with escape()


def skipped_html(r: dict) -> str:
    return (f"Not built: {escape(r['skipped'])}"
            + (f" <span class='wb-jbad'>✗ {int(r['skipped_fails'])} failing</span>" if r.get("skipped_fails") else ""))  # html-safe: escaped, a number


def explainer_html(m: dict) -> str:
    return f"<b>Stage comes from:</b><br>{'<br>'.join(escape(x) for x in m['explainer'])}<br>The stage only moves up."  # html-safe: lines escaped


def cell_label(c: dict) -> str:
    """The text of one cell button: the view, its status and a marker for the tried one."""
    return f"{c['text']} · {status_text(c)}" + (" · tried" if c.get("tried") else "")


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
                row += (f"<td><a class='wb-jcell{' wb-jon' if c['selected'] else ''}{' wb-jtried' if c.get('tried') else ''}' "
                        f"href='{escape(c['href'], quote=True)}' target='_self'>"
                        f"{escape(c['text'])}<br>{_status_html(c)}</a></td>")  # html-safe: status html is built from numbers and fixed words
        body += f"{row}</tr>"  # html-safe: row is built above with escape()
    body += (f"<tr><td class='wb-jentry' colspan='{len(m['stages']) + 1}'>{explainer_html(m)}</td></tr>")  # html-safe: built with escape()
    return f"{notes_html(m)}<table class='wb-jmap'><tr>{head}</tr>{body}</table>"  # html-safe: notes, head and body are built with escape()


# ---------- the conditions of one view ----------

def view_conditions(spec: dict, interest: str, stage: str, *, page: dict | None = None,
                    page_types: dict | None = None, arms: dict | None = None,
                    build_cfg: dict | None = None, live=None) -> dict:
    """live: the programme's live interests (live_segments); None = not known (nothing said)."""
    pt = _page_types(page_types)
    arms = arms or {}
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
    cta = (build_cfg or {}).get("cta") or {}
    if arms.get("cta_swap") == "swapped" and (cta.get("secondary") or {}).get("label"):
        # E-swap: the brochure becomes the primary, the standard primary the secondary
        primary, sec = cta["secondary"]["label"], cta.get("label") or primary
    if arms.get("slot_tool"):
        tool = f"{arms['slot_tool']} (test arm)"
    arm_note = [arm_label(spec, k, v) for k, v in arms.items()]
    live_now = interest == DEFAULT or (None if live is None else interest in live)
    return {"interest": interest, "stage": stage,
            "when_interest": when_i, "when_stage": when_s,
            "changes": {"hook": hook or (f"about: {(rule.get('hook') or {}).get('topic')}" if rule else
                                         "the page's own hook"),
                        "order": order, "tool": tool, "buttons": f"Primary: {primary} · Secondary: {sec}"},
            "arm_note": arm_note, "never_changes": list(NEVER_CHANGES),
            "live": live_now,
            "try_note": ("serves the default page until this interest is live" if live_now is False else "")}


def conditions_html(c: dict, arms_block: str = "") -> str:
    ch = c["changes"]
    items = "".join(f"<li>{escape(label)}: {escape(str(v))}</li>" for label, v in (
        ("Hook", ch["hook"]), ("Section order", ch["order"]), ("Tool", ch["tool"]), ("Buttons", ch["buttons"])))
    live = "" if c.get("live") is None else \
        f"<li>Live for this programme: <b>{'yes' if c['live'] else 'no'}</b></li>"
    note = f"<br>Test arm: {escape(', '.join(c['arm_note']))}" if c.get("arm_note") else ""
    return ("<div class='wb-jbox'>"
            f"<b>Conditions for this version: {escape(c['interest'])} × {escape(c['stage'])}</b><ul>"
            f"<li><b>Interest {escape(c['interest'])}</b> when: {escape(c['when_interest'])}</li>"
            f"<li><b>Stage {escape(c['stage'])}</b> when: {escape(c['when_stage'])}</li>{live}</ul>"
            f"<b>What changes</b><ul>{items}</ul>"
            f"<b>Never changes:</b> {escape(', '.join(c['never_changes']))}.{note}<br><br>"
            f"<b>Test arms</b> (A/B, preview only):{arms_block}</div>")  # html-safe: every dynamic part is escaped; arms_block comes from arms_html


# ---------- test arms, choosing a view, preview ----------

def arm_label(spec: dict, slot: str, arm: str) -> str:
    """Readable arm name: config/personalisation.yaml test_slot_labels, else slot and value."""
    return str(((spec.get("test_slot_labels") or {}).get(slot) or {}).get(str(arm)) or f"{_words(slot)}: {arm}")


def arm_links(page: dict, spec: dict | None = None) -> list[dict]:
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
        out += [{"slot": name, "arm": str(a), "label": arm_label(spec or {}, name, str(a))} for a in arms]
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


def arm_chips(page: dict, spec: dict | None = None, arm_fails: dict | None = None) -> list[tuple[str, dict]]:
    """(button label, arms) for "standard" and each test arm, with the arm's check status."""
    out = [("standard", {})]
    for a in arm_links(page, spec):
        fails = (arm_fails or {}).get(f"{a['slot']}={a['arm']}", 0)
        out.append((a["label"] + (" · not run" if fails == "not_run" else f" · ✗ {int(fails)}" if fails else ""),
                    {a["slot"]: a["arm"]}))
    return out


def arms_html(page: dict, slug: str, interest: str, stage: str, arms: dict, spec: dict | None = None,
              arm_fails: dict | None = None) -> str:
    """The arm chips as static links (the Workbench draws buttons from arm_chips instead)."""
    def link(label, target, fails=0):
        on = " wb-jon" if target == arms else ""
        bad = (" <span class='wb-jnr'>not run</span>" if fails == "not_run"
               else f" <span class='wb-jbad'>✗ {int(fails)}</span>" if fails else "")
        return (f"<a class='wb-jarm{escape(on)}' href='{escape(_href(slug, interest, stage, target), quote=True)}' "
                f"target='_self'>{escape(label)}{bad}</a>")  # html-safe: bad is a fixed word and a number
    return "<div class='wb-jarms'>" + link("standard", {}) + "".join(
        link(a["label"], {a["slot"]: a["arm"]}, (arm_fails or {}).get(f"{a['slot']}={a['arm']}", 0))
        for a in arm_links(page, spec)) + "</div>"  # html-safe: links escaped in link()


def preview_html(page: dict, interest: str, stage: str, arms: dict, spec: dict | None = None) -> str:
    """Exactly the view a visitor gets: render(with_moves(resolve(page, interest, stage, arms), spec))."""
    from pipeline.build.render import render
    from pipeline.personalise.resolve import with_moves
    from pipeline.personalise.spec import load_spec
    return render(with_moves(resolve(page, interest, stage, arms), spec if spec is not None else load_spec()))


def try_path(slug: str, interest: str, stage: str) -> str:
    """The local-server path that shows this view (pipeline/serve/server.py reads intent, stage)."""
    q = ([f"intent={quote(interest, safe='')}"] if interest != DEFAULT else []) + [f"stage={quote(stage, safe='')}"]
    return f"/p/{quote(slug, safe='')}/?" + "&".join(q)


# ---------- the trigger tester (E2) ----------

MAX_URL = 2000


def try_link(url, referrer, page: dict, spec: dict, *, keyword_map: list | None = None,
             live: set | None = None) -> dict:
    """What a visitor arriving by `url` (with this referrer) would get: the server's own steps
    (query -> signals -> place -> live check), without a server. {"interest", "stage", "channel",
    "label", "reasons"}. `live`: the live interests (None = not checked). Lead links cannot be
    verified here (a note says so). Reasons name signal kinds, never the typed values."""
    from pipeline.personalise.place import place
    from pipeline.serve.server import effective_view, query_params, signals_from_query
    raw = url.strip()[:MAX_URL] if isinstance(url, str) else ""
    if "?" not in raw and "=" in raw:
        raw = "?" + raw                          # a bare query string
    ref = referrer.strip()[:MAX_URL] if isinstance(referrer, str) and referrer.strip() else None
    params = query_params(raw)
    signals, reasons = signals_from_query(params, ref, lead_known=None if params.get("lt") else False,
                                          keyword_map=keyword_map if params.get("keyword") else None)
    placed = place(signals, spec, page)
    reasons += placed["reasons"]
    interest, stage, more = effective_view(page, placed, live)
    reasons += more
    return {"interest": interest, "stage": stage, "channel": placed.get("channel"),
            "label": f"{interest} · {stage}", "reasons": reasons}


def try_result_html(r: dict, slug: str) -> str:
    """The tester's answer: the view, the reasons in plain words, a link that selects its cell."""
    items = "".join(f"<li>{escape(str(x))}</li>" for x in r.get("reasons") or [])
    href = _href(slug, r["interest"], r["stage"], None)
    return (f"<p class='wb-small'><b>This link shows: {escape(r['label'])}</b> "
            f"(<a href='{escape(href, quote=True)}' target='_self'>select this cell on the map</a>)</p>"
            f"<ul class='wb-small'>{items}</ul>")  # html-safe: label, href and reasons escaped


# ---------- mark an interest live for local testing (E1b) ----------

def apply_live(root, slug: str, interest: str, live: bool, recheck=None) -> str:
    """Write live_variants.json through set_live and log the decision (with the hash of the
    approved hook text); returns one notice line. A refusal or a failed log line writes nothing
    (a failed log undoes the write). `recheck` (no arguments; returns True when a run started)
    starts the page's re-check in the background: the set of live interests changed, so the
    views Lighthouse audited are stale."""
    import json
    from pathlib import Path
    from pipeline.decisions import append_decision
    from pipeline.personalise.live import FILE, approval_hash, set_live
    live_file = Path(root) / "data" / "pages" / slug / FILE
    try:
        was = live_file.read_bytes()
    except OSError:
        was = None
    try:
        set_live(root, slug, interest, live)
    except ValueError as e:
        return f"not run: {'mark live' if live else 'unmark'} {interest}: {e}"
    verb = "marked" if live else "unmarked"
    try:
        page = json.loads((Path(root) / "data" / "pages" / slug / "page.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        page = None
    ev = {"interest": interest, "live": live, "local_test": True, "recheck_requested": recheck is not None}
    if live:
        ev["approved_hash"] = approval_hash(page, interest)        # the hook text approved
    try:
        append_decision(Path(root) / "data" / "decisions", slug, step="variants",
                        subject=f"live:{interest}", action="mark_live" if live else "unmark_live",
                        reason=f"local test: {verb} {interest} live by the user" if live else
                        f"local test: unmarked {interest} (no longer live) by the user",
                        who="user", evidence=ev)
    except (OSError, ValueError) as e:
        try:                       # the file exactly as it was (no new hash of the current text)
            if was is None:
                live_file.unlink(missing_ok=True)
            else:
                live_file.write_bytes(was)
        except OSError:
            pass
        return f"not run: {interest} stays as it was, the decision could not be logged ({type(e).__name__}: {e})"
    note = f"{interest} is now {'live' if live else 'not live'} (local test only)."
    if recheck is not None:
        try:
            started = recheck()
        except Exception as e:     # noqa: BLE001 - a failed start is said, never a crash
            started, note = False, note + f" ({type(e).__name__}: {e})"
        note += (" The checks run again in the background." if started else
                 " The checks could not be started: use Re-run checks on this page.")
    return note

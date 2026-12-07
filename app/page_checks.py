"""Per-page checks as PR-style rows, and the page tree (Part 1 step 5, approved by the user via
Control 2026-12-02).

  check_rows(report, lighthouse_result, lighthouse_cfg) -> rows: status, what was checked, why it
      failed, evidence, round history (the auto-fixes), what happens next. Failed first, then
      not run, then score notes, then passed. Lighthouse is a row on every page.
  grouped(rows) -> the six check groups (reset checklist item 9), failed first inside each
  explain_failure(row, open_items) -> what the agents tried, why it still fails, what the user
      can do now and the one button that does it (item 12)
Read only. A check that didn't run reads "not run", never "passed".
"""
from __future__ import annotations

import re
from html import escape as _e

from app import ui
from app.patterns import LABELS

ORDER = ["fail", "not_run", "note", "pass"]
NEXT = {"fail": "The page stays held back until this passes; it waits for you if the agents "
                "couldn't fix it in their rounds.",
        "note": "Lowers the page's score; doesn't block release.",
        "not_run": "Its input was missing, so it's shown as not run and never counted as a pass.",
        "pass": "Nothing to do."}
NAMES = {"keyword_minimum": "Keyword minimum", "keyword_fit": "Keyword fit", "readability": "Readability",
         "claims_cited": "Claims cited", "facts_allowed": "Facts allowed",
         "models_offered": "Only offered study models",
         "numbers_in_facts": "Numbers in facts", "no_unsupported": "Nothing unsupported",
         "no_proof_on_page": "No proof on the page", "tone_voice": "Tone & voice",
         "du": "Du, never Sie",
         "one_primary_cta": "One clear next step", "no_pressure": "No pressure",
         "glossary": "Glossary", "no_keyword_stuffing": "No keyword stuffing",
         "keyword_placement": "Keyword placement", "page_design": "Page design",
         "headings": "Headings", "external_framing": "Outside-world framing",
         "price_label": "Price label", "links": "Links", "top_facts": "Top facts",
         "build_checks": "Build checks",
         # overview page basics (contract 2026-12-04); config/build.yaml labels win when present
         "fact_once": "Each fact said once", "hook_framing": "Hook without numbers",
         "layer_cards": "A card for every study model", "faq_answer_first": "FAQ answers first",
         "mock_honest": "Mock form says it's a test", "no_risk_stats": "No automation-risk numbers",
         "images_logged": "Every picture logged", "seo": "Basic SEO items", "lighthouse": "Lighthouse (speed, accessibility, SEO)"}


def _rounds(rep) -> list[dict]:
    r = rep.get("rounds") if isinstance(rep, dict) else None
    return [x for x in r if isinstance(x, dict)] if isinstance(r, list) else []


def _status(g: dict) -> str:
    st = g.get("status") or ("pass" if g.get("passed") else "fail")
    if st == "fail" and g.get("kind") == "score":
        return "note"
    return st if st in ORDER else "not_run"


HIST_WORD = {"fail": "fail", "not_run": "not run", "note": "score note", "pass": "pass"}


def _as_list(v) -> list:
    return [v] if isinstance(v, str) else list(v) if isinstance(v, (list, tuple)) else []


# the code checks Lighthouse feeds; not shown while it is switched off
SWITCHED_OFF = ("lighthouse", "no_layout_shift")

# checks that say "not run" only because the page has no such thing: not listed (the user,
# 2026-12-07: "remove the checks that dont run"). Any other reason for "not run" still shows.
NOTHING_TO_CHECK = {"finder_text": "the page has no finder",
                    "finder_rules": "the page has no finder",
                    "tradeoff_numbers": "no trade-off word on the page"}


def nothing_to_check(name: str, status: str, issues) -> bool:
    reason = NOTHING_TO_CHECK.get(name)
    return bool(reason) and status == "not_run" and any(reason in str(i) for i in issues or [])


def _row(name, status, checked="", why="", evidence=(), history=(), issues=()) -> dict:
    return {"name": name, "label": NAMES.get(name) or LABELS.get(name) or name.replace("_", " ").capitalize(),
            "status": status, "checked": checked, "why": why, "evidence": list(evidence),
            "history": list(history), "next": NEXT[status],
            "issues": [str(x) for x in issues if str(x).strip()] if status != "pass" else []}


def check_rows(report: dict | None, lighthouse_result, lighthouse_cfg: dict,
               recheck: dict | None = None, page_sha256: str | None = None,
               has_variants: bool = False) -> list[dict]:
    """recheck: <page>/recheck.json from 'Re-run checks on this page'. Its results replace the
    build's statuses only when it was made on this version of the page (same sha256).
    has_variants: the page has a variants block; its layout gate then always has a row (not run
    when the page was not audited on its views)."""
    rows = []
    rounds = _rounds(report)
    if not rounds:
        rows.append(_row("build_checks", "not_run", why="no build report for this page"))
    else:
        kept = report.get("passed_round") or report.get("kept_round") or len(rounds)
        kept = kept if isinstance(kept, int) and 0 < kept <= len(rounds) else len(rounds)
        gates = rounds[kept - 1].get("gates")
        if not isinstance(gates, list) or not gates:
            rows.append(_row("build_checks", "not_run",
                             why=f"round {kept} has no check results"))
        else:
            for g in gates:
                if not isinstance(g, dict) or not isinstance(g.get("name"), str):
                    continue
                name, st = g["name"], _status(g)
                hist = []
                for i, r in enumerate(rounds[:kept], 1):
                    m = next((x for x in r.get("gates") or [] if isinstance(x, dict)
                              and x.get("name") == name), None)
                    if m:
                        hist.append(f"round {i}: {HIST_WORD[_status(m)]}")
                issues = [str(x) for x in g.get("issues") or []]
                checked = str(g.get("checked") or "")
                rows.append(_row(name, st, checked="" if checked == name else checked,
                                 why="; ".join(issues) if st != "pass" else "",
                                 evidence=_as_list(g.get("hits")), history=hist, issues=issues))
            have = {r["name"] for r in rows}
            # score members (seo, readability) aren't gates: Build pages puts their status in
            # rounds[].groups[].checks[].members[]. A gate result always wins; an older report
            # without them leaves them missing, which the catalogue shows as "not run".
            for grp in rounds[kept - 1].get("groups") or []:
                for row in (grp.get("checks") or []) if isinstance(grp, dict) else []:
                    for m in (row.get("members") or []) if isinstance(row, dict) else []:
                        if (isinstance(m, dict) and isinstance(m.get("name"), str)
                                and m["name"] not in have and m.get("status") in ORDER):
                            have.add(m["name"])
                            rows.append(_row(m["name"], m["status"],
                                             why="; ".join(str(x) for x in m.get("issues") or [])
                                             if m["status"] != "pass" else "",
                                             issues=m.get("issues") or []))
            for d in rounds[kept - 1].get("diagnosis") or []:
                if (isinstance(d, dict) and d.get("kind") == "score"
                        and isinstance(d.get("name"), str) and d["name"] not in have):
                    have.add(d["name"])
                    rows.append(_row(d["name"], "note", checked="score part",
                                     why=str(d.get("cause") or "")))
    from pipeline.checks.lighthouse import check_lighthouse
    from pipeline.lighthouse import lighthouse_enabled
    on = lighthouse_enabled(lighthouse_cfg or {})   # off (the user 2026-12-07): no row at all,
    lh = check_lighthouse(lighthouse_result, lighthouse_cfg or {})   # not shown while off
    st = lh.status if lh.status in ORDER else ("pass" if lh.passed else "fail")
    if st == "fail" and lh.kind == "score":
        st = "note"
    if on:
        rows.append(_row("lighthouse", st, checked=lh.checked or "mobile + desktop",
                         why="; ".join(lh.issues) if st != "pass" else "", issues=lh.issues))
    if has_variants and on:                # a page with variations: the gate is never hidden
        from pipeline.checks.lighthouse import check_no_layout_shift
        ns = check_no_layout_shift(lighthouse_result if isinstance(lighthouse_result, dict) else None,
                                   lighthouse_cfg or {})
        # the audit decides; a not_run member the build wrote into its groups must not outvote it
        rows[:] = [r for r in rows if r["name"] != "no_layout_shift"]
        rows.append(_row("no_layout_shift", _status({"status": ns.status, "kind": ns.kind,
                                                      "passed": ns.passed}),
                         checked=ns.checked or "layout shift per view",
                         why="; ".join(ns.issues) if ns.status != "pass" else "", issues=ns.issues))
    if (isinstance(recheck, dict) and page_sha256 and recheck.get("page_sha256") == page_sha256
            and isinstance(recheck.get("checks"), list)):
        by = {r["name"]: r for r in rows}
        for c in recheck["checks"]:
            if not isinstance(c, dict) or not isinstance(c.get("name"), str):
                continue
            st = _status(c)
            old = by.get(c["name"])
            issues = [str(x) for x in c.get("issues") or []]
            new = _row(c["name"], st, checked=(old or {}).get("checked", ""),
                       why="; ".join(issues) if st != "pass" else "",
                       evidence=(old or {}).get("evidence", []),
                       history=[*(old or {}).get("history", []), f"re-check: {HIST_WORD[st]}"],
                       issues=issues)
            if old:
                rows[rows.index(old)] = new
            else:
                rows.append(new)
            by[c["name"]] = new
    if not on:                             # an older report or re-check may still carry them
        rows = [r for r in rows if r["name"] not in SWITCHED_OFF]
    rows = [r for r in rows if not nothing_to_check(r["name"], r["status"], r["issues"])]
    return sorted(rows, key=lambda r: ORDER.index(r["status"]))


# ---------- compact check views (the user 2026-12-02: "too long ... scroll forever") ----------

WORD = {"fail": "failed", "not_run": "not run", "note": "score notes", "pass": "passed"}


def summary_html(rows: list[dict]) -> str:
    n = {k: sum(r["status"] == k for r in rows) for k in ORDER}
    failed = [r["label"] for r in rows if r["status"] == "fail"]
    parts = [f"<span>{ui.check_tag_html(k)} <b>{n[k]} {WORD[k]}</b>"  # html-safe: counts and fixed words
             + (f": {_e(', '.join(failed))}" if k == "fail" and failed else "") + "</span>"
             for k in ORDER if n[k]]
    return "<div class='wb-checksum'>" + "".join(parts) + "</div>"


def overview_html(groups: list[dict]) -> str:
    """Every check that ran, per group, with its state; failed first (grouped() sorts). The
    user 2026-12-03: "i dont see an overview of checks ran on the page and their state"."""
    cols = []
    for g in groups:
        rows = "".join(f"<li>{ui.check_tag_html(r['status'])} {_e(r.get('label') or r['name'])}</li>"
                       for r in g["rows"])
        cols.append(f"<div><h4>{_e(g['group'])}</h4><ul>{rows}</ul></div>")  # html-safe: rows is built above with _e
    return "<div class='wb-checks-all'>" + "".join(cols) + "</div>"


_SID = re.compile(r"^(s\d+):\s*(.*)$", re.S)
_QUOTED = re.compile(r"^(.*?):\s*'(.+)'$", re.S)
_JUDGE = re.compile(r"^(.*?)\s*\(judge\):\s*'(.+?)'\s+[–-]\s+(.+)$", re.S)
_JUDGE_ONLY = re.compile(r"^(.*?)\s*\(judge\):\s*'(.+)'$", re.S)
_PARTLY = re.compile(r"^(partly|unsupported)\s*\((.*)\)$", re.S)


def finding(issue: str, sentences: dict) -> tuple[str | None, str]:
    """(the page sentence it is about, or None; the fix in one short line). A sentence id is
    replaced by the sentence itself; an id we can't resolve is never shown on its own."""
    t = " ".join(str(issue or "").split())
    m = _JUDGE.match(t)
    if m:
        return m.group(2), m.group(3)
    m = _JUDGE_ONLY.match(t)
    if m:
        return m.group(2), f"{m.group(1) or 'The judge'} flags this sentence"
    quote, msg = None, t
    m = _SID.match(t)
    if m:
        quote, msg = sentences.get(m.group(1)), m.group(2)
    m = _QUOTED.match(msg)
    if m:
        msg, quote = m.group(1), m.group(2)
    m = _PARTLY.match(msg)
    if m:
        msg = ("only partly backed: " if m.group(1) == "partly" else "not backed: ") + m.group(2)
    return quote, msg


def finding_label(issue: str) -> str:
    """'Fix (Style guide)' only when the judge proposes a fix; else 'Problem' (a diagnosis)."""
    t = " ".join(str(issue or "").split())
    m = _JUDGE.match(t)
    if m:
        return f"Fix ({m.group(1)})" if m.group(1) else "Fix"
    m = _JUDGE_ONLY.match(t)
    if m and m.group(1):
        return f"Problem ({m.group(1)})"
    return "Problem"


_STARTS = r"s\d+:|[A-ZÄÖÜ][\w ]* \(judge\):|keyword '|top fact|outside-world|number\(s\)"


def findings(row: dict) -> list[str]:
    """One finding per issue; an old run-on 'why' is split at each sentence id."""
    issues = [str(x) for x in row.get("issues") or [] if str(x).strip()]
    if issues:
        return issues
    why = str(row.get("why") or "").strip()
    return [x for x in re.split(rf";\s+(?={_STARTS})", why) if x.strip()] if why else []


def findings_html(row: dict, sentences: dict, shown: int | None = 3) -> str:
    def li(issue):
        q, fix = finding(issue, sentences)
        return ("<li>" + (f"„{_e(q)}“<br>" if q else "")
                + f"<span class='wb-fix'>{_e(finding_label(issue))}: {_e(fix)}</span></li>")
    items = findings(row)
    head, rest = (items, []) if shown is None else (items[:shown], items[shown:])
    out = "<ul class='wb-findings'>" + "".join(li(i) for i in head) + "</ul>"
    if rest:
        out += (f"<details class='wb-more'><summary>Show {len(rest)} more</summary>"
                "<ul class='wb-findings'>" + "".join(li(i) for i in rest) + "</ul></details>")
    return out


def rows_html(rows: list[dict], sentences: dict | None = None) -> str:
    """Passed rows on one line; other rows list their findings; Rounds only after more than
    one round (the user on 8501, 2026-12-03)."""
    sentences = sentences or {}
    rounds = any(len(r.get("history") or []) > 1 for r in rows)
    cols = 3 + rounds
    body = []
    for r in rows:
        meta = " · ".join(t for t in (r.get("line"), r.get("checked")) if t)
        if r["status"] == "pass":
            body.append(f"<tr><td>{ui.check_tag_html('pass')}</td><td colspan='{cols - 1}'>"  # html-safe: a number
                        f"<b>{_e(r['label'])}</b>"
                        + (f" <span class='wb-checked'>{_e(meta)}</span>" if meta else "")
                        + "</td></tr>")
            continue
        body.append(f"<tr><td>{ui.check_tag_html(r['status'])}</td><td><b>{_e(r['label'])}</b>"
                    + (f"<br><span class='wb-checked'>{_e(meta)}</span>" if meta else "")
                    + f"</td><td>{findings_html(r, sentences)}</td>"
                    + (f"<td class='wb-checked'>{_e(' · '.join(r.get('history') or []))}</td>"
                       if rounds else "") + "</tr>")
    return ("<table class='wb-pages'><tr><th></th><th>Check</th><th>Why</th>"
            + ("<th>Rounds</th>" if rounds else "") + "</tr>" + "".join(body) + "</table>")



# ---------- groups and the three lines per failed check (reset checklist 9, 12, 15) ----------

GROUP_ORDER = ["Facts & trust", "Tone & voice", "Readability", "SEO & keywords",
               "Structure & next step", "Performance"]
GROUP_OF = {
    **dict.fromkeys(["claims_cited", "facts_allowed", "models_offered", "numbers_in_facts", "no_unsupported",
                     "no_proof_on_page", "top_facts", "price_label", "external_framing", "support",
                     "fact_once", "mock_honest", "no_risk_stats"], "Facts & trust"),
    **dict.fromkeys(["du", "no_pressure", "glossary", "tone_voice", "style_guide_fit",
                     "hook_framing"],
                    "Tone & voice"),
    **dict.fromkeys(["readability", "refinement"], "Readability"),
    **dict.fromkeys(["keyword_minimum", "keyword_fit", "keyword_placement",
                     "no_keyword_stuffing", "seo", "keywords"], "SEO & keywords"),
    **dict.fromkeys(["headings", "one_primary_cta", "page_design", "links", "coverage",
                     "sections", "layer_cards", "faq_answer_first", "images_logged"],
                    "Structure & next step"),
    "lighthouse": "Performance",
}


def grouped(rows: list[dict], group_of: dict | None = None,
            order: list[str] | None = None) -> list[dict]:
    """[{group, rows (failed first), failed, not_run, notes, passed}] in the config's group
    order (GROUP_ORDER without config); a check no group knows goes to 'Other checks', never
    dropped."""
    group_of = group_of or GROUP_OF
    out: dict[str, list] = {}
    for r in rows:
        out.setdefault(group_of.get(r["name"], "Other checks"), []).append(r)
    order = list(order or GROUP_ORDER) + ["Other checks"]
    return [{"group": g, "rows": sorted(out[g], key=lambda r: ORDER.index(r["status"])),
             **{k: sum(r["status"] == st for r in out[g])
                for k, st in (("failed", "fail"), ("not_run", "not_run"), ("notes", "note"),
                              ("passed", "pass"))}}
            for g in order if g in out]


BUTTON_TEXT = {"improve": "Improve with the agent", "rebuild": "Rebuild this page",
               "recheck": "Re-run checks on this page", "decide": "Decide above"}
_DO = {"Facts & trust": ("Give the agents a source for it (paste the IU page that shows it in "
                         "the chat), or accept it as a gap.", "improve"),
       "Tone & voice": ("Rebuild the page: the writer starts again from the style guide.",
                        "rebuild"),
       "Readability": ("Rebuild the page: the reviser shortens sentences by the style guide.",
                       "rebuild"),
       "SEO & keywords": ("Tell the agent which search phrase matters most and where; it "
                          "rewrites with that.", "improve"),
       "Structure & next step": ("Tell the agent what the page should lead to; it restructures.",
                                 "improve"),
       "Performance": ("Run the checks again; Lighthouse audits the page as it is now.",
                       "recheck"),
       "Other checks": ("Tell the agent what should change.", "improve")}


FACT_KINDS = {"top_fact_gap", "unresolved_conflict", "release_blocked"}


def fact_items(open_items: list[dict]) -> bool:
    """Is one of the open items about facts? Only then does a fact check point to it."""
    return any(e.get("exception_kind") in FACT_KINDS for e in open_items or [])


def explain_failure(r: dict, open_items: bool, group_of: dict | None = None) -> dict:
    """What the agents tried · why it still fails · what the user can do now + the one button.
    Only from the report: tries from the round history, the reason from the check's issues."""
    group = (group_of or GROUP_OF).get(r["name"], "Other checks")
    rounds = [h for h in r.get("history") or [] if h.startswith("round ")]
    if r["status"] == "not_run":
        return {"tried": "The check couldn't run.",
                "why": r.get("why") or "Its input is missing.",
                "do": "Run the checks again once the input exists.", "button": "recheck"}
    tried = (f"Checked in {len(rounds)} rounds ({'; '.join(rounds)}); it failed in each."
             if len(rounds) > 1 else f"Checked in {rounds[0]}; it failed." if rounds else
             "The round history is not recorded for this check.")
    why = r.get("why") or "No reason was recorded."
    if group == "Facts & trust" and open_items:
        return {"tried": tried, "why": why, "button": "decide",
                "do": "Decide on the open item at the top of this page (add proof or accept "
                      "the gap)."}
    do, button = _DO.get(group, _DO["Other checks"])
    return {"tried": tried, "why": why, "do": do, "button": button}


# ---------- open checks from the build report (Build pages, 2026-12-03) ----------
# The report's open_checks name the action per check (config/build.yaml check_fixes); the app
# only renders it. Every button here has a handler in app/main.py (_open_action).
ACTIONS = {"upload_source", "accept_gap", "accept_keyword_skip", "accept_readability",
           "rebuild", "edit_rule", "run_keywords", "run_lighthouse", "open_facts", "report_bug"}


def explain_open(item: dict) -> dict:
    """The three lines + the one button for an open check, from the report alone."""
    tries = [t for t in item.get("tried") or [] if isinstance(t, dict)]
    parts = []
    for t in tries:
        who = f" ({t['agent']})" if t.get("agent") else ""
        what = (f"{t.get('status')}, {t.get('issues')} issue(s)" if "issues" in t
                else f"score {t.get('score')}")
        parts.append(f"round {t.get('round')}{who}: {what}")
    tried = ("; ".join(parts) + (f". Change: {item['changed']}." if item.get("changed") else ".")
             if parts else "No round tried it.")
    why = str(item.get("why_not_fixed") or "No reason was recorded.")
    why = why[:1].upper() + why[1:]
    act = item.get("user_action") if isinstance(item.get("user_action"), dict) else {}
    button, label = act.get("button"), act.get("label")
    if item.get("owner") == "pipeline_error":
        return {"tried": tried, "why": why, "button": "rebuild", "label": "Rebuild this page",
                "do": "This is a pipeline error, not yours: the agents should have fixed it. "
                      "Rebuild the page.", "also": []}
    if button not in ACTIONS:
        button, label = "rebuild", "Rebuild this page"
    also = [a for a in item.get("also") or []
            if isinstance(a, dict) and a.get("button") in ACTIONS and a.get("button") != button]
    return {"tried": tried, "why": why, "do": label or BUTTON_TEXT["rebuild"],
            "button": button, "label": label or BUTTON_TEXT["rebuild"], "also": also}


def merge_open(rows: list[dict], items) -> list[dict]:
    """Attach each open check to its row ('open'); an open check without a row gets one, so
    nothing the build left open is hidden. Junk in the report changes nothing."""
    items = [i for i in items if isinstance(i, dict) and i.get("name")] \
        if isinstance(items, list) else []
    if not items:
        return rows
    out = [dict(r) for r in rows]
    by = {r["name"]: r for r in out}
    seen = set()
    for i in items:
        if i["name"] in seen:                # the same check twice: the first one counts
            continue
        seen.add(i["name"])
        if i["name"] in by:
            by[i["name"]]["open"] = i
            if by[i["name"]]["status"] not in ("fail", "not_run"):
                by[i["name"]]["status"] = i.get("status") if i.get("status") in ("fail", "not_run") else "fail"
        else:
            r = _row(i["name"], i.get("status") if i.get("status") in ("fail", "not_run") else "fail",
                     why=str(i.get("why_not_fixed") or ""))
            r["open"] = i
            out.append(r)
            by[i["name"]] = r
    return out


def heading_line(report) -> str | None:
    """The page's H1 and its subline (level · degree) from the report."""
    h = (report or {}).get("h1") if isinstance(report, dict) else None
    if not isinstance(h, dict) or not h.get("h1"):
        return None
    sub = h.get("subline") or (report or {}).get("h1_subline")
    return f"{h['h1']} · {sub}" if sub else str(h["h1"])


def bug_text(item: dict, page_id: str) -> str:
    """The issue for the pipeline team, from the report alone (the user copies it)."""
    x = explain_open(item)
    return (f"Page: {page_id}\nCheck: {item.get('name')} ({item.get('status')})\n"
            f"Owner: {item.get('owner')}\nTried: {x['tried']}\nWhy it still fails: {x['why']}")


# ---------- one line + Read more (Phase B part 2; the user's decision 1, 2026-12-03) ----------
# Rows come from Build pages' check catalogue, config/build.yaml `checks`: one entry per Workbench
# row {label, group, members: [code checks], ui_line, threshold, pass_example, fail_example,
# owner, hidden_unless_fail}. check_groups[].checks lists row keys. Code checks keep their own
# names for actions (check_fixes, open_checks, accepts). No catalogue = the code names and no
# explanation: nothing is invented here.

def _catalogue(cfg) -> dict:
    c = cfg.get("checks") if isinstance(cfg, dict) else None
    out = {}
    for key, e in (c.items() if isinstance(c, dict) else []):
        if not isinstance(e, dict):
            continue
        m = e.get("members", [key])
        members = [x for x in m if isinstance(x, str)] if isinstance(m, list) else []
        if members:
            out[key] = {**e, "members": members}
    return out


def row_of(cfg) -> dict:
    """{code check: catalogue row key}."""
    out = {}
    for key, e in _catalogue(cfg).items():
        for m in e["members"]:
            out.setdefault(m, key)           # a check listed twice stays in its first row
    return out


def check_ui(cfg) -> dict:
    """{row key: {name, line, explain, pass_example, fail_example}} for rows with a label."""
    return {key: {"name": str(e["label"]), "line": str(e.get("ui_line") or ""),
                  "explain": str(e.get("threshold") or ""),
                  "pass_example": str(e.get("pass_example") or ""),
                  "fail_example": str(e.get("fail_example") or "")}
            for key, e in _catalogue(cfg).items() if e.get("label")}


def group_map(cfg) -> dict:
    """{code check or row key: group label} from check_groups (which list row keys); GROUP_OF
    fills in names the config doesn't know, so old reports keep their groups."""
    gs = cfg.get("check_groups") if isinstance(cfg, dict) else None
    cat = _catalogue(cfg)
    out = {}
    for g in gs if isinstance(gs, list) else []:
        if not isinstance(g, dict) or not g.get("label"):
            continue
        for c in g.get("checks") or []:
            if isinstance(c, str):
                out[c] = g["label"]
                for m in (cat.get(c) or {}).get("members", []):
                    out.setdefault(m, g["label"])
    return {**GROUP_OF, **out}


def group_order(cfg) -> list[str]:
    gs = cfg.get("check_groups") if isinstance(cfg, dict) else None
    labels = [g["label"] for g in gs if isinstance(g, dict) and g.get("label")] \
        if isinstance(gs, list) else []
    return labels or GROUP_ORDER


_EMPTY_UI = {"line": "", "explain": "", "pass_example": "", "fail_example": ""}


def collapse(rows: list[dict], cfg) -> list[dict]:
    """One row per catalogue row: worst member status; the member with an open check (else the
    worst member) gives the row its code name, so every action stays keyed by the code check.
    'parts' lists each member's status. A hidden_unless_fail row shows only when not passing.
    Checks outside the catalogue stay as they are."""
    cat, ui_text, where = _catalogue(cfg), check_ui(cfg), row_of(cfg)
    if any(r["name"] == "build_checks" for r in rows):
        return [{**r, **_EMPTY_UI, "parts": []} for r in rows]   # no report: nothing to collapse
    out, done = [], set()
    for r in rows:
        key = where.get(r["name"])
        if key is None:
            out.append({**r, **_EMPTY_UI, "parts": []})
            continue
        if key in done:
            continue
        done.add(key)
        ms = [m for m in rows if where.get(m["name"]) == key]
        have = {m["name"] for m in ms}
        ms += [_row(n, "not_run", why="not run: no result for this part")      # missing = not run
               for n in cat[key]["members"] if n not in have and where.get(n) == key]
        worst = min(ms, key=lambda m: ORDER.index(m["status"]))
        opened = [m for m in ms if isinstance(m.get("open"), dict)]
        lead = opened[0] if opened else worst
        if cat[key].get("hidden_unless_fail") and worst["status"] == "pass":
            continue
        u = ui_text.get(key) or {}
        why = "; ".join([lead["why"]] * bool(lead.get("why")) + [
            m["why"] for m in ms if m is not lead and m["status"] != "pass" and m.get("why")])
        issues = [i for m in [lead] + [m for m in ms if m is not lead and m["status"] != "pass"]
                  for i in findings(m)]
        checked = " · ".join(m["checked"] for m in ms if m.get("checked"))
        out.append({**lead, "status": worst["status"], "row": key, "more_open": opened[1:],
                    "issues": issues,
                    "checked": checked if len(ms) > 1 else lead.get("checked", ""), "label": u.get("name") or lead["label"], "why": why or lead["why"],
                    **{k: u.get(k, "") for k in _EMPTY_UI},
                    "parts": [(m["label"], m["status"]) for m in ms] if len(ms) > 1 else []})
    return out


def reason(text: str, max_words: int = 20) -> str:
    """The first sentence, at most ~20 words (R6); the full text stays under Read more."""
    t = " ".join(str(text or "").split())
    if not t:
        return ""
    t = re.split(r"(?<=[.?!])\s+(?=[A-ZÄÖÜ])", t, maxsplit=1)[0]   # never after "e.g." or "2.5"
    words = t.split()
    return t if len(words) <= max_words else " ".join(words[:max_words]) + " …"


def read_more_html(row: dict, x: dict, keywords: list | None = None,
                   sentences: dict | None = None) -> str:
    """R4: one Read more, nothing nested inside it. Everything is escaped text."""
    parts = [("What the agents tried", x.get("tried")), ("Why it still fails", x.get("why")),
             ("What the button does", x.get("do"))]
    if keywords:
        parts.append(("Missing keywords", " · ".join(
            f"{k['keyword']}" + (f" ({k['why']})" if k.get("why") else "")
            for k in keywords if isinstance(k, dict) and k.get("keyword"))))
    measures = " ".join(t for t in (row.get("line"), row.get("explain")) if t)
    if measures:
        parts.append(("What this check measures", measures))
    parts += [("Passes when", row.get("pass_example")), ("Fails when", row.get("fail_example"))]
    if row.get("parts"):
        word = {"fail": "failed", "not_run": "not run", "note": "score note", "pass": "passed"}
        parts.append(("Parts", " · ".join(f"{n}: {word.get(st, st)}" for n, st in row["parts"])))
    body = "".join(f"<dt>{_e(a)}</dt><dd>{_e(str(b))}</dd>" for a, b in parts if b)
    if findings(row):                      # one finding per line, the page sentence quoted
        body = ("<dt>What the check found</dt><dd>" + findings_html(row, sentences or {}, None)
                + "</dd>" + body)
    return ("<details class='wb-more'><summary>Read more</summary>"  # html-safe: body is built above with _e
            f"<dl class='wb-check'>{body}</dl></details>")


def page_sentence(status: str, open_items: int, needs: int, score, target, built,
                  blockers: list[str] | None = None) -> str:
    """The page view's one header sentence (design doc §2 "What we drop"): its status tag, what
    needs the user, the score with its target (R6) and when it was built. Escaped html."""
    def num(x):
        return f"{x:.1f}".removesuffix(".0")
    who = [f"{n} {w}{'s' if n != 1 else ''}" for n, w in ((open_items, "decision"), (needs, "check")) if n]
    total = (open_items or 0) + (needs or 0)
    parts = [f"{' and '.join(who)} need{'s' if total == 1 else ''} you" if who else "nothing needs you"]
    is_num = isinstance(score, (int, float)) and not isinstance(score, bool)
    if status == "held back" and blockers:
        # lead with what holds the page back; the score is only a small second line
        parts = [f"Held back {held_by(blockers)}"] + parts
        if built:
            parts.append(f"built {built}")
        return (f"<p class='wb-small'>{ui.page_tag_html(status, open_items)} "
                f"{_e(' · '.join(parts))}</p>"
                + (f"<p class='wb-checked wb-score-line'>{_e(f'Score {num(score)} · {SCORE_NOTE}')}</p>"
                   if is_num else ""))
    if is_num:
        t = num(target) if isinstance(target, (int, float)) and not isinstance(target, bool) else "unknown"
        parts.append(f"score {num(score)} (target {t})")
    if built:
        parts.append(f"built {built}")
    return (f"<p class='wb-small'>{ui.page_tag_html(status, open_items)} "
            f"{_e(' · '.join(parts))}</p>")



# ---------- lead with checks (the user, 2026-12-03: "Yes, lead with checks") ----------

SCORE_NOTE = "picks the best draft, never releases a page alone"


def blocking_labels(report, cfg) -> list[str]:
    """The checks that hold the page back: failed gates of the kept round, by their catalogue
    row label (code name when the catalogue lacks them), in report order, each once."""
    rounds = _rounds(report)
    if not rounds:
        return []
    kept = report.get("passed_round") or report.get("kept_round") or len(rounds)
    kept = kept if isinstance(kept, int) and 0 < kept <= len(rounds) else len(rounds)
    where, ui_text = row_of(cfg), check_ui(cfg)
    out = []
    for g in rounds[kept - 1].get("gates") or []:
        if (isinstance(g, dict) and isinstance(g.get("name"), str) and g.get("kind") != "score"
                and _status(g) == "fail"):
            key = where.get(g["name"])
            label = (ui_text.get(key) or {}).get("name") if key else None
            label = label or NAMES.get(g["name"]) or g["name"].replace("_", " ").capitalize()
            if label not in out:
                out.append(label)
    return out


def held_by(blockers: list[str]) -> str:
    n = len(blockers)
    return f"by {n} check{'s' if n != 1 else ''}: {', '.join(blockers)}"

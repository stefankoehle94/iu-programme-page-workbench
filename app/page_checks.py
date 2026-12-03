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

from html import escape as _e

from app.patterns import LABELS

ORDER = ["fail", "not_run", "note", "pass"]
NEXT = {"fail": "The page stays held back until this passes; it waits for you if the agents "
                "couldn't fix it in their rounds.",
        "note": "Lowers the page's score; doesn't block release.",
        "not_run": "Its input was missing, so it's shown as not run and never counted as a pass.",
        "pass": "Nothing to do."}
NAMES = {"keyword_minimum": "Keyword minimum", "keyword_fit": "Keyword fit", "readability": "Readability",
         "claims_cited": "Claims cited", "facts_allowed": "Facts allowed",
         "numbers_in_facts": "Numbers in facts", "no_unsupported": "Nothing unsupported",
         "no_proof_on_page": "No proof on the page", "tone_voice": "Tone & voice",
         "du": "Du, never Sie",
         "one_primary_cta": "One clear next step", "no_pressure": "No pressure",
         "glossary": "Glossary", "no_keyword_stuffing": "No keyword stuffing",
         "keyword_placement": "Keyword placement", "page_design": "Page design",
         "headings": "Headings", "external_framing": "Outside-world framing",
         "price_label": "Price label", "links": "Links", "top_facts": "Top facts",
         "build_checks": "Build checks", "lighthouse": "Lighthouse (speed, accessibility, SEO)"}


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


def _row(name, status, checked="", why="", evidence=(), history=()) -> dict:
    return {"name": name, "label": NAMES.get(name) or LABELS.get(name) or name.replace("_", " "),
            "status": status, "checked": checked, "why": why, "evidence": list(evidence),
            "history": list(history), "next": NEXT[status]}


def check_rows(report: dict | None, lighthouse_result, lighthouse_cfg: dict,
               recheck: dict | None = None, page_sha256: str | None = None) -> list[dict]:
    """recheck: <page>/recheck.json from 'Re-run checks on this page'. Its results replace the
    build's statuses only when it was made on this version of the page (same sha256)."""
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
                                 evidence=_as_list(g.get("hits")), history=hist))
            have = {r["name"] for r in rows}
            for d in rounds[kept - 1].get("diagnosis") or []:
                if (isinstance(d, dict) and d.get("kind") == "score"
                        and isinstance(d.get("name"), str) and d["name"] not in have):
                    have.add(d["name"])
                    rows.append(_row(d["name"], "note", checked="score part",
                                     why=str(d.get("cause") or "")))
    from pipeline.checks.lighthouse import check_lighthouse
    lh = check_lighthouse(lighthouse_result, lighthouse_cfg or {})
    st = lh.status if lh.status in ORDER else ("pass" if lh.passed else "fail")
    if st == "fail" and lh.kind == "score":
        st = "note"
    rows.append(_row("lighthouse", st, checked=lh.checked or "mobile + desktop",
                     why="; ".join(lh.issues) if st != "pass" else ""))
    if (isinstance(recheck, dict) and page_sha256 and recheck.get("page_sha256") == page_sha256
            and isinstance(recheck.get("checks"), list)):
        by = {r["name"]: r for r in rows}
        for c in recheck["checks"]:
            if not isinstance(c, dict) or not isinstance(c.get("name"), str):
                continue
            st = _status(c)
            old = by.get(c["name"])
            issues = "; ".join(str(x) for x in c.get("issues") or [])
            new = _row(c["name"], st, checked=(old or {}).get("checked", ""),
                       why=issues if st != "pass" else "",
                       evidence=(old or {}).get("evidence", []),
                       history=[*(old or {}).get("history", []), f"re-check: {HIST_WORD[st]}"])
            if old:
                rows[rows.index(old)] = new
            else:
                rows.append(new)
            by[c["name"]] = new
    return sorted(rows, key=lambda r: ORDER.index(r["status"]))


# ---------- compact check views (the user 2026-12-02: "too long ... scroll forever") ----------

WORD = {"fail": "failed", "not_run": "not run", "note": "score notes", "pass": "passed"}
ICONS = {"fail": "✕", "not_run": "○", "note": "!", "pass": "✓"}


def summary_html(rows: list[dict]) -> str:
    n = {k: sum(r["status"] == k for r in rows) for k in ORDER}
    failed = [r["label"] for r in rows if r["status"] == "fail"]
    parts = [f"<span><b>{ICONS[k]} {n[k]} {WORD[k]}</b>"
             + (f": {_e(', '.join(failed))}" if k == "fail" and failed else "") + "</span>"
             for k in ORDER if n[k]]
    return "<div class='wb-checksum'>" + "".join(parts) + "</div>"


def rows_html(rows: list[dict]) -> str:
    body = "".join(
        f"<tr><td>{ICONS[r['status']]}</td><td><b>{_e(r['label'])}</b>"
        + (f"<br><span class='wb-checked'>{_e(r['checked'])}</span>" if r["checked"] else "")
        + f"</td><td>{_e(r['why'] or ('—' if r['status'] == 'pass' else ''))}</td>"
        f"<td class='wb-checked'>{_e(' · '.join(r['history']))}</td></tr>" for r in rows)
    return ("<table class='wb-pages'><tr><th></th><th>Check</th><th>Why</th><th>Rounds</th></tr>"
            + body + "</table>")



# ---------- groups and the three lines per failed check (reset checklist 9, 12, 15) ----------

GROUP_ORDER = ["Facts & trust", "Tone & voice", "Readability", "SEO & keywords",
               "Structure & next step", "Performance"]
GROUP_OF = {
    **dict.fromkeys(["claims_cited", "facts_allowed", "numbers_in_facts", "no_unsupported",
                     "no_proof_on_page", "top_facts", "price_label", "external_framing", "support"], "Facts & trust"),
    **dict.fromkeys(["du", "no_pressure", "glossary", "tone_voice", "style_guide_fit"],
                    "Tone & voice"),
    **dict.fromkeys(["readability", "refinement"], "Readability"),
    **dict.fromkeys(["keyword_minimum", "keyword_fit", "keyword_placement",
                     "no_keyword_stuffing", "seo", "keywords"], "SEO & keywords"),
    **dict.fromkeys(["headings", "one_primary_cta", "page_design", "links", "coverage",
                     "sections"], "Structure & next step"),
    "lighthouse": "Performance",
}


def grouped(rows: list[dict]) -> list[dict]:
    """[{group, rows (failed first), failed, not_run, notes, passed}] in GROUP_ORDER; a check
    no group knows goes to 'Other checks', never dropped."""
    out: dict[str, list] = {}
    for r in rows:
        out.setdefault(GROUP_OF.get(r["name"], "Other checks"), []).append(r)
    order = GROUP_ORDER + ["Other checks"]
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


def explain_failure(r: dict, open_items: bool) -> dict:
    """What the agents tried · why it still fails · what the user can do now + the one button.
    Only from the report: tries from the round history, the reason from the check's issues."""
    group = GROUP_OF.get(r["name"], "Other checks")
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
    do, button = _DO[group]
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

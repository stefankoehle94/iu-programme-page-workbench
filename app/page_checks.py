"""Per-page checks as PR-style rows, and the page tree (Part 1 step 5, approved by the user via
Control 2026-12-02).

  check_rows(report, lighthouse_result, lighthouse_cfg) -> rows: status, what was checked, why it
      failed, evidence, round history (the auto-fixes), what happens next. Failed first, then
      not run, then score notes, then passed. Lighthouse is a row on every page.
  tree_nodes(page_rows) -> programmes -> overview -> study models -> sub-pages; a programme node
      carries only an aggregate ("2 of 4 pages blocked").
Read only. A check that didn't run reads "not run", never "passed".
"""
from __future__ import annotations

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


BLOCKED = {"held back", "status unknown"}


def _parent_scope(scope: str) -> str | None:
    return scope.rsplit("/", 1)[0] if "/" in scope else None


def tree_nodes(page_rows: list[dict]) -> list[dict]:
    progs: dict[str, dict] = {}
    for r in page_rows:
        progs.setdefault(r["programme"], {"programme": r["programme"], "name": r["programme_name"],
                                          "rows": []})["rows"].append(r)
    out = []
    for p in progs.values():
        rows = p.pop("rows")
        nodes = {r["page_id"]: {**r, "children": []} for r in rows}
        by_scope = {(r["scope"]): r["page_id"] for r in rows if r["page_type"] != "overview"}
        top = next((r["page_id"] for r in rows if r["page_type"] == "overview"), None)
        roots = []
        for r in rows:
            n = nodes[r["page_id"]]
            if r["page_id"] == top:
                roots.append(n)
                continue
            parent = by_scope.get(_parent_scope(r["scope"])) if _parent_scope(r["scope"]) else top
            parent = parent if parent in nodes else top
            (nodes[parent]["children"] if parent else roots).append(n)
        live = [r for r in rows if r["status"] != "removed"]
        blocked = [r for r in live if r["status"] in BLOCKED or r["open_items"]]
        p["summary"] = (f"{len(blocked)} of {len(live)} pages blocked" if blocked
                        else "all released" if live and all(r["status"] in ("released", "published (local)")
                                                            for r in live)
                        else f"{len(live)} pages, none blocked")
        p["children"] = roots
        out.append(p)
    return out


# ---------- the tree as left navigation (plain links; only the open programme unfolds) ----------

from html import escape as _e  # noqa: E402
from urllib.parse import quote as _q  # noqa: E402

STATE_CLASS = {"held back": "bad", "status unknown": "bad", "not built": "nb",
               "removed": "nb", "waits for your decision": "nb"}


def _link(prog: str, pid: str | None = None) -> str:
    return (f"?screen=workspace&amp;page={_e(_q(prog, safe=''))}"
            + (f"&amp;pid={_e(_q(pid, safe=''))}" if pid else ""))


def _add(text: str, prog: str, parent: str | None, depth: int) -> str:
    href = f"?screen=pages&amp;ask=new&amp;programme={_e(_q(prog, safe=''))}" + (
        f"&amp;parent={_e(_q(parent, safe=''))}" if parent else "")
    return (f"<a class='wb-tadd' style='padding-left:{8 + 16 * depth}px' href='{href}' "
            f"target='_self'>{_e(text)}</a>")


def _node(n: dict, prog: str, pid: str | None, depth: int) -> str:
    cur = n["page_id"] == pid
    st = "1 open item" if len(n["open_items"]) == 1 else (
        f"{len(n['open_items'])} open items" if n["open_items"] else n["status"])
    cls = "bad" if n["open_items"] else STATE_CLASS.get(n["status"], "ok")
    out = [f"<a class='wb-tnode{' wb-tnode-on' if cur else ''}' style='padding-left:{8 + 16 * depth}px'"
           f" href='{_link(prog, n['page_id'])}' target='_self'{' aria-current=page' if cur else ''}>"
           f"<span>{_e(n['label'])}</span><span class='wb-t-{cls}'>{_e(st)}</span></a>"]
    for c in n["children"]:
        out.append(_node(c, prog, pid, depth + 1))
    if cur and n["page_type"] != "overview" and n["status"] != "removed":
        out.append(_add(f"+ Add sub-page under {n['label']}", prog, n["page_id"], depth + 1))
    return "".join(out)


def tree_html(nodes: list[dict], programme: str | None, pid: str | None) -> str:
    out = ["<nav class='wb-tree'>"]
    for p in nodes:
        open_ = p["programme"] == programme
        cls = "ok" if p["summary"] == "all released" else "bad" if "blocked" in p["summary"] else "nb"
        out.append(f"<a class='wb-tprog{' wb-tnode-on' if open_ and not pid else ''}' "
                   f"href='{_link(p['programme'])}' target='_self'>"
                   f"<span>{'▾' if open_ else '▸'} {_e(p['name'])}</span>"
                   f"<span class='wb-t-{cls}'>{_e(p['summary'])}</span></a>")
        if open_:
            for n in p["children"]:
                out.append(_node(n, p["programme"], pid, 1))
            out.append(_add(f"+ Add page under {p['name']}", p["programme"], None, 1))
    out.append("<a class='wb-tadd' href='?screen=pages&amp;ask=new' target='_self'>+ Add programme</a>")
    return "".join(out) + "</nav>"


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


def preview_checks(results: list, page_type: str) -> list:
    """The preview bar's results for one page. Its keyword check uses the programme's keyword
    list, which only fits the overview page; on other pages it reads 'not run' and points to
    the page's own keyword check, so the screen never shows two answers."""
    if page_type == "overview":
        return results
    from pipeline.checks.text import not_run
    return [not_run("keywords", "score", "checked against this page's own keyword set: see "
                    "'Checks on this page'", {"keywords": "page"}) if r.name == "keywords"
            else r for r in results]

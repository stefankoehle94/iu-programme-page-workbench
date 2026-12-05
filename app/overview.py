"""Overview across all programmes (v3, the user 2026-12-02: "Yes, build v3"). Agents build and
maintain the pages; this screen shows what they did and what waits for the user.

  programme_summary(prog, root) -> counts, open exceptions, held-back pages, last run, state
  totals(summaries) -> sums
  waits_across(summaries) -> cards; the same missing top fact in several programmes = one card
  budget(root) -> keyword spend vs cap (None = ledger missing, never 0), cached model answers
  activity(progs, root) -> newest first: builds per programme, exceptions, the user's actions
Read only.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app import exception_view, page_checks, page_picker, review, ui

ROOT = Path(__file__).resolve().parent.parent


def _t(s) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log(slug: str, root: Path) -> tuple[list[dict], bool]:
    """(entries, broken). A broken log is never read as 'nothing open'."""
    from pipeline.decisions import load_decisions_safe
    log, broken = load_decisions_safe(root / "data" / "decisions", slug)
    if log is None or broken or not all(isinstance(d, dict) for d in log):
        return [], True
    return log, False


def _names_page(e: dict, page: dict) -> bool:
    """Does this open exception already speak for this held page? Named in evidence.request_id
    or evidence.page, or a
    write-step exception without a page name, which is about the overview page."""
    ev = e.get("evidence") or {}
    if ev.get("request_id"):                      # Page builder contract 2026-12-02
        return ev["request_id"] == page.get("request_id")
    if ev.get("page"):
        return ev["page"] == page["key"]
    return e.get("step") == "write" and page["page_type"] == "overview"


def programme_summary(prog: dict, root=ROOT) -> dict:
    from pipeline.build.request import load_page_types
    from pipeline.decisions import open_exceptions
    root, slug = Path(root), prog["slug"]
    try:
        page_types = load_page_types(root)
    except (OSError, yaml.YAMLError):
        page_types = None
    pages = page_picker.our_pages(slug, root, None, [], page_types)
    live = [p for p in pages if p.get("switch") != "off"]
    built = [p for p in live if p["built"]]
    released = [p for p in built if p.get("status") == "auto_released"]
    held = [p for p in built if p.get("status") != "auto_released"]
    log, broken = _log(slug, root)
    raw = open_exceptions(log)
    exc = exception_view.merge_causes(raw)
    held_cards = [p for p in held if not any(_names_page(e, p) for e in raw)]
    times = [t for t in (_t(d.get("at")) for d in log if d.get("who") == "pipeline") if t]
    tree = page_picker._tree_rows(slug, root) is not None
    state = ("waits for you" if exc or held_cards or broken else
             "not built yet" if not built else "all released")
    return {"slug": slug, "name": prog.get("name") or slug, "degree": prog.get("degree", ""),
            "pages": len(live), "built": len(built), "released": len(released),
            "held": len(held), "removed": len(pages) - len(live), "exceptions": exc,
            "held_pages": held_cards, "log_broken": broken,
            "waits": len(exc) + len(held_cards) + int(broken),
            "last_run": _iso(max(times)) if times else None, "tree_run": tree, "state": state}


def totals(summaries: list[dict]) -> dict:
    return {k: sum(s[k] for s in summaries) for k in ("pages", "built", "released", "held", "waits")} | {
        "exceptions": sum(len(s["exceptions"]) for s in summaries),
        "programmes": len(summaries)}


def waits_across(summaries: list[dict]) -> list[dict]:
    """Cards for everything that waits for the user. A top-fact gap of the same field in several
    programmes is one card (one proof can settle all); held-back pages without an exception get
    their own card."""
    cards, gaps = [], {}
    for s in summaries:
        if s.get("log_broken"):
            cards.append({"kind": "log_broken", "programmes": [s["name"]], "slugs": [s["slug"]],
                          "ids": [], "title": "The decision log can't be read; open exceptions "
                          "are unknown until it is repaired."})
        from app.missing_facts import covered_fields, folded
        covered = covered_fields(s["exceptions"])
        for e in s["exceptions"]:
            if folded(e, covered):            # asked in the programme's missing-facts card
                continue
            if e.get("exception_kind") == "top_fact_gap":
                field = (e.get("evidence") or {}).get("field") or e.get("subject")
                card = gaps.get(field)
                if card is None:
                    card = gaps[field] = {"kind": "top_fact_gap", "title": e.get("reason", ""),
                                          "programmes": [], "slugs": [], "ids": []}
                    cards.append(card)
                card["programmes"].append(s["name"])
                card["slugs"].append(s["slug"])
                card["ids"].append(e["id"])
            else:
                cards.append({"kind": e.get("exception_kind") or "exception",
                              "title": e.get("reason", ""), "programmes": [s["name"]],
                              "slugs": [s["slug"]], "ids": [e["id"]]})
        for p in s["held_pages"]:
            cards.append({"kind": "held_back", "programmes": [s["name"]], "slugs": [s["slug"]],
                          "ids": [], "page": p["key"],
                          "title": f"{p['label']}: held back"
                                   + (f" · {p['reason']}" if p.get("reason") else "")})
    return cards


def budget(root=ROOT) -> dict:
    root = Path(root)
    spent = None
    ledger = root / "data" / "keywords" / "volume_spend.jsonl"
    if ledger.is_file():
        spent = 0.0
        for line in ledger.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                v = json.loads(line).get("cost_usd")
            except (ValueError, AttributeError):
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                spent += v
    try:
        cfg = yaml.safe_load((root / "config" / "keyword_volume.yaml").read_text("utf-8")) or {}
    except (OSError, yaml.YAMLError):
        cfg = {}
    cap = cfg.get("total_cap_usd") if isinstance(cfg, dict) else None
    cached = 0
    try:
        for d in os.scandir(root / "data" / "cache" / "llm"):
            if d.is_dir():
                cached += sum(f.name.endswith(".json") for f in os.scandir(d.path))
    except OSError:
        pass
    ok = isinstance(cap, (int, float)) and not isinstance(cap, bool) and math.isfinite(cap)
    return {"spent_usd": spent, "cap_usd": cap if ok else None,
            "cached_answers": cached}


USER_TEXT = {"skip": "removed", "build": "added back", "resolve": "resolved",
             "approve_spend": "approved a paid keyword lookup", "decline_spend": "declined a "
             "paid keyword lookup", "publish": "published", "accept": "accepted",
             "reject": "rejected", "wait": "chose to wait for a source"}


SUBJECTS = {"run:write": "the page build", "search_volume_spend": "keyword spend",
            "search_volume": "keyword volumes"}


def plain_subject(subject: str, field_labels: dict) -> str:
    """'field:state_recognition' -> 'Staatliche Anerkennung'; known run subjects in words."""
    if subject in SUBJECTS:
        return SUBJECTS[subject]
    if subject.startswith("field:"):
        key = subject.split(":", 1)[1]
        return field_labels.get(key, key)
    if subject.startswith("refresh:"):
        return "the source check"
    return subject


def _field_labels() -> dict:
    try:
        cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text("utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return {f["key"]: f.get("label", f["key"]) for f in cfg.get("fields") or []
            if isinstance(f, dict) and "key" in f}


def activity(progs: list[dict], root=ROOT, n: int = 10) -> list[dict]:
    root = Path(root)
    items, fields = [], _field_labels()
    for prog in progs:
        slug, name = prog["slug"], prog.get("name") or prog["slug"]
        pages = page_picker.our_pages(slug, root, None, [], None) if (
            root / "data" / "pages" / slug).is_dir() else []
        labels = review.layer_labels(page_picker._tree_rows(slug, root))
        built = [p for p in pages if p["built"] and p.get("switch") != "off"]
        stamps = []
        for p in built:
            rep = page_picker._report(p["path"].parent)
            t = _t(rep.get("built_at"))
            if t:
                stamps.append(t)
        if stamps:
            rel = sum(p.get("status") == "auto_released" for p in built)
            items.append({"at": _iso(max(stamps)), "who": "pipeline", "programme": name,
                          "text": f"{name}: {len(built)} page(s) built, {rel} released"})
        log, broken = _log(slug, root)
        for d in [] if broken else log:
            t = _t(d.get("at"))
            if not t:
                continue
            if d.get("who") == "user":
                what = USER_TEXT.get(d.get("action"), d.get("action", "decided"))
                subj = str(d.get("subject") or "")
                if subj.startswith("page:"):
                    scope = subj.split(":", 2)[-1]
                    subj = labels.get(scope, scope)
                else:
                    subj = plain_subject(subj, fields)
                items.append({"at": _iso(t), "who": "user", "programme": name,
                              "text": f"You {what}: {name} · {subj}"})
            elif d.get("action") == "exception":
                items.append({"at": _iso(t), "who": "pipeline", "programme": name,
                              "text": f"{name}: {d.get('reason', '')}"[:160]})
    return sorted(items, key=lambda i: i["at"], reverse=True)[:n]


# ---------- HTML parts (all text escaped; colours only via theme classes) ----------

from html import escape as _e  # noqa: E402


def _when(at) -> str:
    return exception_view.when(at) if at else "never"


def money_line(b: dict) -> str:
    """One formatter for keyword spend everywhere. Missing ledger = 'unknown', never $0."""
    spent, cap = b.get("spent_usd"), b.get("cap_usd")
    if not isinstance(spent, (int, float)) or isinstance(spent, bool):
        return "unknown"
    if isinstance(cap, (int, float)) and not isinstance(cap, bool):
        return f"${spent:.4f} of ${cap:.2f}"
    return f"${spent:.4f}"


CARDS_SHOWN = 3                       # R2: at most 3 action cards, then "Show N more"


def _n(k: int, one: str, many: str) -> str:
    return f"{k} {one if k == 1 else many}"


def header_sentence(t: dict, waits: int, unreadable: int = 0) -> str:
    """The user's decision 3 (2026-12-03): one sentence instead of the KPI tiles. A programme
    that can't be read is said, and then "nothing waits" is never claimed."""
    w = (f"{waits} {'waits' if waits == 1 else 'wait'} for you" if waits else
         "" if unreadable else "nothing waits for you")
    parts = [_n(t["programmes"], "programme", "programmes"),
             _n(t["built"], "page built", "pages built"), w,
             f"{unreadable} can't be read" if unreadable else ""]
    return " · ".join(p for p in parts if p)


def patterns_line(pats: list) -> str:
    return f"Patterns across pages · {len(pats)} found" if pats else "Patterns across pages · none yet"


def budget_line(b: dict) -> str:
    return f"Budget · keyword volumes {money_line(b)}"


def activity_line(last, broken: bool = False) -> str:
    if broken:
        return "Agent activity · unknown (a log can't be read)"
    return f"Agent activity · last {_when(last)}" if last else "Agent activity · none yet"


def patterns_html(pats: list[dict]) -> str:
    if not pats:
        return "<p class='wb-notrun'>No pattern across pages yet.</p>"
    out = []
    for p in pats:
        progs = len(p["programmes"])
        out.append(
            f"<div class='wb-pattern'><b>{_e(p['label'])}</b>: {p['pages']} of {p['of_pages']} "  # html-safe: counts only; the label is escaped
            f"pages in {progs} programme{'s' if progs != 1 else ''}. "
            f"<span class='wb-checked'>{p['fixed']} fixed by the reviser, "
            f"{p['still_failing']} still failing.</span></div>")
    return "".join(out)


def activity_html(items: list[dict]) -> str:
    if not items:
        return "<p class='wb-notrun'>No agent activity yet.</p>"
    return "<ul class='wb-feed'>" + "".join(
        f"<li><span>{_e(_when(i['at']))}</span>{'<b>' if i['who'] == 'user' else ''}"
        f"{_e(i['text'])}{'</b>' if i['who'] == 'user' else ''}</li>" for i in items) + "</ul>"



def _num(x: float) -> str:
    return f"{x:.1f}".removesuffix(".0")          # 79.6 stays 79.6, never shown as 80


def score_text(score: float, target: float | None) -> str:
    """R6: a score always carries its target; a missing target is said, not hidden."""
    t = _num(target) if isinstance(target, (int, float)) else "unknown"
    return f"score {_num(score)} (target {t})"


def programme_table_html(rows: list[dict], target: float | None = None) -> str:
    """One row per programme (reset 2026-12-02): its overview page, or 'No page yet · Create
    page' as the normal start. Each name opens the programme's page view."""
    from urllib.parse import quote
    if not rows:
        return "<p class='wb-notrun'>No programme yet. Add a programme in the chat above.</p>"
    out = []
    for r in rows:
        link = f"?screen=workspace&amp;page={_e(quote(r['programme'], safe=''))}"
        n = len(r["open_items"])
        tag = ui.page_tag_html(r["status"], n, bool(r.get("log_broken")))
        if r["status"] == "no page yet":
            page = f"{tag} <a href='{link}' target='_self'>Create page</a>"  # html-safe: link is quote()d and escaped; tag is *_html
        else:
            blockers = r.get("blockers") or []
            has_score = isinstance(r.get("score"), (int, float))
            if r["status"] == "held back" and blockers:       # the user: lead with checks
                page = (tag + f" {_e(page_checks.held_by(blockers))}"
                        + (f"<br><span class='wb-checked'>Score {_e(_num(r['score']))} · "
                           f"{_e(page_checks.SCORE_NOTE)}</span>" if has_score else ""))
            else:
                page = tag + (f" <span class='wb-checked'>{_e(score_text(r['score'], target))}</span>"
                              if has_score else "")
        items = (ui.tag_html("needs", "Log can't be read") if r["log_broken"]       # R9: red only
                 else str(n) if n else "—")                                          # in a tag
        out.append(f"<tr><td><a href='{link}' target='_self'>{_e(r['name'])}</a> "  # html-safe: link, page and items are built above with _e/quote or *_html
                   f"<span class='wb-checked'>{_e(r.get('degree') or '')}</span></td>"
                   f"<td>{page}</td><td>{items}</td><td>{_e(_when(r.get('built_at')) if r.get('built_at') else '—')}</td></tr>")
    return ("<table class='wb-pages'><tr><th>Programme</th><th>Overview page</th>"
            "<th>Open items</th><th>Last built</th></tr>" + "".join(out) + "</table>")

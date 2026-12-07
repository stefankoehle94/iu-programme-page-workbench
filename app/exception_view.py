"""Exception cards the user can act on (the user, 2026-12-02: "the issues surfaced are not fully
clear, need a bit more context and ideally some options to decide besides accepting the gap").

- button_label: "Create page" for a new page, "Run again" once the page exists.
- merge_causes: one card per cause. A "not released" exception whose only reason is open
  top-fact gaps folds into those gap cards (resolving the gap closes it too).
- gap_context / plain_why: what is missing, why it matters on the page, what was checked,
  what happens if nobody acts, and which sources may prove it. Plain words, no source ids.
- waiting: the user chose "check again later" (a who=user 'wait' line in the decision log).
- when: "today 13:13" instead of "2026-12-02T12:13:36Z".
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path


# ---------- 1. the one action ----------

def button_label(page_built: bool) -> tuple[str, str]:
    if not page_built:
        return ("Create page", "Fetches the sources, extracts the facts, does the keywords, writes "
                "the overview page and runs every check. Stops only for exceptions.")
    return ("Rebuild this page", "Runs the same steps again. Saved pages and saved model answers are "
            "reused, so only what changed takes time. Stops only for exceptions.")


# ---------- 2. one card per cause ----------

def merge_causes(open_exc: list[dict]) -> list[dict]:
    """Cards to show. A release_blocked whose top_fact_gaps are all open gap cards is not shown
    on its own; the first of those gap cards carries its id in '_also_closes'."""
    gaps = {(e.get("evidence") or {}).get("field"): e for e in open_exc
            if e.get("exception_kind") == "top_fact_gap"}
    cards, folded = [], {}
    for e in open_exc:
        if e.get("exception_kind") == "release_blocked":
            need = (e.get("evidence") or {}).get("top_fact_gaps") or []
            if len(need) == 1 and need[0] in gaps:     # one cause only; two gaps stay apart
                folded.setdefault(gaps[need[0]]["id"], []).append(e["id"])
                continue
        cards.append(e)
    return [{**c, "_also_closes": folded[c["id"]]} if c["id"] in folded else c for c in cards]


# ---------- 3. context in plain words ----------

def _host(url: str) -> str:
    m = re.match(r"https?://([^/]+)", url or "")
    return m.group(1) if m else ""


def _source_host(src_id: str, sources_dir) -> str:
    try:
        meta = json.loads((Path(sources_dir) / src_id / "meta.json").read_text(encoding="utf-8"))
        return _host(meta.get("url", "")) or "a saved page"
    except (OSError, ValueError):
        return "a saved page"


def plain_why(why, sources_dir) -> list[str]:
    """The pipeline's 'why' (fact_decide, owned by Fact checking) as plain lines. A part this
    function doesn't know is shown as it is, never dropped."""
    if not isinstance(why, str) or not why.strip():
        return []
    out = []
    parts = [p.strip() for p in why.split(";") if p.strip()]
    known = ("independent source checked", "no source by rule", "only IU")
    i = 0
    while i < len(parts):
        p = parts[i]
        m = re.match(r"independent source checked \(([^)]*)\),?\s*(.*)", p)
        r = re.match(r"no source by rule: [\w-]+: (\S+) (.*)", p)
        if m:
            hosts = ", ".join(dict.fromkeys(_source_host(s.strip(), sources_dir)
                                            for s in m.group(1).split(",") if s.strip()))
            found = "no statement about it" if "no matching" in m.group(2) else m.group(2)
            out.append(f"Checked {hosts or 'an official source'}: {found}.")
        elif r:
            why_not = r.group(2)
            # the rule's own reason may go on after a ';' (e.g. 'no verifiable search
            # address'): a part with no known start and no ':' belongs to it
            while i + 1 < len(parts) and not parts[i + 1].startswith(known) \
                    and ":" not in parts[i + 1]:
                i += 1
                why_not += f"; {parts[i]}"
            out.append(f"{r.group(1)} can't be downloaded automatically ({why_not}).")
        elif p.startswith("only IU"):
            out.append("IU's own pages say it, but they can't prove a claim about the outside "
                       "world (your fact rule).")
        else:
            out.append(p)
        i += 1
    return out


def gap_context(exc: dict, sources_dir, sections: list[dict], fields: list[dict],
                sources_cfg: dict, source_rules: list[dict], blocks_release: bool) -> dict:
    ev = exc.get("evidence") or {}
    key = ev.get("field") or str(exc.get("subject", "")).removeprefix("field:")
    spec = next((f for f in fields if f.get("key") == key), {})
    heading = next((s.get("heading") for s in sections if key in (s.get("fields") or [])), None)
    external = (ev.get("authority") or spec.get("authority")) == "external"
    hosts = [h for h, fs in (sources_cfg.get("independent_fields") or {}).items()
             if key in (fs or []) and not h.endswith("iu.de")]
    tier2 = _tier2(sources_cfg)
    for rule in source_rules or []:     # a rule for this field that can't run names its host
        if key in (rule.get("fields") or []):
            m = re.search(r"(?:[\w-]+\.)+[a-z]{2,}", rule.get("reason", ""))
            if m and m.group(0) in tier2 and m.group(0) not in hosts:
                hosts.append(m.group(0))
    return {
        "field": spec.get("label") or key,
        "matters": (f"The page answers “{heading}” with it. Without it that question stays "
                    "open." if heading else "It is one of the page's top facts."),
        "checked": plain_why(ev.get("why"), sources_dir),
        "if_nothing": ("The page is held back: it is not released until this is settled."
                       if blocks_release else "The page leaves it out until a source proves it."),
        "proof_hosts": hosts,
        "external": external,
    }


def _tier2(sources_cfg: dict) -> list[str]:
    tiers = sources_cfg.get("tiers") or {}
    t2 = tiers.get(2) or tiers.get("2") or {}
    return list(t2.get("domains") or [])


def resolve_lines(card: dict, reason: str) -> list[dict]:
    """The user's decision lines for closing a card: its own exception, plus any exception with
    the same cause folded into it ('_also_closes')."""
    base = {"step": card["step"], "subject": card["subject"], "action": "resolve",
            "reason": reason, "who": "user"}
    return [{**base, "evidence": {}, "overrules": card["id"]}] + [
        {**base, "evidence": {"same_cause_as": card["id"]}, "overrules": other}
        for other in card.get("_also_closes") or []]


def proof_host_ok(url: str, hosts: list[str]) -> bool:
    return _host(url.strip()) in hosts


def plain(text) -> str:
    """Server text (e.g. a redirect address) as plain text in Streamlit markdown: markdown
    characters escaped, so a hostile page can't inject a link (repo security rule)."""
    return "".join("\\" + c if c in "\\`*_{}[]<>#|$~" else c for c in str(text or ""))


def independent_hosts(sources_cfg: dict) -> list[str]:
    """The sites a page may be added from on a proof form that names no field: the
    independent (tier-2) ones. IU's own pages are never added this way (import_source and
    fetch_source refuse them), so the form must not list www.iu.de (the user 2026-12-07)."""
    return list((((sources_cfg or {}).get("tiers") or {}).get(2) or {}).get("domains") or [])


def upload_needed(url: str, sources_cfg: dict) -> bool:
    """Is this a site the pipeline never requests (robots.txt blocks robots), so only the
    saved page can prove it?"""
    from urllib.parse import urlsplit
    hand = {h.lower() for h in (sources_cfg or {}).get("hand_saved_only_hosts") or []}
    try:
        host = (urlsplit(url.strip()).hostname or "").lower()
    except ValueError:
        return False
    return host in hand


def add_proof(url: str, body: bytes | None, name: str, *, fetch, import_upload) -> dict:
    """Link first, upload only as the fallback (the user 2026-12-07: "why upload HTML link
    should be enough"). fetch(url) -> (source_id, why); import_upload(url, body, name) ->
    source_id. Returns {source, method: fetched|uploaded, message}; ValueError when neither
    works, with the reason the link failed."""
    url = (url or "").strip()
    if not url:
        raise ValueError("give the page's address")
    if not re.match(r"https?://", url, re.I):
        raise ValueError("the address must start with https://")
    has_upload = bool(body and body.strip())
    sid, why = fetch(url)
    why = plain(why)
    if sid:
        return {"source": sid, "method": "fetched",
                "message": "Fetched the page from its address."
                           + (" The uploaded file was not needed." if has_upload else "")}
    if not has_upload:
        raise ValueError(f"the page could not be fetched ({why}). Save it as HTML "
                         "(browser: File → Save page as) and upload it")
    return {"source": import_upload(url, body, name), "method": "uploaded",
            "message": f"The page could not be fetched ({why}), so the uploaded file was used."}


# ---------- 4. check again later ----------

def waiting(exc: dict, log: list[dict]) -> str | None:
    """When the user chose 'check again later' for this exception, else None."""
    hits = [d.get("at") for d in log if d.get("action") == "wait" and d.get("who") == "user"
            and (d.get("evidence") or {}).get("exception_id") == exc.get("id")]
    return hits[-1] if hits else None


# ---------- 6. plain times ----------

def when(ts, now: datetime | None = None, tz: tzinfo | None = None) -> str:
    if not ts:
        return "unknown"
    try:
        t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return str(ts)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    tz = tz or datetime.now().astimezone().tzinfo
    t, now = t.astimezone(tz), (now or datetime.now(timezone.utc)).astimezone(tz)
    hm = t.strftime("%H:%M")
    if t.date() == now.date():
        return f"today {hm}"
    if t.date() == (now - timedelta(days=1)).date():
        return f"yesterday {hm}"
    day = f"{t.day} {t.strftime('%b')}"
    return f"{day} {hm}" if t.year == now.year else f"{day} {t.year} {hm}"


# ---------- cards explain themselves (the user on 8501, 2026-12-03; reset item 12) ----------
# Every wait card shows (a) which page and section, (b) what the agents tried and where they
# looked, (c) why it didn't work, (d) every real way out. Only the decision's own evidence is
# used; a part it doesn't record says "not recorded".

def _plain(name: str) -> str:
    from app.page_checks import NAMES
    return NAMES.get(name) or str(name).replace("_", " ").capitalize()


def card_context(exc: dict, programme: str, sections: list[dict], fields: list[dict],
                 sources_dir, sources_cfg: dict, source_rules: list[dict],
                 ways: list[str] | None = None, research=None) -> dict:
    """ways: the buttons the caller really draws on this card (else the kind's own buttons);
    research: data/requests/<slug>__facts.result.json (None: research hasn't run)."""
    c = _card_context(exc, programme, sections, fields, sources_dir, sources_cfg, source_rules)
    c = {**c, **_advice(exc, fields, sources_cfg, c, research)}
    c["why_lines"] = _why_lines(c["why_not"], fields)
    c["tried"] = [_plain_text(t, fields) for t in c["tried"]]
    c["kind"] = exc.get("exception_kind")
    return {**c, "ways": ways} if ways else c


def _plain_text(t, fields):
    from app.advice import plain
    return plain(t, fields) or "not recorded"


def _why_lines(text, fields):
    from app.advice import why_lines
    return why_lines(text, fields) or ["not recorded"]


def _advice(exc: dict, fields, sources_cfg: dict, c: dict, research=None) -> dict:
    """Recommendation + what's missing, one plain sentence each (the user after Rebuild)."""
    from app import advice
    ev = exc.get("evidence") if isinstance(exc.get("evidence"), dict) else {}
    kind = exc.get("exception_kind")
    if kind == "top_fact_gap":
        key = ev.get("field") or str(exc.get("subject", "")).removeprefix("field:")
        spec = next((f for f in fields if f.get("key") == key), {})
        hosts = {key: [h for h, fs in (sources_cfg.get("independent_fields") or {}).items()
                       if key in (fs or []) and not h.endswith("iu.de")]
                 if spec.get("authority") == "external" else
                 list(((sources_cfg.get("tiers") or {}).get(1) or {}).get("domains") or [])}
        a = advice.for_check({"name": "top_facts", "status": "fail", "issues": [f"top fact is a gap: {key}"],
                              "open": {"user_action": {"button": "upload_source"}}},
                             fields, hosts, research=research)
        return {"recommendation": a["recommendation"], "missing": a["missing"]}
    if kind == "spend_approval":
        n = len([k for k in ev.get("keywords") or [] if isinstance(k, str)])
        cost = ev.get("estimate_usd")
        return {"recommendation": f"Approve the paid lookup ({'$' + format(cost, '.4f') if isinstance(cost, (int, float)) else 'cost not recorded'}) "
                                  "if the keywords matter, or decline it.",
                "missing": f"Search volumes for {n} keyword{'s' if n != 1 else ''}." if n else ""}
    oc = [o for o in ev.get("open_checks") or [] if isinstance(o, dict)]
    if oc:
        # one of the open checks' own ways out; Rebuild only when a rebuild can fix them all
        from pipeline.build.stop_card import REBUILD_TEXT, recommendation
        recs = [recommendation(o) for o in oc]
        hard = next((r for r in recs if r["text"] != REBUILD_TEXT), None)
        return {"recommendation": hard["text"] if hard else
                "Nothing to decide here: click Rebuild and the reviser works on it.",
                "missing": "; ".join(dict.fromkeys(_plain_text(_name(o), fields) for o in oc)) + " still fail."}
    return {"recommendation": "Decide with the buttons below; your reason is logged.",
            "missing": _plain_text(exc["reason"], fields) if exc.get("reason") else ""}


def _name(o):
    return _plain(o.get("name", ""))


def _card_context(exc: dict, programme: str, sections: list[dict], fields: list[dict],
                  sources_dir, sources_cfg: dict, source_rules: list[dict]) -> dict:
    ev = exc.get("evidence") if isinstance(exc.get("evidence"), dict) else {}
    kind = exc.get("exception_kind")
    page = f"{programme} · overview page"
    reason = str(exc.get("reason") or "").strip() or "not recorded"
    if kind == "top_fact_gap":
        g = gap_context(exc, sources_dir, sections, fields, sources_cfg, source_rules,
                        blocks_release=bool(exc.get("_also_closes")))
        key = ev.get("field") or str(exc.get("subject", "")).removeprefix("field:")
        heading = next((s.get("heading") for s in sections if key in (s.get("fields") or [])), None)
        tried = ([f"Read {ev['facts_checked']} facts from the saved sources; none states it."]
                 if isinstance(ev.get("facts_checked"), int) else []) + list(g["checked"])
        return {"about": page + (f" · section “{heading}”" if heading else ""),
                "tried": tried or ["not recorded"],
                "why_not": ("Only an official source outside IU may prove it, and none that the "
                            "agents may read states it." if g["external"] else
                            "No IU page the agents read states it."),
                "ways": ["Add the proof: give the address of the official page that states it",
                         "Close as known gap: the page says nothing about it"]}
    if kind == "spend_approval":
        kws = [k for k in ev.get("keywords") or [] if isinstance(k, str)]
        return {"about": f"{programme} · keyword research for the overview page",
                "tried": [f"Planned {len(kws)} keywords that need a paid search-volume lookup: "
                          + ", ".join(kws[:5]) + (" …" if len(kws) > 5 else "")] if kws
                else ["not recorded"],
                "why_not": "Paid lookups run only after your approval (spend cap).",
                "ways": ["Approve the paid lookup", "Decline: these keywords get no volume"]}
    tried, whys = [], []
    for oc in ev.get("open_checks") or []:
        if not isinstance(oc, dict):
            continue
        rounds = "; ".join(f"round {t.get('round')} ({t.get('agent') or 'agents'}): "
                           f"{t.get('status')}" + (f", {t['issues']} issue(s)" if 'issues' in t else "")
                           for t in oc.get("tried") or [] if isinstance(t, dict))
        tried.append(f"{_plain(oc.get('name', ''))}: {rounds or 'no round recorded'}")
        if oc.get("why_not_fixed"):
            whys.append(f"{_plain(oc.get('name', ''))}: {oc['why_not_fixed']}")
    if isinstance(ev.get("why"), str) and ev["why"].strip():
        tried += plain_why(ev["why"], sources_dir) or [ev["why"].strip()]
    from app.pages_index import choices_for
    ways = [f"{label}: {tip}" for c, label, tip in choices_for(exc) if c != "comment"]
    if ev.get("open_checks"):
        ways.append("Open the page's checks: each one has its own button")
    return {"about": page, "tried": tried or ["not recorded"],
            "why_not": " · ".join(whys) or reason, "ways": ways or ["Add a note"]}


def _same(a, b) -> bool:
    """The same sentence (case, spaces and a final full stop aside)."""
    def n(t):
        return " ".join(str(t or "").lower().split()).rstrip(". ")
    return bool(n(a)) and n(a) == n(b)


def _term_research_html(c: dict) -> str:
    """Hosts waiting for the user's approval (a list, no button yet) and terms no approved host
    defines (the reviser used a plainer word)."""
    from html import escape
    out = ""
    apps = c.get("approvals") or []
    if apps:
        # the user 2026-12-04: "I dont want to approve much": source evals decide; until
        # they report, a new host is listed as not used, never as a question to the user
        # with source eval results (app/source_checks.stop_rows) each row carries its text
        out += ("<dt>New sources</dt><dd><ul>" + "".join(
            f"<li>{escape(str(a['text']))}</li>" if a.get("text") else
            f"<li>{escape(str(a['host']))}: not used yet, waiting for the source checks. It "
            f"could explain “{escape(str(a.get('term') or ''))}”.</li>" for a in apps)
            + "</ul></dd>")
    gaps = [str(g.get("term")) for g in c.get("term_gaps") or [] if g.get("term")]
    if gaps:
        out += ("<dt>Terms</dt><dd>No definition found for: " + escape(", ".join(gaps))
                + ". The reviser used a plainer word instead.</dd>")
    return out


def card_html(c: dict, shown: int = 3, title: str | None = None) -> str:
    """Recommendation and what's missing first; About, why (at most 3 short lines) and the ways
    out visible; what the agents tried and the full why under Read more. title = the card's
    headline above it: a line that only repeats it (or each other) is left out (the user
    2026-12-04: the same sentence 3 times on one card)."""
    from html import escape
    if c.get("kind") == "ready_to_publish":   # nothing failed: only what the user can do (2026-12-07)
        return ("<dl class='wb-check wb-card-ctx'><dt>Ways out</dt><dd><ul>"
                + "".join(f"<li>{escape(w)}</li>" for w in c.get("ways") or []) + "</ul></dd></dl>")
    tried = c.get("tried") or ["not recorded"]
    why = c.get("why_lines") or [c.get("why_not") or "not recorded"]
    missing = c.get("missing")
    if missing and title and _same(missing, title):
        missing = None
    why = [t for t in why if not (title and _same(t, title)) and not (missing and _same(t, missing))]
    return ("<dl class='wb-check wb-card-ctx'>"
            + (f"<dt>Recommendation</dt><dd><b>{escape(c['recommendation'])}</b></dd>"
               if c.get("recommendation") else "")
            + (f"<dt>What's missing</dt><dd>{escape(missing)}</dd>" if missing else "")
            + f"<dt>About</dt><dd>{escape(c.get('about') or 'not recorded')}</dd>"
            + "<dt>Why it didn't work</dt><dd><ul>"
            + ("".join(f"<li>{escape(t)}</li>" for t in why[:shown]) if why else
               "<li>The line above is all the pipeline recorded.</li>") + "</ul></dd>"
            +             "<dt>Ways out</dt><dd><ul>"
            + "".join(f"<li>{escape(w)}</li>" for w in c.get("ways") or []) + "</ul></dd>"
            + _term_research_html(c) + "</dl>"
            "<details class='wb-more'><summary>Read more</summary><dl class='wb-check'>"
            "<dt>What the agents tried</dt><dd><ul>"
            + "".join(f"<li>{escape(t)}</li>" for t in tried) + "</ul></dd>"
            + (f"<dt>The conflict</dt><dd>{escape(c['conflict'])}</dd>" if c.get("conflict") else "")
            + ("<dt>Open checks, one action each</dt><dd><ul>"
               + "".join(f"<li>{escape(t)}</li>" for t in c["open"]) + "</ul></dd>" if c.get("open") else "")
            + f"<dt>Why, in full</dt><dd>{escape(c.get('why_not') or 'not recorded')}</dd></dl></details>")

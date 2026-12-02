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
        return ("Build all pages of this programme", "Research → facts → keywords → write + checks → release "
                "decision. Stops only for exceptions.")
    return ("Rebuild all pages of this programme", "Runs the same steps again for every page. Saved pages and saved model answers are "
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

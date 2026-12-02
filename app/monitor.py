"""Programme monitor (v3 step 2, the user 2026-12-02: "Yes, build v3"). What the agents did on
each page of one programme and why, read from tree.json + each page's report.json.

  agent_rows(slug, root) -> one row per page: key, label, action, result, score, why, rounds
  why_line(report)       -> the reason in plain words, from the round diagnoses (gates only)
  run_line(rows)         -> the last agent run in one line
  chips_html(summaries, current) -> one link per programme with its state
Read only. Overrides (remove, add back) stay in main.py and go through page_selection.
"""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape as _e
from pathlib import Path

from app import page_picker
from app.patterns import LABELS

ROOT = Path(__file__).resolve().parent.parent

RESULT = {"auto_released": "Released", "published": "Published (local)"}
SWITCH_RESULT = {"off": "Removed by you", "waits": "Waits for your decision"}


def _t(s) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _hm(t: datetime) -> str:
    return t.astimezone().strftime("%H:%M")


def _rounds(rep: dict) -> list[dict]:
    r = rep.get("rounds") if isinstance(rep, dict) else None
    return [x for x in r if isinstance(x, dict)] if isinstance(r, list) else []


def _gates(rnd: dict) -> set[str]:
    d = rnd.get("diagnosis")
    return {x["name"] for x in d or [] if isinstance(x, dict) and isinstance(x.get("name"), str)
            and x.get("kind", "gate") == "gate"} if isinstance(d, list) else set()


def _span(ns: list[int]) -> str:
    if len(ns) == 1:
        return f"round {ns[0]}"
    if ns == list(range(ns[0], ns[-1] + 1)):
        return f"rounds {ns[0]}–{ns[-1]}"
    return "rounds " + ", ".join(map(str, ns))


def why_line(rep: dict) -> str:
    """'Keyword minimum missed in rounds 1–3: still failing · Price … in round 2: fixed in round 3'."""
    rounds = _rounds(rep)
    if not rounds:
        return "not run: the report has no rounds"
    kept = rep.get("passed_round") or rep.get("kept_round") or len(rounds)
    kept = kept if isinstance(kept, int) and 0 < kept <= len(rounds) else len(rounds)
    blind = [i for i, r in enumerate(rounds, 1) if not isinstance(r.get("diagnosis"), list)]
    if blind:
        return f"not run: round {blind[0]} has no diagnosis"
    seen: dict[str, list[int]] = {}
    for i, r in enumerate(rounds, 1):
        for n in _gates(r):
            seen.setdefault(n, []).append(i)
    status = rep.get("status") or (rep.get("decision") or {}).get("status")
    if not seen:
        if status in (None, "auto_released", "published"):
            return f"All checks passed in round {kept}."
        reason = (rep.get("decision") or {}).get("reason") or "reason not recorded"
        return f"All gates passed in round {kept}; held back: {reason}"
    parts = []
    for name, ns in sorted(seen.items(), key=lambda kv: (-(kept in kv[1]), kv[1][0])):
        label = LABELS.get(name, name)
        if kept in ns:
            parts.append(f"{label} in {_span(ns)}: still failing")
        else:
            later = [i for i in range(ns[-1] + 1, len(rounds) + 1)]
            parts.append(f"{label} in {_span(ns)}: " + (
                f"fixed in round {later[0]}" if later and ns[-1] < kept
                else f"not in the kept round {kept}"))
    return " · ".join(parts)


def agent_rows(slug: str, root=ROOT) -> list[dict]:
    root = Path(root)
    rows = []
    for p in page_picker.our_pages(slug, root, None, [], None):
        rep = page_picker._report(p["path"].parent) if p["built"] else {}
        rounds = _rounds(rep)
        t = _t(rep.get("built_at"))
        switch = p.get("switch")
        if switch in SWITCH_RESULT:
            result = SWITCH_RESULT[switch]
        elif not p["built"]:
            result = "Not built"
        elif not p.get("status"):
            result = "Status unknown (not run)"
        else:
            result = RESULT.get(p.get("status"), "Held back")
        rows.append({
            "key": p["key"], "label": p["label"], "page_type": p["page_type"],
            "scope": p["scope"], "switch": switch, "built": p["built"],
            "status": p.get("status"), "request_id": p.get("request_id"),
            "result": result, "score": p.get("score") if p["built"] else None,
            "rounds": len(rounds), "built_at": t,
            "action": (f"Built {_hm(t)} · {len(rounds)} round{'s' if len(rounds) != 1 else ''}"
                       if p["built"] and t else "Built · time unknown" if p["built"] else "—"),
            "why": why_line(rep) if p["built"] else
                   ("Not built: the page tree lists it, no agent has built it yet."
                    if switch not in SWITCH_RESULT else ""),
        })
    return rows


def run_line(rows: list[dict]) -> str:
    built = [r for r in rows if r["built"]]
    if not built:
        return "No agent run yet."
    times = [r["built_at"] for r in built if r["built_at"]]
    live = [r for r in built if r["switch"] != "off"]
    rel = sum(r["result"] in ("Released", "Published (local)") for r in live)
    removed = len(built) - len(live)
    a, b = (min(times), max(times)) if times else (None, None)
    fmt = (lambda t: t.astimezone().strftime("%d.%m. %H:%M")) if times and \
        a.astimezone().date() != b.astimezone().date() else _hm
    window = (f"{fmt(a)}–{fmt(b)}" if len(times) > 1 else
              _hm(times[0]) if times else "time unknown")
    return (f"Last run {window}: {len(built)} pages, "
            f"{sum(r['rounds'] for r in built)} writer/reviser rounds, {rel} released, "
            f"{len(live) - rel} held back"
            + (f", {removed} removed by you" if removed else ""))


def _chip_text(s: dict) -> str:
    if s.get("waits"):
        return f"{s['waits']} wait" + ("s" if s["waits"] == 1 else "")
    return s.get("state") or ""


def chips_html(summaries: list[dict], current: str | None) -> str:
    out = []
    for s in summaries:
        cur = " aria-current='page' class='wb-pchip wb-pchip-on'" if s["slug"] == current \
            else " class='wb-pchip'"
        out.append(f"<a href='?screen=workspace&amp;page={_e(s['slug'])}' target='_self'{cur}>"
                   f"{_e(s['name'])} · {_e(_chip_text(s))}</a>")
    return "<nav class='wb-pchips'>" + " ".join(out) + "</nav>"


def waits_caption(summary: dict) -> str:
    """Held-back pages wait for the user too (same rule as the overview), not only exceptions."""
    if summary.get("log_broken"):
        return "The decision log can't be read: open exceptions are unknown until it is repaired."
    held = summary.get("held_pages") or []
    if not held:
        return ""
    n = len(held)
    return (f"{n} page{'s' if n != 1 else ''} held back wait{'s' if n == 1 else ''} for you: "
            + ", ".join(p["label"] for p in held))

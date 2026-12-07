"""The agents' recommendation, in plain words (the user after the first Rebuild, 2026-12-03:
"not clear what I need to do? ... what is the agents recommendation").

  for_check(row, fields, hosts, research) -> {recommendation, missing, label, button}
      recommendation: the one way out, one sentence; missing: what's missing, one sentence;
      label/button: the action for that way out (the field's own wording: an external fact is
      proven by an official page, never "the IU page")
  needs_user(row) -> only decisions the user can make (a source, a gap, an accept)
  plain(text, fields) -> no field keys, no file paths, no sentence ids
  why_lines(text, fields) -> at most 3 short plain lines
Template text from the report only; no model.
"""
from __future__ import annotations

import re

USER_BUTTONS = {"upload_source", "accept_gap", "accept_keyword_skip", "accept_readability",
                "open_facts", "report_bug"}      # a pipeline bug: only a person can report it
_PATH = re.compile(r"\b[\w./-]*?([\w-]+)\.(?:md|ya?ml|json|py)\b")
_SID = re.compile(r"\b(?:box:|table:)?s\d+\s*:\s*")
_GAP = re.compile(r"\bgap: ([a-z_]+)")
RESEARCH_LABEL = "Let the agents research it"


def _labels(fields) -> dict:
    return {f["key"]: f.get("label") or f["key"] for f in fields or [] if isinstance(f, dict) and f.get("key")}


_QUOTE = re.compile(r"'[^']*'|„[^“]*“|\"[^\"]*\"")


def plain(text: str, fields) -> str:
    """No sentence ids, no file paths, field keys as their labels. Quoted page text stays as it
    is; a key that is also a normal word ("price", "degree") is replaced only where it is
    clearly a key (after "gap:", "field:", or with an underscore)."""
    t = _SID.sub("", str(text or ""))
    t = _PATH.sub(lambda m: "the " + m.group(1).replace("_", " "), t)
    labels = sorted(_labels(fields).items(), key=lambda kv: -len(kv[0]))

    def swap(seg: str) -> str:
        for k, lab in labels:
            if "_" in k:
                seg = re.sub(rf"\b{re.escape(k)}\b", lab, seg)
            seg = re.sub(rf"((?:gap|field):\s*){re.escape(k)}\b", rf"\g<1>{lab}", seg)
        return seg
    out, last = [], 0
    for m in _QUOTE.finditer(t):               # keep quoted page text untouched
        out += [swap(t[last:m.start()]), m.group(0)]
        last = m.end()
    out.append(swap(t[last:]))
    return " ".join("".join(out).split()).strip(" ;:")


def _short(t: str, n: int = 20) -> str:
    w = t.split()
    return t if len(w) <= n else " ".join(w[:n]) + " …"


def why_lines(text, fields, n: int = 3) -> list[str]:
    parts = [plain(p, fields) for p in re.split(r";\s+|\s+·\s+", str(text or "")) if p.strip()]
    return [_short(p) for p in parts if p][:n]


def _fields_of(row) -> list[str]:
    keys = []
    for i in (row.get("issues") or []) + [row.get("why") or ""]:
        keys += _GAP.findall(str(i))
    return list(dict.fromkeys(keys))


def untried(field: str, research) -> bool:
    """Has research not looked for this field yet? (no result recorded for it)"""
    res = ((research or {}).get("results") or {}) if isinstance(research, dict) else {}
    return not isinstance(res.get(field), dict) or not res[field].get("status")


def needs_user(row) -> bool:
    """The user's decision: a missing fact (a gap, with or without an open item) or an action
    only a person can take. Everything else the agents redo on Rebuild."""
    if row.get("status") not in ("fail", "not_run"):
        return False
    if _fields_of(row):
        return True
    act = ((row.get("open") or {}).get("user_action") or {}) if isinstance(row.get("open"), dict) else {}
    return act.get("button") in USER_BUTTONS


def _missing(row, fields) -> str:
    keys = _fields_of(row)
    labels = _labels(fields)
    if keys:
        names = ", ".join(labels.get(k, k) for k in keys)
        return f"{names} {'has' if len(keys) == 1 else 'have'} no source the page may use."
    first = next((str(i) for i in row.get("issues") or [] if str(i).strip()), str(row.get("why") or ""))
    m = re.search(r"number\(s\) ([\d.,\s]+?) not in (?:the cited facts|any fact)", first)
    if m:
        return f"A number on the page ({m.group(1).strip()}) is not in the cited facts."
    first = re.sub(r":\s*'.*'$", "", first)
    return _short(plain(first, fields))       # "" = nothing missing: the card leaves the line out


def for_check(row: dict, fields, hosts: dict, research) -> dict:
    labels = {f["key"]: f for f in fields or [] if isinstance(f, dict) and f.get("key")}
    item = row.get("open") if isinstance(row.get("open"), dict) else {}
    act = item.get("user_action") if isinstance(item.get("user_action"), dict) else {}
    button, label = act.get("button"), act.get("label") or ""
    missing = _missing(row, fields)
    keys = _fields_of(row)
    res = ((research or {}).get("results") or {}) if isinstance(research, dict) else {}
    if keys and button in ("upload_source", "accept_gap", None):
        names = " and ".join((labels.get(k) or {}).get("label") or k for k in keys)
        external = any((labels.get(k) or {}).get("authority") == "external" for k in keys)
        allowed = ", ".join(dict.fromkeys(h for k in keys for h in hosts.get(k) or []))
        upload = f"Upload the {'official' if external else 'IU'} page that states {names}"
        sts = {(res.get(k) or {}).get("status") for k in keys}
        if None in sts:          # research hasn't tried yet (the user 2026-12-03: "find it out
            rec = (f"Let the agents research {names} online first: click Rebuild "    # online")
                   + (f"(they search {allowed})." if allowed else "(they search the official sites)."))
            return {"recommendation": rec, "missing": missing, "label": RESEARCH_LABEL,
                    "button": "rebuild"}
        if sts == {"found"}:
            rec = "Nothing to do: the agents found an official source; click Rebuild."
        elif "needs_approval" in sts or not allowed:
            rec = (f"Someone has to allow an official site for {names} first (the agents may "
                   "read none yet); until then, close it as a known gap.")
            return {"recommendation": rec, "missing": missing, "label": "Accept as gap",
                    "button": "accept_gap"}
        else:
            rec = upload + f" (allowed: {allowed}), or close it as a known gap."
        return {"recommendation": rec, "missing": missing, "label": upload, "button": "upload_source"}
    if button in ("accept_keyword_skip", "accept_readability"):
        return {"recommendation": f"{plain(label, fields)}: the agents can't do better without new facts.",
                "missing": missing, "label": plain(label, fields), "button": button}
    if button == "open_facts":
        return {"recommendation": "Check the facts it cites; overrule one if it is wrong.",
                "missing": missing, "label": plain(label, fields), "button": button}
    if button == "report_bug" or item.get("owner") in ("pipeline", "pipeline_error"):
        return {"recommendation": "Report it: this is a pipeline bug, not yours.",
                "missing": missing, "label": plain(label, fields) or "Report it", "button": "report_bug"}
    # the recommendation is one of the row's own ways out: never "Rebuild fixes it" for a check
    # whose way out is another button, or one the loop already failed to fix (2026-12-07)
    from pipeline.build.stop_card import recommendation
    rec = recommendation(item)
    return {"recommendation": rec["text"], "missing": missing,
            "label": plain(rec["label"], fields), "button": rec["button"]}


def lines_html(a: dict) -> str:
    """A Needs-you card's recommendation, then what's missing; no missing line when nothing is
    missing (the user 2026-12-04: never "What's missing: not recorded")."""
    from html import escape
    return (f"<p class='wb-small'><b>Recommendation:</b> {escape(a['recommendation'])}</p>"
            + (f"<p class='wb-small'><b>What's missing:</b> {escape(a['missing'])}</p>"
               if a.get("missing") else ""))

"""Fact labels for the Workbench: page-layer labels, a fact's scope label and value, and the
rejected-facts summary. Pure functions over a fact file (data/facts/<slug>.json)."""
from __future__ import annotations

import re

from pipeline.facts import value_text

UPPER = {"ects", "ba", "ma", "mba"}


def layer_labels(layers) -> dict:
    """{scope: short label} from the layers file (Fact checking reads each page's H1). The
    programme's own name is dropped ('Duales myStudium Bachelor <Programme>' -> 'Duales
    myStudium'); a label that would read like another scope's keeps its code ('Duales Studium
    · ds'). Scopes without a label are left out. Never raises on odd data."""
    rows = [x for x in layers or [] if isinstance(x, dict) and isinstance(x.get("label"), str)
            and x["label"].strip()]
    prog = next((x["label"].strip() for x in rows if not str(x.get("scope") or "").strip("/")),
                "")
    short = {}
    for x in rows:
        scope = str(x.get("scope") or "").strip("/")
        if not scope:
            continue
        text = x["label"].strip()
        if prog and text != prog:                     # the programme's name, as whole words
            text = " ".join(re.sub(rf"(?<!\w){re.escape(prog)}(?!\w)", " ", text).split())
            text = re.sub(r"\s+([-–])\s*", r" \1 ", text).strip(" -–")
        short[scope] = text or scope
    seen: dict[str, list[str]] = {}
    for scope, text in short.items():
        seen.setdefault(text, []).append(scope)
    for text, scopes in seen.items():
        if len(scopes) > 1:
            for scope in scopes:
                if "/" in scope or not any("/" in x for x in scopes):   # deeper one, or all
                    code = scope.rsplit("/", 1)[-1]
                    code = " ".join(w.upper() if w in UPPER else w for w in code.split("-"))
                    short[scope] = f"{text} · {code}"
    return short


def scope_label(f: dict, segments: dict | None = None, labels: dict | None = None) -> str:
    """Which study model or variant a fact belongs to, for people. The page's own name from the
    layers file when there is one ('Duales myStudium'); else 'duales-studium/dms' -> 'Duales
    Studium / dms' (study-model names from fact_fields.yaml model_url_segments).
    '' for a programme-wide fact. Unknown parts are shown as they are."""
    scope = str(f.get("scope") or "").strip("/")
    if not scope:
        return ""
    if labels and labels.get(scope):
        return labels[scope]
    head, *rest = scope.split("/")
    parts = [(segments or {}).get(head, head)]
    parts += [" ".join(w.upper() if w in UPPER else w for w in r.split("-")) for r in rest]
    return " / ".join(parts)


def value_with_scope(f: dict, segments: dict | None = None, labels: dict | None = None) -> str:
    """'7 Semester (Duales Studium)'; a programme-wide value stays as it is."""
    label = scope_label(f, segments, labels)
    value = value_text(f.get("value", ""))           # a structured value: plain text
    return f"{value} ({label})" if label else value


REJECT_TEXT = [
    ("scope", "Wrong kind of page: a general IU page can't back a programme fact "
              "(price, duration, ECTS…), or another programme's page was cited."),
    ("page belongs to programme", "The page belongs to another programme."),
    ("number", "A number in the value is not in the quote (the value would claim more)."),
    ("quote not found", "The quote is not on the page word for word (possibly invented)."),
    ("quote too short", "The quote is too short to prove anything."),
    ("unknown study model", "Unknown study model name (not on the fixed list)."),
    ("tier", "Source tier not allowed for this kind of fact."),
    ("source not allowed", "Blocked or unknown website."),
    ("unknown field", "Not a field on the approved list."),
    ("duplicate", "Same fact already accepted from this page."),
]


def rejected_summary(doc: dict) -> list[dict]:
    """Why the gates rejected facts, in plain words, grouped and counted."""
    groups: dict[str, dict] = {}
    for r in doc.get("rejected") or []:
        if not isinstance(r, dict):
            continue                                 # a broken entry is skipped, never a crash
        first = str((r.get("problems") or ["other"])[0])
        why = next((t for key, t in REJECT_TEXT if first.lower().startswith(key)),
                   "Other: " + first)
        g = groups.setdefault(why, {"why": why, "count": 0, "examples": []})
        g["count"] += 1
        raw = r.get("raw") if isinstance(r.get("raw"), dict) else {}
        g["examples"].append({**raw, "problem": first})
    return sorted(groups.values(), key=lambda g: -g["count"])



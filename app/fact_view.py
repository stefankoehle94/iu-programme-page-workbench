"""Inputs › Facts in the fact format of docs/fact_model.md §1 (on main 2026-12-03): one row per
usable fact = its statement, its source and where the overview page uses it. Read only. A
record from before the format lacks these keys: the row says "not recorded", nothing is made
up from the flat keys (the statement is the sentence the page may use; only the pipeline
writes it).

  section_names(sections) -> {section key: its heading on the page}
  fact_rows(facts, labels, sections, allowed) -> rows for a table; allowed = config/build.yaml
      allowed_statuses (no rule = nothing is shown as usable)
"""
from __future__ import annotations

from urllib.parse import urlsplit

NOT_RECORDED_STATEMENT = "not recorded (older fact: Rebuild fills it)"


def section_names(sections: list[dict]) -> dict:
    out = {}
    for s in sections or []:
        if isinstance(s, dict) and s.get("key"):
            out[s["key"]] = s.get("heading") or ("Top of the page" if s["key"] == "hero"
                                                 else str(s["key"]).replace("_", " ").capitalize())
    return out


def _link(url) -> str:
    """Only a web address is a link (never javascript:, data: or the brief:// scheme)."""
    u = str(url or "")
    return u if urlsplit(u).scheme in ("http", "https") else ""


def _source(src, has_url: bool) -> str:
    if not isinstance(src, dict) or not src.get("publisher"):
        return "publisher not recorded" if has_url else "not recorded"
    parts = [str(src["publisher"])]
    if src.get("data_as_of"):
        parts.append(f"data as of {src['data_as_of']}")
    if src.get("retrieved_at"):
        parts.append(f"read {src['retrieved_at']}")
    return " · ".join(parts)


def fact_rows(facts, labels: dict, sections: list[dict], allowed=()) -> list[dict]:
    names = section_names(sections)
    rows = []
    for f in facts or []:
        if not isinstance(f, dict) or f.get("status") not in allowed:
            continue
        src = f.get("source") if isinstance(f.get("source"), dict) else {}
        used, link = f.get("used_in"), _link(src.get("url") or f.get("url"))
        source = _source(f.get("source"), bool(src.get("url") or f.get("url")))
        if f.get("not_refound"):
            source += " · not found again on the last read"
        rows.append({
            "Field": labels.get(f.get("field"), f.get("field") or ""),
            "Study model": str(f.get("model") or "all models"),
            "Statement": str(f["statement"]) if f.get("statement") else NOT_RECORDED_STATEMENT,
            "Source": source,
            "Link": link,
            "Used in": ("not recorded" if not isinstance(used, list) else
                        " · ".join(names.get(u, str(u)) for u in used) or
                        "not on the overview page")})
    return rows

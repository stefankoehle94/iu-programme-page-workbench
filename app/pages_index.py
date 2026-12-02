"""Pages index for the Overview (Part 1 step 4, approved by the user via Control 2026-12-02).

  list_pages(progs, root)  -> one row per page across programmes, with its open items
  filter_pages(rows, ...)  -> programme / type / status / search; by default only what's
                              relevant (not released, open items, broken log, out of date)
  resolve_kwargs(exc, choice, reason) -> decision lines for approve / reject / comment in place

Today it reads tree.json through page_picker; it switches to the Page builder's page
registry when that lands (same row shape). Nothing missing is ever shown as settled.
"""
from __future__ import annotations

from pathlib import Path

from app import exception_view, page_picker

ROOT = Path(__file__).resolve().parent.parent

STATUS = {"auto_released": "released", "published": "published (local)"}
SWITCH = {"off": "removed", "waits": "waits for your decision"}
SETTLED = {"released", "published (local)", "removed"}


def _status(p: dict) -> str:
    if p.get("switch") in SWITCH:
        return SWITCH[p["switch"]]
    if not p["built"]:
        return "not built"
    if not p.get("status"):
        return "status unknown"
    return STATUS.get(p["status"], "held back")


def _names(e: dict, p: dict) -> bool:
    ev = e.get("evidence") or {}
    if ev.get("request_id"):
        return ev["request_id"] == p.get("request_id")
    if ev.get("page"):
        return ev["page"] == p["key"]
    subj = str(e.get("subject") or "")
    if subj.startswith("page:") and p.get("request_id"):
        return subj[5:] == p["request_id"]
    return False


def _log(slug: str, root: Path) -> tuple[list[dict], bool]:
    from pipeline.decisions import load_decisions_safe
    log, broken = load_decisions_safe(root / "data" / "decisions", slug)
    if log is None or broken or not all(isinstance(d, dict) for d in log):
        return [], True
    return log, False


def _urls(slug: str, root: Path, prog: dict) -> dict[str, str]:
    """scope -> today's iu.de address (the 'before' page), from the layers file; none = None."""
    import json
    try:
        layers = json.loads((root / "data" / "sources" / f"layers_{slug}.json").read_text("utf-8"))
    except (OSError, ValueError):
        layers = []
    out = {str(x.get("scope") or "").strip("/"): x["url"] for x in layers if isinstance(layers, list)
           and isinstance(x, dict) and isinstance(x.get("url"), str)}
    if "" not in out and isinstance(prog.get("hub_url"), str) and prog["hub_url"]:
        out[""] = prog["hub_url"]
    return out


_SWITCH_WORD = {"on": "on", "off": "off", "waits": "waits"}


def _pages(slug: str, root: Path) -> tuple[list[dict], bool]:
    """The programme's pages: the Page builder's registry once synced, else tree.json (same
    shape). A broken registry falls back to tree.json and is flagged, never shown as no pages."""
    from pipeline import registry
    tree = page_picker.our_pages(slug, root, None, [], None)
    try:
        entries = registry.pages(slug, root=root)
    except registry.RegistryBroken as err:
        return tree, f"The page list file can't be read: {err}"
    if not entries:                               # not synced yet
        return tree, False
    if not all(isinstance(e, dict) and isinstance(e.get("id"), str)
               and isinstance(e.get("page_type"), str) for e in entries):
        return tree, (f"The page list file data/registry/{slug}.json is damaged (an entry has "
                      "no id or page type): this list may be out of date")
    short = {p["key"]: p["label"] for p in tree}
    from app import review
    trimmed = review.layer_labels([{"scope": e.get("scope") or "", "label": e.get("label")}
                                   for e in entries])
    out = []
    for e in entries:
        b = e.get("build") if isinstance(e.get("build"), dict) else None
        path = (root / b["path"]) if b and isinstance(b.get("path"), str) else None
        built = bool(path and path.is_file())
        key = f"{e['page_type']}:{e.get('scope') or ''}"
        score = b.get("score") if b else None
        out.append({"request_id": e["id"], "key": key, "page_type": e["page_type"],
                    "scope": e.get("scope") or "",
                    "label": short.get(key) or ("Overview" if e["page_type"] == "overview" else
                                                trimmed.get(e.get("scope") or "") or e.get("label") or key),
                    "switch": None if e["page_type"] == "overview" else
                    _SWITCH_WORD.get((e.get("switch") or {}).get("build")),
                    "built": built, "path": path,
                    "status": b.get("status") if b else None,
                    "score": score if isinstance(score, (int, float)) and not isinstance(score, bool) else None,
                    "stale": b.get("stale") if b and isinstance(b.get("stale"), bool) else None,
                    "stale_reason": b.get("stale_reason") if b else None,
                    "url": (e.get("origin") or {}).get("url")})
    return out, False


def list_pages(progs: list[dict], root=ROOT) -> list[dict]:
    from pipeline.decisions import open_exceptions
    root = Path(root)
    rows = []
    for prog in progs:
        slug = prog["slug"]
        pages, reg_broken = _pages(slug, root)
        urls = _urls(slug, root, prog)
        log, broken = _log(slug, root)
        cards = exception_view.merge_causes(open_exceptions(log))
        placed: set[str] = set()
        for p in pages:
            p["_items"] = [c for c in cards if _names(c, p)]
            placed |= {c["id"] for c in p["_items"]}
        rest = [c for c in cards if c["id"] not in placed]   # programme-wide: on the overview
        for p in pages:
            items = p["_items"] + (rest if p["page_type"] == "overview" else [])
            rows.append({
                "page_id": p.get("request_id") or f"{slug}:{p['key']}",
                "programme": slug, "programme_name": prog.get("name") or slug,
                "page_type": p["page_type"], "scope": p["scope"], "key": p["key"],
                "label": p["label"], "status": _status(p), "score": p.get("score") if p["built"] else None,
                "built": p["built"], "path": p["path"] if p["built"] else None,
                "open_items": items, "log_broken": broken, "stale": p.get("stale"),
                "stale_reason": p.get("stale_reason"),
                "url": p.get("url") or urls.get(p["scope"]), "registry_broken": reg_broken,
            })
    return rows


def _relevant(r: dict) -> bool:
    return (r["status"] not in SETTLED or bool(r["open_items"]) or r["log_broken"]
            or r.get("registry_broken")
            or r.get("stale") is True)


def filter_pages(rows: list[dict], programme: str | None = None, page_type: str | None = None,
                 status: str | None = None, search: str = "", show_all: bool = False) -> list[dict]:
    q = (search or "").strip().lower()
    out = []
    for r in rows:
        if programme and r["programme"] != programme:
            continue
        if page_type and r["page_type"] != page_type:
            continue
        if status and r["status"] != status:
            continue
        if q and q not in f"{r['label']} {r['programme_name']}".lower():
            continue
        if not (show_all or status or q or _relevant(r)):
            continue
        out.append(r)
    return out


CHOICES = {"approve": ("accept", "Approved"), "reject": ("reject", "Rejected"),
           "accept_gap": ("accept", "Closed as a known gap"), "comment": ("comment", "Comment")}

# (choice, button label, one-line tooltip). A missing fact has no agent result to approve.
_GAP = [("accept_gap", "Close as known gap", "No source exists: the page keeps it as a gap; "
         "your reason is logged."),
        ("comment", "Comment", "Add a note; the item stays open.")]
_DEFAULT = [("approve", "Approve", "Accept the agents' result and close this item; your reason "
             "is logged."),
            ("reject", "Reject", "Don't accept it; close this item with your reason."),
            ("comment", "Comment", "Add a note; the item stays open.")]


def choices_for(exc: dict) -> list[tuple[str, str, str]]:
    return _GAP if exc.get("exception_kind") == "top_fact_gap" else _DEFAULT


def resolve_kwargs(exc: dict, choice: str, reason: str) -> list[dict]:
    """Approve / reject close the item (and any folded into it) with the user's reason;
    a comment is logged next to it and leaves it open."""
    if choice not in {c[0] for c in choices_for(exc)}:
        raise ValueError(f"{choice!r} isn't a choice for this item")
    reason = (reason or "").strip()
    action, word = CHOICES[choice]
    if choice == "comment" and not reason:
        raise ValueError("a comment needs text")
    if choice == "comment":
        return [{"step": exc["step"], "subject": exc["subject"], "action": action,
                 "reason": reason, "who": "user", "evidence": {"comment_on": exc["id"]}}]
    text = f"{word}: {reason}" if reason else f"{word} by the user"   # reason optional (2026-12-02)
    return [{**kw, "action": action, "reason": text}
            for kw in exception_view.resolve_lines(exc, reason or text)]


def group_by_programme(rows: list[dict]) -> list[dict]:
    """The Overview's pages grouped into one collapsible row per programme (the user
    2026-12-02: 'group it into the programmes'), with counts."""
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["programme"], {"programme": r["programme"],
                                               "name": r["programme_name"], "rows": []})
        g["rows"].append(r)
    for g in groups.values():
        c = {"pages": len(g["rows"])}
        for word in ("released", "published (local)", "held back", "not built", "status unknown",
                     "waits for your decision", "removed"):
            n = sum(r["status"] == word for r in g["rows"])
            if n:
                c[word] = n
        items = sum(len(r["open_items"]) for r in g["rows"])
        if items:
            c["open items"] = items
        g["counts"] = c
        parts = [f"{c['pages']} page{'s' if c['pages'] != 1 else ''}"] + [
            f"{n} {k}" for k, n in c.items() if k not in ("pages", "open items")]
        if items:
            parts.append(f"{items} open item{'s' if items != 1 else ''}")
        g["summary"] = " · ".join(parts)
    return list(groups.values())

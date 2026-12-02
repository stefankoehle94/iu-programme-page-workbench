"""Page registry: one record per page of every programme (Control STEP 2, 2026-12-02).

data/registry/<slug>.json = {"programme": {slug, name, degree, origin},
                             "pages": [entry, ...]}      # tree order: overview, then depth-first
entry = {id, programme, page_type, parent, scope, label, origin {kind, url}, request,
         switch {build: on|off|waits, who, at, reason}, build (None = not built), tracking}

Built from discovery (layers file / brief `pages:`) and intake (add_page). The id is the build's
request_id, so every decision, report and tree.json row joins on it. Transition: the switches
still live in data/page_selection (the Workbench writes them there) and tree.json is still
written; the registry mirrors both and adds pages that exist only by request.
Read API (agreed shape with IU · 1–3): programmes(), pages(), get(), children().
"""
from __future__ import annotations

import copy
import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILE = "data/registry/{slug}.json"


# ---------- small helpers ----------

def _path(slug: str, root) -> Path:
    return Path(root) / FILE.format(slug=slug)


def _yaml(p: Path) -> dict:
    return yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}


def _programmes_cfg(root) -> list[dict]:
    return list(_yaml(Path(root) / "config/programmes.yaml").get("programmes") or [])


def _segments(scope) -> list[str]:
    return [s for s in str(scope or "").split("/") if s]


class RegistryBroken(ValueError):
    """The registry file exists but can't be read: never shown as "no pages"."""


def _read(slug: str, root) -> dict | None:
    """None = no registry yet (programme not synced). A file that exists but is unreadable
    raises RegistryBroken (IU · 1–3: an empty list would read as "no pages")."""
    p = _path(slug, root)
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise RegistryBroken(f"{p.name} is unreadable ({type(e).__name__}): fix or delete "
                             "the file (nothing is overwritten)") from e
    if not isinstance(data, dict) or not isinstance(data.get("pages"), list):
        raise RegistryBroken(f"{p.name} has no pages list: fix or delete the file "
                             "(nothing is overwritten)")
    return data


@contextmanager
def _locked(slug: str, root):
    """One read-change-write at a time per programme (build runs and Workbench tabs; code
    review 2026-12-02: without it an add_page during a build was lost)."""
    p = _path(slug, root).with_suffix(".lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _write(slug: str, data: dict, root) -> None:
    p = _path(slug, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, p)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _tree_order(entries: list[dict]) -> list[dict]:
    """Overview first, then depth-first by scope; siblings keep their insert order."""
    kids: dict[str | None, list[dict]] = {}
    for e in entries:
        kids.setdefault(e.get("parent"), []).append(e)
    out, seen = [], set()

    def walk(pid):
        for e in kids.get(pid, []):
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            out.append(e)
            walk(e["id"])
    walk(None)
    out += [e for e in entries if e["id"] not in seen]     # orphans last, never dropped
    return out


def _parent_id(scope: str, by_scope: dict) -> str | None:
    """The entry at the nearest parent scope; the overview (scope "") for a top-level page."""
    seg = _segments(scope)
    if not seg:
        return None
    for n in range(len(seg) - 1, -1, -1):
        e = by_scope.get("/".join(seg[:n]))
        if e is not None:
            return e["id"]
    return None


def _switch(sel, page_type: str, scope: str) -> dict:
    from pipeline import page_selection
    st = page_selection.state(sel, page_type, scope)
    raw = (sel.get("pages") or {}).get(page_selection.key(page_type, scope)) or {}
    return {"build": st, "who": raw.get("who") or ("pipeline" if page_type == "overview" else None),
            "at": raw.get("at"), "reason": raw.get("reason")
            or ("the overview is always built" if page_type == "overview" else None)}


def _tracking(req: dict, rid: str) -> dict:
    return {"data-page-type": req["page_type"], "data-request-id": rid,
            "data-shape": req.get("shape", "layered")}


# ---------- write side ----------

def sync(slug: str, root=ROOT) -> dict:
    """Build or update the registry from config/programmes.yaml, discovery (layers file, else
    the brief's `pages:`), the page switches and the built reports. Upsert by id; an entry is
    never deleted and a user switch is never changed."""
    from pipeline import page_selection
    from pipeline.build.request import load_layers, load_page_types, request_id, requests_for
    root = Path(root)
    prog = next((p for p in _programmes_cfg(root) if p.get("slug") == slug), None)
    if prog is None:
        raise ValueError(f"programme '{slug}' is not in config/programmes.yaml")
    pt = load_page_types(root if (root / "config/page_types.yaml").is_file() else ROOT)
    layers = load_layers(slug, root)
    if layers is not None:
        page_selection.seed(slug, layers, root)
    with _locked(slug, root):
        return _sync_locked(slug, root, prog, pt, layers, page_selection.load(slug, root))


def _sync_locked(slug, root, prog, pt, layers, sel) -> dict:
    from pipeline import page_selection
    from pipeline.build.request import request_id, requests_for
    old = _read(slug, root) or {"pages": []}
    by_id = {e["id"]: e for e in old["pages"]}
    url_of = {"/".join(_segments(x.get("scope"))): x.get("url") for x in layers or []}
    label_of = {"/".join(_segments(x.get("scope"))): x.get("label") for x in layers or []}
    from_layers = (root / f"data/sources/layers_{slug}.json").is_file()
    order = [e["id"] for e in old["pages"]]
    found = set()
    for req in requests_for(slug, layers, pt):
        rid = request_id(req)
        found.add(rid)
        scope = req.get("scope") or ""
        url = url_of.get(scope) if from_layers else None
        entry = by_id.get(rid) or {}
        entry.update({
            "id": rid, "programme": slug, "page_type": req["page_type"], "scope": scope,
            "label": (label_of.get(scope) or req.get("label") or req.get("model")
                      or (prog.get("name") if not scope else scope)),
            "origin": entry.get("origin") or {"kind": "iu.de" if url else "request", "url": url},
            "request": req,
            # the switch file is the truth (the Workbench writes it; seed() never overwrites a
            # user's choice and gives new pages "waits"); the registry mirrors it
            "switch": _switch(sel, req["page_type"], scope),
            "tracking": _tracking(req, rid), "in_discovery": True,
            # a page the user added stays the user's, even once discovery finds it too
            "added_by": entry.get("added_by") or "discovery"})
        entry.setdefault("build", None)
        by_id[rid] = entry
        if rid not in order:
            order.append(rid)
    for i in order:                    # pages added by request: mirror their switch too
        e = by_id[i]
        if e.get("added_by", "discovery") == "discovery" and i not in found:
            # gone from discovery: kept (history, decisions join on its id), never built
            e["in_discovery"] = False
        if e["page_type"] in page_selection.SWITCHABLE:
            e["switch"] = _switch(sel, e["page_type"], e["scope"])
    entries = [by_id[i] for i in order]
    by_scope = {e["scope"]: e for e in entries if e["page_type"] != "sea_landing"}
    for e in entries:
        if e["page_type"] == "overview":
            e["parent"] = None
        elif not e["scope"]:                   # a programme-level extra page (sea_landing)
            e["parent"] = (by_scope.get("") or {}).get("id")
        else:
            e["parent"] = _parent_id(e["scope"], by_scope)
    data = {"programme": {"slug": slug, "name": prog.get("name", slug),
                          "degree": prog.get("degree"),
                          "origin": "iu.de" if from_layers else "request"},
            "pages": _tree_order(entries)}
    _refresh_builds(data, slug, root)
    _write(slug, data, root)
    return data


def add_page(parent_id: str, page_type: str, segment: str, *, model: str | None = None,
             label: str | None = None, reason: str = "", who: str = "user", root=ROOT,
             **request_overrides) -> dict:
    """A new page under ANY existing page (intake). Validated like every page request;
    nothing is written when it is invalid. Logged in the decision log."""
    root = Path(root)
    slug = str(parent_id).split("__", 1)[0]
    with _locked(slug, root):
        return _add_page_locked(slug, root, parent_id, page_type, segment, model, label,
                                reason, who, request_overrides)


def _add_page_locked(slug, root, parent_id, page_type, segment, model, label, reason, who,
                     request_overrides) -> dict:
    from pipeline import page_selection
    from pipeline.build.request import (SEGMENT, load_page_types, make_request, request_id,
                                        validate)
    from pipeline.decisions import append_decision
    data = _read(slug, root)
    parent = next((e for e in (data or {}).get("pages", []) if e["id"] == parent_id), None)
    if parent is None:
        raise ValueError(f"unknown parent page '{parent_id}'")
    if not isinstance(segment, str) or not SEGMENT.fullmatch(segment):
        raise ValueError(f"segment '{segment}' must be a lowercase URL slug (a-z, 0-9, hyphens)")
    pt = load_page_types(root if (root / "config/page_types.yaml").is_file() else ROOT)
    if page_type not in (pt.get("page_types") or {}):
        raise ValueError(f"unknown page_type '{page_type}' (config/page_types.yaml)")
    scope = "/".join(_segments(parent["scope"]) + [segment])
    model = model or (parent.get("request") or {}).get("model")
    extra = {"model": model} if model else {}
    if label:
        extra["label"] = label
    elif page_type == "variant":
        extra["label"] = segment.replace("-", " ")
    req = make_request(slug, page_type, scope=scope, page_types=pt, **extra, **request_overrides)
    errors = validate(req, pt, _programmes_cfg(root))
    if errors:
        raise ValueError("invalid page request: " + "; ".join(errors))
    rid = request_id(req)
    if any(e["id"] == rid for e in data["pages"]):
        raise ValueError(f"page '{rid}' already exists")
    text = reason.strip() or f"added under {parent_id} by the {who}"
    entry = {"id": rid, "programme": slug, "page_type": page_type, "parent": parent_id,
             "scope": scope, "label": label or req.get("label") or model or scope,
             "origin": {"kind": "request", "url": None}, "request": req,
             "switch": {"build": "on", "who": who, "at": None, "reason": text},
             "build": None, "tracking": _tracking(req, rid), "added_by": "intake",
             "in_discovery": None}
    before = _path(slug, root).read_bytes()
    data["pages"] = _tree_order(data["pages"] + [entry])
    _write(slug, data, root)                  # the registry first; undone if a later step fails
    try:
        # two decisions on purpose: the page was added (define/add), its switch set on
        # (page_selection's define/build, which the Workbench reads)
        append_decision(root / "data" / "decisions", slug, step="define",
                        subject=f"page:{rid}", action="add", reason=text, who=who,
                        evidence={"request_id": rid, "parent": parent_id})
        if page_type in page_selection.SWITCHABLE:
            sel = page_selection.load(slug, root)
            if page_selection.key(page_type, scope) not in sel["pages"]:
                page_selection.set_switch(slug, page_type, scope, True, text, root,
                                          root / "data" / "decisions")
            entry["switch"] = _switch(page_selection.load(slug, root), page_type, scope)
            _write(slug, data, root)
    except BaseException:
        _path(slug, root).write_bytes(before)
        raise
    return entry


def set_switch(page_id: str, build: bool, reason: str | None = None, who: str = "user",
               root=ROOT) -> dict:
    """Build / skip one page. The switch file and the decision log are written by
    pipeline.page_selection (the Workbench reads them); the registry mirrors it."""
    from pipeline import page_selection
    root = Path(root)
    slug = str(page_id).split("__", 1)[0]
    with _locked(slug, root):
        data = _read(slug, root)
        entry = next((e for e in (data or {}).get("pages", []) if e["id"] == page_id), None)
        if entry is None:
            raise ValueError(f"unknown page '{page_id}'")
        if entry["page_type"] == "overview":
            raise ValueError("the overview has no switch: it is always built")
        # page_selection logs it (who=user); the registry mirrors that file, who included
        page_selection.set_switch(slug, entry["page_type"], entry["scope"], build, reason, root,
                                  root / "data" / "decisions")
        entry["switch"] = _switch(page_selection.load(slug, root), entry["page_type"],
                                  entry["scope"])
        _write(slug, data, root)
    return entry


def record_builds(slug: str, root=ROOT) -> dict | None:
    """Refresh every entry's "build" from the reports on disk (same rules as tree.json)."""
    root = Path(root)
    with _locked(slug, root):
        data = _read(slug, root)
        if data is None:
            return None
        _refresh_builds(data, slug, root)
        _write(slug, data, root)
    return data


def _refresh_builds(data: dict, slug: str, root) -> None:
    from pipeline.build.command import _build_status
    from pipeline.build.request import output_dir
    for e in data["pages"]:
        req = e["request"]
        overview = req["page_type"] == "overview" and req.get("shape", "layered") == "layered"
        folder = Path(root) / "data" / "pages" / slug if overview else output_dir(req, root)
        e["build"] = _build_status(folder, Path(root), on=buildable(e))


# ---------- read side (IU · 1–3's screens) ----------

def programmes(root=ROOT) -> list[dict]:
    out = []
    for p in _programmes_cfg(root):
        try:
            data, broken = _read(p["slug"], root), False
        except RegistryBroken:
            data, broken = None, True
        out.append({"slug": p["slug"], "name": p.get("name", p["slug"]),
                    "degree": p.get("degree"), "synced": data is not None, "broken": broken,
                    "origin": (data or {}).get("programme", {}).get("origin")})
    return out


def pages(slug: str, page_type: str | None = None, root=ROOT) -> list[dict]:
    data = _read(slug, root)
    entries = (data or {}).get("pages") or []
    return [copy.deepcopy(e) for e in entries if page_type is None or e["page_type"] == page_type]


def get(page_id: str, root=ROOT) -> dict | None:
    slug = str(page_id or "").split("__", 1)[0]
    return next((e for e in pages(slug, root=root) if e["id"] == page_id), None)


def children(page_id: str, root=ROOT) -> list[dict]:
    slug = str(page_id or "").split("__", 1)[0]
    return [e for e in pages(slug, root=root) if e.get("parent") == page_id]


def requests(slug: str, only_on: bool = True, root=ROOT) -> list[dict]:
    return [copy.deepcopy(e["request"]) for e in pages(slug, root=root)
            if not only_on or buildable(e)]


def buildable(entry: dict) -> bool:
    """Switched on and still a page of the tree (a page gone from discovery is kept, not built)."""
    return entry["switch"]["build"] == "on" and entry.get("in_discovery") is not False

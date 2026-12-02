"""Per-page build/skip switches (the user, 2026-12-02: "Yes, add switches").

User state, not config: data/page_selection/<slug>.json
  {"pages": {"<page_type>:<scope>": {"build": true|false, "who": "user"|"pipeline",
                                     "at": "...Z", "reason": "..."}}}

  load(slug, root) -> {"pages": {...}}           never raises; a broken file = no entries
  state(sel, page_type, scope) -> "on" | "off" | "waits"
      overview is always "on" (no switch); a page with no entry "waits" for the user's switch
  seed(slug, layers, root)                       only when the file is missing: every
      study_model / variant page discovered now is "on" (who=pipeline) — "pages that exist
      today are on". A page discovered later gets no entry, so it waits.
  set_switch(slug, page_type, scope, build, reason, root, decisions_dir)
      the Workbench toggle: writes the file and logs a who=user decision (step define,
      subject "page:<page_type>:<scope>", action build|skip).

Read by the Page builder's requests_for: build overview + pages whose state is "on"; "off" and
"waits" are skipped, never an error.
"""
from __future__ import annotations

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = "data/page_selection/{slug}.json"
SWITCHABLE = ("study_model", "variant")


def _path(slug: str, root) -> Path:
    return Path(root) / FILE.format(slug=slug)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def key(page_type: str, scope: str) -> str:
    return f"{page_type}:{str(scope or '').strip('/')}"


def load(slug: str, root=ROOT) -> dict:
    try:
        data = json.loads(_path(slug, root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"pages": {}}
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, dict):
        return {"pages": {}}
    return {"pages": {k: v for k, v in pages.items()
                      if isinstance(k, str) and isinstance(v, dict)
                      and isinstance(v.get("build"), bool)}}


def state(sel: dict, page_type: str, scope: str) -> str:
    if page_type not in SWITCHABLE:
        return "on"
    entry = (sel.get("pages") or {}).get(key(page_type, scope))
    if entry is None:
        return "waits"
    return "on" if entry["build"] else "off"


def _tmp_file(p: Path, sel: dict) -> str:
    """The new content in a temp file next to the target; removed again if writing fails."""
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(sel, f, ensure_ascii=False, indent=2, sort_keys=True)
    except BaseException:
        os.unlink(tmp)
        raise
    return tmp


@contextmanager
def _locked(p: Path):
    """One writer at a time for read-change-write (Workbench tabs, the Page builder)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def seed(slug: str, layers, root=ROOT) -> None:
    """Create the file only if it is missing, atomically (a file written meanwhile wins), and
    only when at least one switchable page exists, so an early empty seed can't freeze it."""
    p = _path(slug, root)
    if p.exists():
        return
    pages = {}
    for x in layers if isinstance(layers, list) else []:
        if not isinstance(x, dict) or x.get("layer") not in SWITCHABLE:
            continue
        if not isinstance(x.get("scope"), str) or not x["scope"].strip("/"):
            continue
        pages[key(x["layer"], x["scope"])] = {
            "build": True, "who": "pipeline", "at": _now(),
            "reason": "existed when the page switches came in (on by default)"}
    if not pages:
        return
    tmp = _tmp_file(p, {"pages": pages})
    try:
        os.link(tmp, p)                                # fails if the file appeared meanwhile
    except FileExistsError:
        pass
    finally:
        os.unlink(tmp)


def set_switch(slug: str, page_type: str, scope: str, build: bool, reason: str | None,
               root, decisions_dir) -> dict:
    """Write the switch, then log it (who=user). Refuses to overwrite an unreadable file, so a
    broken file never silently erases earlier choices; a failed write logs nothing."""
    if page_type not in SWITCHABLE:
        raise ValueError(f"{page_type} has no switch: only {', '.join(SWITCHABLE)} pages do")
    from pipeline.decisions import append_decision
    text = (reason or "").strip() or (
        f"switched {'on' if build else 'off'} by the user in the page picker")
    k = key(page_type, scope)
    p = _path(slug, root)
    with _locked(p):
        old = p.read_bytes() if p.exists() else None
        if old is not None:
            try:
                data = json.loads(old.decode("utf-8"))
                ok = isinstance(data, dict) and isinstance(data.get("pages"), dict)
            except (ValueError, UnicodeDecodeError):
                ok = False
            if not ok:
                raise ValueError(f"{p.name} is unreadable: fix or delete it before switching "
                                 "(nothing was changed)")
        sel = load(slug, root)
        sel["pages"][k] = {"build": bool(build), "who": "user", "at": _now(), "reason": text}
        tmp = _tmp_file(p, sel)
        os.replace(tmp, p)
        try:
            append_decision(Path(decisions_dir), slug, step="define", subject=f"page:{k}",
                            action="build" if build else "skip", reason=text, who="user",
                            evidence={"page_type": page_type, "scope": k.split(":", 1)[1]})
        except BaseException:                          # keep file and log in step
            if old is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(old)
            raise
    return sel

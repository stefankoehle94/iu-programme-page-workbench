"""Data layer for the workbench: reads and writes plain files only. No Streamlit here."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup, Comment, NavigableString

from pipeline.fetch import verify_snapshot

DECISIONS = ("approve", "reject")
CLASSES = ("fact", "rule", "check", "page_specific")
SOURCE_ID = re.compile(r"^src_[a-z0-9_-]+$")
RUN_KIND = re.compile(r"^[a-z0-9_-]+$")
NO_MARK_PARENTS = {"script", "style", "title", "noscript", "textarea", "head"}
ACTIVE_TAGS = ["script", "iframe", "frame", "frameset", "object", "embed", "form", "applet"]
URL_ATTRS = ("href", "src", "action", "formaction", "data", "xlink:href")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- sources ----------

def list_sources(sources_dir: Path) -> list[dict]:
    """One row per snapshot folder, with its check status."""
    sources_dir = Path(sources_dir)
    if not sources_dir.is_dir():
        return []
    rows = []
    for d in sources_dir.iterdir():
        if not d.is_dir():
            continue
        meta_path = d / "meta.json"
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
            problems = verify_snapshot(d)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            meta, problems = {}, [f"meta.json unreadable: {e}"]
        rows.append({
            "id": d.name, "url": meta.get("url"), "programme": meta.get("programme"),
            "role": meta.get("role") or "", "model": meta.get("model"),
            "question": meta.get("question"), "tier": meta.get("tier"),
            "for_programme": meta.get("for_programme"),
            "fetched_at": meta.get("fetched_at"),
            "hash_short": (meta.get("hash") or "").removeprefix("sha256:")[:12],
            "status": "broken" if problems else "ok", "problems": problems,
        })
    return sorted(rows, key=lambda r: (r["programme"] or "", r["role"], r["id"]))


def load_source(sources_dir: Path, source_id: str) -> dict:
    """meta, text and html of one snapshot. Refuses ids that leave sources_dir."""
    if not SOURCE_ID.match(source_id or ""):
        raise ValueError(f"not a source id: {source_id!r}")
    d = Path(sources_dir) / source_id
    if not d.is_dir():
        raise KeyError(source_id)
    read = lambda name: (d / name).read_text(encoding="utf-8") if (d / name).exists() else ""
    meta = json.loads(read("meta.json") or "{}")
    return {"meta": meta, "text": read("text.txt"), "html": read("snapshot.html")}


# ---------- preview ----------

def _trigger(soup, panel):
    """The element that opens this panel: one of its aria-labelledby ids that is a button or
    carries aria-expanded / aria-controls (a toggle, not just a heading)."""
    for tid in str(panel.get("aria-labelledby") or "").split():
        t = soup.find(id=tid)
        if t is not None and (t.name == "button" or t.has_attr("aria-expanded")
                              or t.has_attr("aria-controls")):
            return t
    return None


def _is_panel(soup, tag) -> bool:
    """A collapsible panel a script would open: accordion/collapsible content, a tab panel, or
    a region labelled by a toggle (a plain landmark region, e.g. a cookie banner, is not one)."""
    slot = str(tag.get("data-slot") or "")
    if tag.get("role") == "tabpanel":
        return True
    if slot.endswith("-content") and ("accordion" in slot or "collapsible" in slot):
        return True
    return tag.get("role") == "region" and _trigger(soup, tag) is not None


HIDING = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!important)?\s*(?=;|$)",
                    re.I)


def open_collapsed(soup) -> None:
    """Scripts stay stripped, so content hidden behind accordions and tabs is made readable
    without them (the user, 2026-12-02). An accordion becomes a native <details open> whose
    <summary> is its trigger (no button inside, so the native toggle works); a tab panel is
    simply shown. Only such panels change: other hidden parts (menus, dialogs) stay hidden."""
    for panel in [t for t in soup.find_all(True) if _is_panel(soup, t)]:
        if panel.has_attr("hidden"):
            del panel["hidden"]
        panel["data-state"] = "open"
        style = HIDING.sub("", str(panel.get("style") or "")).strip("; ")
        panel["style"] = (style + ";" if style else "") + "height:auto;overflow:visible"
        trigger = _trigger(soup, panel)
        if trigger is None or panel.get("role") == "tabpanel" or panel.find_parent("details"):
            continue
        up = {id(a) for a in trigger.parents}
        item = next((a for a in panel.parents if id(a) in up), None)
        if item is None or item.name in ("body", "html", "[document]"):
            continue
        head = next((c for c in item.children if getattr(c, "name", None) and
                     (c is trigger or any(x is c for x in trigger.parents))), None)
        if head is None:
            continue
        details = soup.new_tag("details", attrs={"open": "", "class": "wb-opened"})
        summary = soup.new_tag("summary")
        for el in item.find_all(attrs={"data-state": "closed"}):
            el["data-state"] = "open"
        for btn in ([trigger] if trigger.name == "button" else []) + head.find_all("button"):
            btn.name = "span"
            for attr in ("type", "aria-expanded", "aria-controls"):
                if btn.has_attr(attr):
                    del btn[attr]
        for child in list(item.children):
            child.extract()
            (summary if child is head else details).append(child)
        details.insert(0, summary)
        item.append(details)


def preview_html(html: str, url: str, highlights: list[str]) -> str:
    """Page ready to show: <base> for relative links, no scripts, hits in <mark>."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(ACTIVE_TAGS):
        tag.decompose()
    for tag in soup.find_all("meta"):
        if (tag.get("http-equiv") or "").lower() == "refresh":
            tag.decompose()
    for tag in soup.find_all(True):
        for attr in list(tag.attrs):
            value = str(tag.get(attr, ""))
            if attr.lower().startswith("on") or (
                    attr.lower() in URL_ATTRS
                    and re.sub(r"\s", "", value).lower().startswith(("javascript:", "vbscript:"))):
                del tag[attr]
    open_collapsed(soup)
    head = soup.head
    if head is None:
        head = soup.new_tag("head")
        (soup.html or soup).insert(0, head)
    head.insert(0, soup.new_tag("base", href=url))

    words = sorted({h for h in highlights if h}, key=len, reverse=True)
    if words:
        pattern = re.compile("|".join(map(re.escape, words)))
        for node in list(soup.find_all(string=True)):
            if isinstance(node, Comment) or not isinstance(node, NavigableString):
                continue
            if any(p.name in NO_MARK_PARENTS for p in node.parents):
                continue
            text = str(node)
            if not pattern.search(text):
                continue
            pieces, last = [], 0
            for m in pattern.finditer(text):
                pieces.append(NavigableString(text[last:m.start()]))
                mark = soup.new_tag("mark")
                mark.string = m.group(0)
                pieces.append(mark)
                last = m.end()
            pieces.append(NavigableString(text[last:]))
            for piece in reversed(pieces):
                node.insert_after(piece)
            node.extract()
    return str(soup)


# ---------- reviews ----------

def add_decision(path: Path, target_type: str, target_id: str, decision: str,
                 classification: str, comment: str, reviewer: str = "user",
                 source_hash: str | None = None) -> dict:
    """Validate and append one review decision (Handover §3.5)."""
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {DECISIONS}")
    if classification not in CLASSES:
        raise ValueError(f"classification must be one of {CLASSES}")
    if not (target_id or "").strip():
        raise ValueError("target_id is empty")
    if decision == "reject" and not (comment or "").strip():
        raise ValueError("a reject needs a reason in the comment")
    rec = {"at": _now(), "reviewer": reviewer, "target_type": target_type,
           "target_id": target_id, "decision": decision,
           "classification": classification, "comment": comment,
           "source_hash": source_hash}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def load_decisions(path: Path, target_id: str | None = None) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue   # a broken line must not hide the others
    return [r for r in rows if target_id is None or r["target_id"] == target_id]


# ---------- runs ----------

def save_run(runs_dir: Path, kind: str, exit_code: int, output: str) -> dict:
    if not RUN_KIND.match(kind or ""):
        raise ValueError(f"bad run kind: {kind!r}")
    rec = {"kind": kind, "at": _now(), "exit_code": exit_code, "ok": exit_code == 0,
           "output_tail": "\n".join(output.splitlines()[-40:])}
    runs_dir = Path(runs_dir)
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / f"{kind}_latest.json").write_text(
        json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    with (runs_dir / f"{kind}_history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({k: v for k, v in rec.items() if k != "output_tail"}) + "\n")
    return rec


def last_run(runs_dir: Path, kind: str) -> dict | None:
    p = Path(runs_dir) / f"{kind}_latest.json"
    return json.loads(p.read_text(encoding="utf-8")) if RUN_KIND.match(kind) and p.exists() else None


def _alive(pid: int) -> bool:
    try:                       # our own finished child (a zombie): reap it, it is gone
        done, _ = os.waitpid(pid, os.WNOHANG)
        if done:
            return False
    except ChildProcessError:  # not our child: fall through to the plain check
        pass
    except (OSError, ValueError):
        return False
    try:
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


def acquire_lock(runs_dir: Path, kind: str) -> bool:
    """True if this run may start; False while another run of this kind is active."""
    if not RUN_KIND.match(kind or ""):
        raise ValueError(f"bad run kind: {kind!r}")
    lock = Path(runs_dir) / f"{kind}.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists():
        try:
            if _alive(int(lock.read_text().strip())):
                return False
        except ValueError:
            pass
    lock.write_text(str(os.getpid()), encoding="utf-8")
    return True


def hold_lock(runs_dir: Path, kind: str, pid: int) -> None:
    """Hand the lock to the child process doing the run: it stays taken while that process
    lives, even if the app page reloads and the script that started it stops."""
    if not RUN_KIND.match(kind or ""):
        raise ValueError(f"bad run kind: {kind!r}")
    (Path(runs_dir) / f"{kind}.lock").write_text(str(int(pid)), encoding="utf-8")


def start_run(runs_dir: Path, kind: str, args: list[str], cwd: Path | None = None) -> int | None:
    """Start a command in the background (app.runner writes its exit code when done) and return
    its pid at once; None if a run of this kind is already going. Output: <kind>.log."""
    import subprocess
    import sys
    run_status(runs_dir, kind)            # an unread result of the last run is saved first
    if not acquire_lock(runs_dir, kind):
        return None
    runs_dir = Path(runs_dir)
    exit_file = runs_dir / f"{kind}.exit"
    exit_file.unlink(missing_ok=True)
    root = Path(__file__).resolve().parent.parent
    path = os.pathsep.join(p for p in (str(root), os.environ.get("PYTHONPATH", "")) if p)
    try:
        with (runs_dir / f"{kind}.log").open("w", encoding="utf-8") as out:
            proc = subprocess.Popen([sys.executable, "-m", "app.runner", str(exit_file), *args],
                                    cwd=cwd or root, stdout=out, stderr=subprocess.STDOUT,
                                    env={**os.environ, "PYTHONUNBUFFERED": "1",
                                         "PYTHONPATH": path},
                                    start_new_session=True)
        hold_lock(runs_dir, kind, proc.pid)
    except OSError:
        release_lock(runs_dir, kind)      # never leave the app's own pid holding the lock
        return None
    return proc.pid


def run_status(runs_dir: Path, kind: str) -> dict:
    """{running, log, exit_code}. When a run has just ended, its result is saved (last_run)
    and the lock freed, exactly once."""
    runs_dir = Path(runs_dir)
    log_path, exit_file, lock = (runs_dir / f"{kind}.log", runs_dir / f"{kind}.exit",
                                 runs_dir / f"{kind}.lock")
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    running = False
    if lock.exists():
        try:
            running = _alive(int(lock.read_text().strip()))
        except ValueError:
            running = False
    code = None
    if exit_file.exists():
        try:
            code = int(exit_file.read_text().strip())
        except ValueError:
            code = None
    if not running and lock.exists():
        if code is None:                  # runner killed (sleep, reboot): no exit file
            code = -1
            log += "\n[the run stopped without an exit code: killed or the computer slept]"
        save_run(runs_dir, kind, code, log)
        release_lock(runs_dir, kind)
    return {"running": running, "log": log, "exit_code": code}


def release_lock(runs_dir: Path, kind: str) -> None:
    (Path(runs_dir) / f"{kind}.lock").unlink(missing_ok=True)


# ---------- status ----------

def phase_status(readme_path: Path) -> list[dict]:
    """Rows of the session table in transcripts/README.md."""
    p = Path(readme_path)
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.strip().startswith("|") or len(cells) != 4:
            continue
        if cells[0].lower() == "date" or set(cells[0]) <= set("-: "):
            continue
        rows.append(dict(zip(("date", "phase", "file", "outcome"), cells)))
    return rows


def gaps(facts_dir: Path) -> list[dict]:
    """Missing facts per programme. Filled from Phase 2; empty until then."""
    facts_dir = Path(facts_dir)
    if not facts_dir.is_dir():
        return []
    out = []
    for f in sorted(facts_dir.glob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        for gap in doc.get("gaps", []) if isinstance(doc, dict) else []:
            out.append({"file": f.name, **gap})
    return out

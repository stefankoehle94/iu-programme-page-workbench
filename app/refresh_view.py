"""Workbench side of the 24h freshness loop (IU · 7 owns pipeline/refresh.py; contract
2026-12-02). Read only: 'last checked' per programme and publishing a refreshed version.
While pipeline/refresh.py is not on main, both say so instead of guessing."""
from __future__ import annotations

from app.exception_view import merge_causes, when as plain


def refresh_api():
    """(last_checked, promote_version) from pipeline.refresh, or (None, None)."""
    try:
        from pipeline import refresh
    except ImportError:
        return None, None
    return getattr(refresh, "last_checked", None), getattr(refresh, "promote_version", None)


# The user, 2026-12-02: no CMS is connected, so "Publish" must say plainly what it does.
LOCAL_PUBLISH = ("Local only: marks this version as live inside the Workbench (the copy in "
                 "data/pages/<slug>/, used by the local preview and the A/B tests). The old "
                 "version is archived and the click is logged. Nothing is published to iu.de "
                 "or any CMS.")


def _when(slug: str, root, last_checked):
    """The last-checked time from pipeline.refresh.last_checked ({last_checked, last_rebuilt}
    or a plain time); None when never checked or unreadable."""
    try:
        got = last_checked(slug, root)
    except Exception:            # noqa: BLE001 - a broken run file must not break the page
        return None
    return got.get("last_checked") if isinstance(got, dict) else got


def last_checked_text(slug: str, root, last_checked) -> str:
    if last_checked is None:
        return "Never checked (source check not available yet)"
    when = _when(slug, root, last_checked)
    return f"Last checked {plain(when)}" if when else "Never checked"


def refreshed_versions(open_exc: list[dict]) -> list[dict]:
    """Open 'new version ready' exceptions written by the refresh loop."""
    return [e for e in open_exc if str(e.get("subject", "")).startswith("refresh:")
            and e.get("exception_kind") == "ready_to_publish"]


def publish_version(slug: str, version: str, root, promote_version) -> None:
    """Publish a refreshed version (promote_version logs who=user action=publish). Any problem
    becomes a RuntimeError with a plain message; the version must exist on disk."""
    import re
    from pathlib import Path
    if promote_version is None:
        raise RuntimeError("Publishing a refreshed version is not available yet "
                           "(pipeline/refresh.py is not on main).")
    if not re.fullmatch(r"[\w.-]+", version or "") or version.startswith("."):
        raise RuntimeError(f"not a valid version name: {version!r}")
    if not (Path(root) / "data" / "pages" / slug / "versions" / version).is_dir():
        raise RuntimeError(f"no such version: data/pages/{slug}/versions/{version}")
    try:
        promote_version(slug, version, root)
    except Exception as e:           # noqa: BLE001 - shown to the user, never a crash
        raise RuntimeError(f"Publishing failed: {e}") from e


def last_checked_short(slug: str, root, last_checked) -> str:
    """Compact form for the Pages table: 'today 08:00', 'never' or 'not available yet'."""
    if last_checked is None:
        return "not available yet"
    when = _when(slug, root, last_checked)
    return plain(when) if when else "never"


# ---------- daily source check switches (Stefan, 2026-12-02: off by default) ----------
# config/refresh.yaml (contract from IU · 7): auto_refresh (global) and
# programmes.<slug>.auto_refresh (wins over global). Edited as text so comments survive.

import re as _re
from pathlib import Path as _Path

MODES = ("global", "on", "off")
_SLUG = _re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
NEW_FILE = ("# Daily source check (refresh loop, IU · 7). Off by default (Stefan, 2026-12-02).\n"
            "# Switches in the Workbench: System (all pages) and step 1 of each page.\n"
            "auto_refresh: false\n"
            "programmes: {}\n")


def _load(path: _Path) -> dict:
    import yaml
    try:
        data = yaml.safe_load(_Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def auto_refresh_state(path, slug: str) -> dict:
    """{global, mode: global|on|off, effective} for one programme. No file = off."""
    data = _load(path)
    glob = bool(data.get("auto_refresh", False))
    own = ((data.get("programmes") or {}).get(slug) or {}) if isinstance(
        data.get("programmes"), dict) else {}
    mode = "global" if "auto_refresh" not in own else ("on" if own["auto_refresh"] else "off")
    return {"global": glob, "mode": mode,
            "effective": glob if mode == "global" else mode == "on"}


def set_auto_refresh(path, slug: str | None, mode: str) -> None:
    """slug None = the global switch (mode on/off). A programme: global / on / off. Raises
    ValueError and leaves the file as it was if the layout is unexpected."""
    import yaml
    path = _Path(path)
    if mode not in MODES or (slug is None and mode == "global"):
        raise ValueError(f"mode must be one of {MODES}")
    if slug is not None and not _SLUG.fullmatch(slug or ""):
        raise ValueError(f"bad programme slug: {slug!r}")
    try:
        raw = path.read_bytes().decode("utf-8") if path.exists() else NEW_FILE
        newline = "\r\n" if "\r\n" in raw else "\n"
        text = raw.replace("\r\n", "\n")
        before = yaml.safe_load(text) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        raise ValueError(f"config/refresh.yaml can't be read ({e}); fix the file") from e
    if not isinstance(before, dict):
        raise ValueError("config/refresh.yaml layout is unexpected; edit the file by hand")
    if before.get("programmes") is None and "programmes" in before:
        before["programmes"] = {}
    if not isinstance(before.get("programmes", {}), dict):
        raise ValueError("config/refresh.yaml layout is unexpected; edit the file by hand")
    odd = [s for s, v in before.get("programmes", {}).items()
           if not (isinstance(v, dict) and set(v) == {"auto_refresh"})]
    if slug is not None and odd:
        raise ValueError("The Workbench can only change programmes entries of the form "
                         f"'<slug>: {{auto_refresh: true|false}}'; edit {', '.join(odd)} "
                         "in config/refresh.yaml by hand")
    expected = dict(before)
    if slug is None:
        expected["auto_refresh"] = mode == "on"
        value = "true" if mode == "on" else "false"
        if _re.search(r"(?m)^auto_refresh:", text):
            text = _re.sub(r"(?m)^auto_refresh:[ \t]*[^\s#]*", f"auto_refresh: {value}", text,
                           count=1)
        else:
            text = text.rstrip("\n") + f"\nauto_refresh: {value}\n"
    else:
        progs = dict(before.get("programmes") or {})
        progs.pop(slug, None)
        if mode != "global":
            progs[slug] = {"auto_refresh": mode == "on"}
        expected["programmes"] = progs
        lines = text.splitlines()
        start = next((i for i, ln in enumerate(lines) if _re.match(r"programmes:", ln)), None)
        if start is None:
            lines += ["programmes:"]
            start = len(lines) - 1
        end = start + 1
        while end < len(lines) and (lines[end].startswith(" ") or not lines[end].strip()):
            end += 1
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1                         # keep the blank lines after the block
        block = [f"  {s}:\n    auto_refresh: {'true' if v['auto_refresh'] else 'false'}"
                 for s, v in progs.items()]
        head = "programmes:" + ("" if block else " {}")
        comment = _re.search(r"\s+#.*$", lines[start])     # keep its spacing too
        if comment:
            head += comment.group(0)
        lines[start:end] = [head] + block
        text = "\n".join(lines) + "\n"
    after = yaml.safe_load(text) or {}
    if after.get("programmes") is None and "programmes" in after:
        after["programmes"] = {}
    if after != expected:
        raise ValueError("config/refresh.yaml layout is unexpected; edit the file by hand")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(text.replace("\n", newline).encode("utf-8"))
    tmp.replace(path)


# Control 2026-12-02: these concern keyword volume spend, not the page's correctness.
NOT_BLOCKING_PUBLISH = ("ready_to_publish", "spend_approval", "stale_data", "budget_cap")


def version_ready(root, slug: str, version: str, open_exc: list[dict],
                  card: dict) -> tuple[bool, list[str]]:
    """Control decision 2026-12-02: offer 'Publish this version' only when that version is
    itself ready: its build released it, and no other exception is open for the page.
    Returns (ready, reasons it isn't)."""
    import json
    from pathlib import Path
    path = Path(root) / "data" / "pages" / slug / "versions" / str(version) / "report.json"
    try:
        rep = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, [f"no readable report for this version ({path.name} missing)"]
    reasons = []
    if not isinstance(rep, dict):
        rep = {}
    dec = rep.get("decision") if isinstance(rep.get("decision"), dict) else {}
    status = rep.get("status") or dec.get("status")
    if status != "auto_released":
        reasons.append("This version was not released: "
                       + (dec.get("reason") or f"build status {status or 'unknown'}"))
    for e in merge_causes(open_exc):           # one line per cause
        if e.get("id") != card.get("id") and e.get("exception_kind") not in (
                NOT_BLOCKING_PUBLISH):
            reasons.append(f"Still open: {e.get('reason') or e.get('exception_kind') or 'an exception'}")
    return not reasons, reasons


def last_run_line(runs_dir, slug: str) -> str:
    """Newest run for this page from data/runs: Workbench/CLI Create page runs and source
    checks (refresh) that rebuilt or checked it. '' when none."""
    import json
    from pathlib import Path
    runs_dir = Path(runs_dir)
    found = []
    p = runs_dir / f"create-{slug}_latest.json"
    try:
        r = json.loads(p.read_text(encoding="utf-8"))
        tail = (r.get("output_tail") or "").strip().splitlines()
        found.append((r.get("at", ""), f"Create page: {tail[-1] if tail else ''}"))
    except (OSError, ValueError):
        pass
    for f in sorted(runs_dir.glob("refresh_*.json"))[-50:]:     # the newest 50 are enough
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        mine = slug in (r.get("rebuilt") or []) or r.get("mode") == f"manual:{slug}" or any(
            v.get("slug") == slug for v in r.get("new_versions") or [])
        if mine:
            new = [v for v in r.get("new_versions") or [] if v.get("slug") == slug]
            found.append((r.get("at", ""), "source check" + (
                ", rebuilt, new version waiting" if new else
                ", rebuilt" if slug in (r.get("rebuilt") or []) else ", nothing changed")))
    if not found:
        return ""
    found = [(at or "", what) for at, what in found if at]
    if not found:
        return ""
    at, what = max(found)
    return f"Last run {plain(at)}: {what}"

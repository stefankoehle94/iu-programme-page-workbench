"""Own tracker: check one event and append it to events.jsonl (Handover §6.1).

The browser can only send the fields listed in config/tracking.yaml. Anything else
rejects the whole event, so no personal data can slip in through an extra field.
The server adds ts, simulated and run_id itself.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG = ROOT / "config" / "tracking.yaml"

VARIANT = re.compile(r"^[a-z0-9_-]{1,40}$")
VIEW_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
SECTION = re.compile(r"^[a-z0-9_]{1,40}$")
# Personal-data guard on every text value: e-mail addresses and phone-like digit runs.
LOOKS_PERSONAL = re.compile(r"@|\d{6,}")
CTA_LABEL_MAX = 80


class EventRejected(ValueError):
    """The event breaks a tracking rule and is not stored."""


BUILD_CONFIG = ROOT / "config" / "build.yaml"


def load_tracking_config(path: Path | None = None) -> dict:
    """config/tracking.yaml plus the page section keys from config/build.yaml (read only)."""
    cfg = yaml.safe_load(Path(path or CONFIG).read_text(encoding="utf-8"))
    if "sections" not in cfg and BUILD_CONFIG.exists():
        build = yaml.safe_load(BUILD_CONFIG.read_text(encoding="utf-8"))
        cfg["sections"] = [s["key"] for s in build.get("sections", [])]
    return cfg


def clean_event(raw, cfg: dict, *, known_slugs, ts: str, simulated: bool,
                run_id: str | None = None) -> dict:
    """Return the stored form of one event, or raise EventRejected."""
    if not isinstance(raw, dict):
        raise EventRejected("event must be a JSON object")
    kind = raw.get("event")
    if kind not in cfg["event_types"]:
        raise EventRejected(f"unknown event type: {kind!r}")
    allowed = set(cfg["fields"]["common"]) | set(cfg["fields"].get(kind, []))
    extra = set(raw) - allowed
    if extra:
        raise EventRejected(f"fields not allowed: {sorted(extra)}")
    for key, value in raw.items():
        if isinstance(value, str) and LOOKS_PERSONAL.search(value):
            raise EventRejected(f"{key} looks like personal data")

    page, variant, view_id = raw.get("page"), raw.get("variant"), raw.get("view_id")
    if page not in set(known_slugs):
        raise EventRejected(f"unknown page: {page!r}")
    if not isinstance(variant, str) or not VARIANT.match(variant) or (
            "variants" in cfg and variant not in cfg["variants"]):
        raise EventRejected("bad variant")
    if not isinstance(view_id, str) or not VIEW_ID.match(view_id):
        raise EventRejected("bad view_id")

    intent = raw.get("intent")
    if intent in (None, "", "none"):
        intent = "none"
    elif intent not in cfg["intents"]:
        intent = "other"

    out = {"event": kind, "page": page, "variant": variant, "intent": intent,
           "view_id": view_id}
    if kind == "scroll_depth":
        depth = raw.get("depth")
        if type(depth) is not int or depth not in cfg["scroll_depths"]:
            raise EventRejected("bad depth")
        out["depth"] = depth
    elif kind == "section_reached":
        section = raw.get("section")
        if not isinstance(section, str) or not SECTION.match(section) or (
                "sections" in cfg and section not in cfg["sections"]):
            raise EventRejected("bad section")
        out["section"] = section
    elif kind == "cta_click":
        label = raw.get("cta_label")
        if not isinstance(label, str) or not label.strip() or len(label) > CTA_LABEL_MAX:
            raise EventRejected("bad cta_label")
        # Only known labels are stored; anything else becomes "other", so no free text
        # (a name, say) can reach the log through this field.
        known = set(cfg.get("control_cta_labels", [])) | set(cfg.get("page_cta_labels", []))
        out["cta_label"] = label if label in known else "other"
    out["ts"] = ts
    out["simulated"] = bool(simulated)
    if run_id is not None:
        out["run_id"] = run_id
    return out


def to_line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False, sort_keys=True)


@contextmanager
def locked(path: Path):
    """OS file lock next to the events file: the server and the simulator can both write
    without losing each other's lines."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _append(path: Path, events) -> None:
    with Path(path).open("a", encoding="utf-8") as f:
        for event in events:
            f.write(to_line(event) + "\n")


def _read(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def append_events(path: Path, events) -> None:
    with locked(path):
        _append(path, events)


def read_events(path: Path, simulated: bool | None = None) -> list[dict]:
    """All events; simulated=False gives real events only, True simulated only."""
    events = _read(path)
    if simulated is None:
        return events
    return [e for e in events if bool(e.get("simulated")) is simulated]


def replace_run(path: Path, events: list[dict], run_id: str) -> None:
    """Under the lock: drop earlier lines of run_id, keep all others, append the new run."""
    path = Path(path)
    with locked(path):
        kept = [e for e in _read(path) if e.get("run_id") != run_id]
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.writelines(to_line(e) + "\n" for e in kept + list(events))
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

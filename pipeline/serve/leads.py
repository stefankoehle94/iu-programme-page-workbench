"""Mock lead capture (spec §4.7; plan W1). One adapter, chosen in config/settings.yaml
`leads.adapter`; "mock" appends one line to data/leads/<programme>.jsonl, marked "mock": true.
Nothing leaves the computer. Only the contract's fields are kept: anything else a client sends
(an IP address, a header) is dropped, never stored.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parents[2]
TEXT_FIELDS = ("interest", "first_name", "last_name", "email", "phone")
MAX_LEN = 200
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
EMAIL = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")
_LOCK = threading.Lock()


class LeadRejected(ValueError):
    """The entry is invalid; the message says why in plain German for the form."""


def _settings(root: Path) -> dict:
    s = read_yaml(root / "config" / "settings.yaml") or {}
    return s.get("leads") or {}


def _slugs(root: Path) -> set[str]:
    from pipeline import registry
    return {p["slug"] for p in registry.programme_list(root)}


def clean(programme: str, entry: dict, root: Path) -> dict:
    """The stored entry, or LeadRejected. Keeps the contract's fields only."""
    if not isinstance(programme, str) or not SLUG.fullmatch(programme) or programme not in _slugs(root):
        raise LeadRejected("Unbekannter Studiengang.")
    if not isinstance(entry, dict):
        raise LeadRejected("Ungültige Eingabe.")
    out = {}
    for k in TEXT_FIELDS:
        v = entry.get(k)
        v = "" if v is None else v
        if not isinstance(v, str) or len(v) > MAX_LEN:
            raise LeadRejected("Ein Feld ist zu lang oder ungültig.")
        out[k] = v.strip()
    if not out["email"]:
        raise LeadRejected("Bitte gib Deine E-Mail-Adresse an.")
    if not EMAIL.fullmatch(out["email"]):
        raise LeadRejected("Bitte prüfe Deine E-Mail-Adresse.")
    fa = entry.get("finder_answers") or {}
    if not isinstance(fa, dict) or len(fa) > 20 or not all(
            isinstance(k, str) and isinstance(v, str) and len(k) <= 60 and len(v) <= MAX_LEN
            for k, v in fa.items()):
        raise LeadRejected("Ungültige Antworten aus dem Studienmodell-Finder.")
    return {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "programme": programme, **out, "finder_answers": dict(fa), "mock": True}


def _key(lead: dict) -> tuple:
    """Same entry = every field the same (a new phone or finder answer is a new entry)."""
    return (*(str(lead.get(k, "")).lower() for k in TEXT_FIELDS),
            json.dumps(lead.get("finder_answers") or {}, sort_keys=True))


class MockAdapter:
    """data/leads/<programme>.jsonl; the very same entry sent twice is stored once."""

    def __init__(self, folder: Path):
        self.folder = folder

    def save(self, lead: dict) -> dict:
        f = self.folder / f"{lead['programme']}.jsonl"
        key = _key(lead)
        with _LOCK:
            if f.exists():
                for line in f.read_text("utf-8").splitlines():
                    try:
                        old = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(old, dict) and _key(old) == key:
                        return old
            self.folder.mkdir(parents=True, exist_ok=True)
            with f.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(lead, ensure_ascii=False) + "\n")
        return lead


def adapter(root: Path = ROOT):
    cfg = _settings(root)
    kind = cfg.get("adapter", "mock")
    if kind != "mock":
        raise ValueError(f"unknown lead adapter: {kind!r} (only 'mock' is built)")
    return MockAdapter(root / (cfg.get("path") or "data/leads"))


def save_lead(programme: str, entry: dict, root: Path = ROOT) -> dict:
    """Store one lead through the configured adapter; returns the stored entry."""
    store = adapter(root)                      # an unknown adapter fails before anything else
    return store.save(clean(programme, entry, root))


TOKEN = re.compile(r"^[0-9a-f]{16}$")


def lead_token(lead: dict) -> str:
    """The link token of a saved lead (`?lt=` in a follow-up link): 16 hex characters of a hash of
    programme + e-mail. It is not a secret; it only tells the server "this visitor is a known
    lead" (stage deciding), so a guess gains nothing but a different second button."""
    key = f"{lead.get('programme', '')}\n{str(lead.get('email', '')).strip().lower()}"
    return hashlib.sha256(key.encode("utf-8"), usedforsecurity=False).hexdigest()[:16]


def known_lead(root: Path, programme: str, token: str) -> bool:
    """True when `token` belongs to a lead saved for this programme (never raises)."""
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        return False
    if not isinstance(programme, str) or not SLUG.fullmatch(programme):
        return False
    try:
        f = Path(root) / (_settings(Path(root)).get("path") or "data/leads") / f"{programme}.jsonl"
        lines = f.read_text("utf-8").splitlines()
    except (OSError, ValueError):                 # no settings / no lead file: nobody is known
        return False
    for line in lines:
        try:
            lead = json.loads(line)
        except ValueError:
            continue
        if isinstance(lead, dict) and hmac.compare_digest(lead_token(lead), token):
            return True
    return False

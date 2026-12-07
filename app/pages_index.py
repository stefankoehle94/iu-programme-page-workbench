"""One row per programme for the Overview (reset 2026-12-02: one overview page per programme).

  programme_rows(progs, root) -> [{programme, name, degree, page_id, built, status, score, path,
                                   built_at, open_items, log_broken, url}]
      status: "no page yet" (the normal start) | "released" | "published (local)" | "held back"
              | "status unknown"
  resolve_kwargs(exc, choice, reason) -> decision lines for the plain buttons on a card
Read only. Nothing missing is ever shown as settled.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import yaml

from app import exception_view
from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parent.parent

STATUS = {"auto_released": "released", "published": "published (local)"}


def _log(slug: str, root: Path) -> tuple[list[dict], bool]:
    from pipeline.decisions import load_decisions_safe
    log, broken = load_decisions_safe(root / "data" / "decisions", slug)
    if log is None or broken or not all(isinstance(d, dict) for d in log):
        return [], True
    return log, False


def _report(page_dir: Path) -> dict:
    try:
        rep = json.loads((page_dir / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rep if isinstance(rep, dict) else {}


def _score(rep: dict):
    rounds = ([r for r in rep["rounds"] if isinstance(r, dict)]
              if isinstance(rep.get("rounds"), list) else [])
    kept = rep.get("passed_round") or rep.get("kept_round") or len(rounds)
    if not rounds or not isinstance(kept, int) or not 0 < kept <= len(rounds):
        return None
    total = (rounds[kept - 1].get("score") or {}).get("total")
    ok = isinstance(total, (int, float)) and not isinstance(total, bool) and math.isfinite(total)
    return total if ok else None


def _blockers(rep: dict, root: Path) -> list[str]:
    """The failed gates holding the page back, by check label (the user: lead with checks)."""
    from app.page_checks import blocking_labels
    try:
        cfg = load_yaml(Path(root) / "config" / "build.yaml")
    except (OSError, yaml.YAMLError):
        cfg = {}
    return blocking_labels(rep, cfg)


def programme_rows(progs: list[dict], root=ROOT) -> list[dict]:
    from pipeline.decisions import open_exceptions
    root = Path(root)
    rows = []
    for prog in progs:
        slug = prog["slug"]
        page_dir = root / "data" / "pages" / slug
        path = page_dir / "default.html"
        built = path.is_file()
        rep = _report(page_dir) if built else {}
        dec = rep.get("decision") if isinstance(rep.get("decision"), dict) else {}
        st = rep.get("status") or dec.get("status")
        log, broken = _log(slug, root)
        if built and st in ("auto_released", "exception") and not broken:
            # every issue resolved or accepted = released, with no rebuild (2026-12-07)
            from app import issues_view
            eff = issues_view.effective_for(slug, root, rep, log)
            st = (eff or {}).get("status") or st
        rows.append({
            "programme": slug, "name": prog.get("name") or slug, "degree": prog.get("degree") or "",
            "page_id": f"{slug}__overview", "built": built, "path": path if built else None,
            "status": ("no page yet" if not built else STATUS.get(st, "held back") if st
                       else "status unknown"),
            "score": _score(rep) if built else None, "built_at": rep.get("built_at"),
            "reason": dec.get("reason") or "",
            "blockers": _blockers(rep, root) if built and st != "auto_released" else [],
            "open_items": exception_view.merge_causes(open_exceptions(log)),
            "log_broken": broken, "url": prog.get("hub_url") or None,
            # kept for screens that read a page row
            "key": "overview:", "label": "Overview", "page_type": "overview", "scope": "",
            "stale": None, "stale_reason": None, "registry_broken": False,
        })
    return rows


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

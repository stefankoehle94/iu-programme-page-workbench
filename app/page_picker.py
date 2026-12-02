"""'Our page' picker (the user, 2026-12-02): every page of the programme's tree, in tree order,
each with its own status and score and its iu.de 'Before' page where one was saved.

The tree and the output folders come from pipeline.build.request (Page builder), the readable
names from the layers file labels (Fact checking). A tree page that isn't written yet is listed
as 'Not built yet', never hidden. Read only.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import yaml

from app import review

ROOT = Path(__file__).resolve().parent.parent
SHOWN_TYPES = ("overview", "study_model", "variant")     # sea_landing only once it is built


def _norm(url) -> str:
    return str(url or "").strip().rstrip("/").lower()


def _segments() -> dict:
    try:
        cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    except OSError:
        return {}
    return (cfg or {}).get("model_url_segments") or {}


def _report(folder: Path) -> dict:
    try:
        rep = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rep if isinstance(rep, dict) else {}


def _score(rep: dict):
    """Total score of the round the build kept (same rule as the page builder's rationale)."""
    rounds = rep.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        return None
    n = rep.get("passed_round") or rep.get("kept_round") or len(rounds)
    rnd = rounds[n - 1] if isinstance(n, int) and 0 < n <= len(rounds) else rounds[-1]
    score = rnd.get("score") if isinstance(rnd, dict) else None
    total = score.get("total") if isinstance(score, dict) else None
    return total if isinstance(total, (int, float)) and not isinstance(total, bool) else None


def _tree_rows(slug: str, root: Path) -> list[dict] | None:
    """The Page builder's data/pages/<slug>/tree.json pages, or None when missing or broken.
    A path outside data/pages/<slug>/ is dropped (never opened)."""
    try:
        data = json.loads((root / "data" / "pages" / slug / "tree.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list):
        return None
    base = (root / "data" / "pages" / slug).resolve()
    rows = []
    for x in pages:
        if not (isinstance(x, dict) and isinstance(x.get("page_type"), str)
                and isinstance(x.get("scope", ""), str)):
            continue
        path = None
        if isinstance(x.get("path"), str):
            try:
                cand = (root / x["path"]).resolve()
            except (OSError, ValueError):             # NUL byte, too long: never opened
                cand = None
            if cand is not None and cand.is_relative_to(base):
                path = cand
        rows.append({**x, "scope": str(x.get("scope") or "").strip("/"), "_path": path})
    return rows or None


def our_pages(slug: str, root, layers, sources: list[dict], page_types: dict | None = None
              ) -> list[dict]:
    """[{key, label, page_type, scope, switch, path, built, status, score, reason, before}].
    Order, paths, status and score from the Page builder's tree.json when it exists; else
    computed from the tree (requests_for/output_dir). 'built' always checks the file itself."""
    from pipeline.build.request import output_dir, requests_for
    from pipeline.page_selection import SWITCHABLE, load, state
    root = Path(root)
    sel = load(slug, root)
    layers = [x for x in layers if isinstance(x, dict) and isinstance(x.get("layer"), str)
              and isinstance(x.get("scope", ""), str)] if isinstance(layers, list) else None
    tree = _tree_rows(slug, root)
    labels = review.layer_labels(layers) or review.layer_labels(tree)
    seg = _segments()
    url_of = {str(x.get("scope") or "").strip("/"): x.get("url")
              for x in layers or [] if isinstance(x, dict)}
    by_url = {_norm(s.get("url")): s["id"] for s in sources or [] if s.get("url")}
    if tree:
        rows = [(x["page_type"], x["scope"], x["_path"], x) for x in tree]
    else:
        rows = []
        for req in requests_for(slug, layers, page_types):
            rows.append((req.get("page_type"), str(req.get("scope") or "").strip("/"),
                         output_dir(req, root) / "default.html", {}))
    out = []
    for ptype, scope, path, idx in rows:
        built = bool(path) and path.is_file()
        if ptype not in SHOWN_TYPES and not built:
            continue
        rep = _report(path.parent) if built else {}
        dec = rep.get("decision") if isinstance(rep.get("decision"), dict) else {}
        label = ("Overview" if ptype == "overview" else
                 review.scope_label({"scope": scope}, seg, labels) or ptype.replace("_", " "))
        out.append({"key": f"{ptype}:{scope}", "label": label, "page_type": ptype,
                    "request_id": idx.get("request_id") if isinstance(idx.get("request_id"), str)
                    else None,
                    "switch": state(sel, ptype, scope) if ptype in SWITCHABLE else None,
                    "scope": scope, "path": path, "built": built,
                    "status": (idx.get("status") if isinstance(idx.get("status"), str) else None)
                    or rep.get("status") or dec.get("status"),
                    "score": idx["score"] if isinstance(idx.get("score"), (int, float))
                    and not isinstance(idx.get("score"), bool)
                    and math.isfinite(idx["score"]) else _score(rep),
                    "reason": dec.get("reason") or "",
                    "stale": idx.get("stale") if isinstance(idx.get("stale"), bool) else None,
                    "stale_reason": idx.get("stale_reason") if isinstance(idx.get("stale_reason"), str)
                    else None,
                    "before": by_url.get(_norm(url_of.get(scope))) if scope in url_of else
                    (by_url.get(_norm(url_of.get(""))) if ptype == "overview" else None)})
    return out


SWITCH_WORD = {"on": "", "off": "removed", "waits": "waits for your decision"}


def option_label(page: dict) -> str:
    """'Duales Studium · building (not built yet)'; off / waits pages say only their state."""
    word = SWITCH_WORD.get(page.get("switch") or "on", "")
    text = page["label"] + (f" · {word}" if word else "")
    if not page.get("built") and page.get("switch") in (None, "on"):
        text += " (not built yet)"
    return text


SWITCH_TEXT = {"off": "Removed by you: not built",
               "waits": "Waits for your decision: found on iu.de later; not built until you "
                        "add it"}


def status_line(page: dict) -> str:
    if not page.get("built"):
        return SWITCH_TEXT.get(page.get("switch"), "Not built yet")
    status, score = page.get("status"), page.get("score")
    if not status:
        return "Built · no report yet"
    word = "Released" if status == "auto_released" else "Held back"
    parts = [word] + ([f"score {score:.1f}"] if isinstance(score, (int, float)) else [])
    if word == "Held back" and page.get("reason"):
        parts.append(page["reason"])
    return " · ".join(parts)

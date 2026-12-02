"""'Our page' picker (the user, 2026-12-02): every page of the programme's tree, in tree order,
each with its own status and score and its iu.de 'Before' page where one was saved.

The tree and the output folders come from pipeline.build.request (Page builder), the readable
names from the layers file labels (Fact checking). A tree page that isn't written yet is listed
as 'Not built yet', never hidden. Read only.
"""
from __future__ import annotations

import json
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


def our_pages(slug: str, root, layers, sources: list[dict], page_types: dict | None = None
              ) -> list[dict]:
    """[{key, label, page_type, scope, path, built, status, score, reason, before}]"""
    from pipeline.build.request import output_dir, requests_for
    root = Path(root)
    layers = [x for x in layers if isinstance(x, dict) and isinstance(x.get("layer"), str)
              and isinstance(x.get("scope", ""), str)] if isinstance(layers, list) else None
    labels = review.layer_labels(layers)
    seg = _segments()
    url_of = {str(x.get("scope") or "").strip("/"): x.get("url")
              for x in layers or [] if isinstance(x, dict)}
    by_url = {_norm(s.get("url")): s["id"] for s in sources or [] if s.get("url")}
    out = []
    for req in requests_for(slug, layers, page_types):
        ptype, scope = req.get("page_type"), str(req.get("scope") or "").strip("/")
        folder = output_dir(req, root)
        built = (folder / "default.html").is_file()
        if ptype not in SHOWN_TYPES and not built:
            continue
        rep = _report(folder) if built else {}
        dec = rep.get("decision") if isinstance(rep.get("decision"), dict) else {}
        label = ("Overview" if ptype == "overview" else
                 review.scope_label({"scope": scope}, seg, labels) or ptype.replace("_", " "))
        out.append({"key": f"{ptype}:{scope}", "label": label, "page_type": ptype,
                    "scope": scope, "path": folder / "default.html", "built": built,
                    "status": rep.get("status") or dec.get("status"), "score": _score(rep),
                    "reason": dec.get("reason") or "",
                    "before": by_url.get(_norm(url_of.get(scope))) if scope in url_of else
                    (by_url.get(_norm(url_of.get(""))) if ptype == "overview" else None)})
    return out


def status_line(page: dict) -> str:
    if not page.get("built"):
        return "Not built yet"
    status, score = page.get("status"), page.get("score")
    if not status:
        return "Built · no report yet"
    word = "Released" if status == "auto_released" else "Held back"
    parts = [word] + ([f"score {score:.1f}"] if isinstance(score, (int, float)) else [])
    if word == "Held back" and page.get("reason"):
        parts.append(page["reason"])
    return " · ".join(parts)

"""Continuous keyword research per page (Handover §10 Workbench v2, step 4).

Suggestions come only from saved public pages (IU's own FAQ questions, headings, and
programme x study model), each with its source. The pipeline picks with a logged reason before anything enters
config/keywords.yaml. Conversion per keyword is filled from tracking (Phases 7-8).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.fetch import verify_snapshot


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _own_sources(slug: str, sources_dir: Path):
    for d in sorted(Path(sources_dir).iterdir()) if Path(sources_dir).is_dir() else []:
        meta = d / "meta.json"
        if d.is_dir() and meta.exists() and not verify_snapshot(d):
            m = json.loads(meta.read_text(encoding="utf-8"))
            if m.get("programme") == slug:
                yield d, m


def suggest_keywords(slug: str, name: str, sources_dir: Path, out_dir: Path,
                     existing: list[str] | None = None) -> list[dict]:
    """One suggestion run: candidates from this page's saved sources, flagged new or seen."""
    seen_lower = {k.lower() for k in existing or []}
    rows, keys = [], set()

    def add(keyword: str, kind: str, source_id: str):
        kw = _clean(keyword)
        if 3 <= len(kw) <= 120 and kw.lower() not in seen_lower and kw.lower() not in keys:
            keys.add(kw.lower())
            rows.append({"keyword": kw, "kind": kind, "source_id": source_id,
                         "conversion": None})

    for d, meta in _own_sources(slug, sources_dir):
        if meta.get("model"):
            add(f"{name} {meta['model'].replace('-', ' ').title()}", "programme_x_model", d.name)
        text = (d / "text.txt").read_text(encoding="utf-8")
        for q in re.findall(r"^F: (.+)$", text, re.M):
            add(q, "faq_question", d.name)
        soup = BeautifulSoup((d / "snapshot.html").read_text(encoding="utf-8"), "html.parser")
        for h in soup.find_all(["h2", "h3"]):
            heading = _clean(h.get_text(" "))
            if name.lower() in heading.lower() or heading.endswith("?"):
                add(heading, "heading", d.name)   # only headings about this page's topic

    order = {"programme_x_model": 0, "faq_question": 1, "heading": 2}
    rows.sort(key=lambda r: order.get(r["kind"], 9))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    previous = set()
    for f in out_dir.glob(f"{slug}_*.json"):
        previous |= {r["keyword"].lower() for r in json.loads(f.read_text(encoding="utf-8"))}
    for r in rows:
        r["new"] = r["keyword"].lower() not in previous
    stamp = _now().replace(":", "-")
    (out_dir / f"{slug}_{stamp}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    return rows


def approve_keywords(keywords_path: Path, log_path: Path, slug: str, keywords: list[str],
                     reason: str, who: str = "user") -> dict:
    """Add approved keywords to the page's brief; header comments survive; logged."""
    keywords = [_clean(k) for k in keywords if _clean(k)]
    if not keywords:
        raise ValueError("pick at least one keyword")
    if not (reason or "").strip():
        raise ValueError("say why (reason is empty)")
    path = Path(keywords_path)
    text = path.read_text(encoding="utf-8")
    header = "".join(l for l in text.splitlines(True) if l.startswith("#"))
    data = yaml.safe_load(text) or {}
    pages = data.get("pages") or {}
    current = pages.get(slug) or []
    added = [k for k in keywords if k.lower() not in {c.lower() for c in current}]
    if not added:
        raise ValueError("all of these are already in the brief")
    pages[slug] = current + added
    data["pages"] = pages
    path.write_text(header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                    encoding="utf-8")
    rec = {"at": _now(), "who": who, "key": "keywords", "path": str(path.name),
           "reason": reason.strip(), "diff": f"+ {slug}: {added}"}
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    with Path(log_path).open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec

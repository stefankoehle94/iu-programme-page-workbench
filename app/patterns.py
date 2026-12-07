"""Patterns across pages and programmes (v3 overview, approved 2026-12-02): the same problem the
writer/reviser hit on many pages is a signal for a rule. Counts the diagnosis names in every
page's report rounds (data/pages/**/report.json, old versions excluded).

  diagnosis_patterns(root, min_pages=3) -> [{name, label, pages, of_pages, programmes,
                                             fixed, still_failing}]  most pages first
Only gate failures count: score notes ("partly backed") sit on nearly every page and would drown
the real patterns.
"fixed" = the problem was in some round but not in the round the build kept (the reviser fixed
it); "still_failing" = still in that round. Read only; proposals go through the rule loop.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Plain names for the diagnosis keys the Page builder writes; unknown keys show as they are.
LABELS = {"keyword_minimum": "Keyword minimum missed",
          "keyword_fit": "Keywords fit the page only partly",
          "keyword_placement": "Keyword not in title/heading",
          "price_label": "Price sentence without its label (e.g. “regulär”)",
          "support": "A sentence only partly backed by its quote",
          "coverage": "A deciding question only partly answered",
          "readability": "Hard to read",
          "claims_cited": "A claim without a cited fact",
          "models_offered": "A study model the programme doesn't offer",
          "external_framing": "Outside-world fact not framed as one"}


def _live_dirs(root: Path, slug: str) -> dict[Path, str]:
    """Folders of the pages that count (built, not removed by the user) -> page label."""
    from app import page_picker
    return {p["path"].parent.resolve(): p["label"]
            for p in page_picker.our_pages(slug, root, None, [], None)
            if p["built"] and p.get("switch") != "off"}


def _reports(root: Path, slugs=None):
    base = root / "data" / "pages"
    if slugs is None:
        slugs = sorted(d.name for d in base.iterdir() if d.is_dir()) if base.is_dir() else []
    for slug in slugs:
        home = (base / slug).resolve()
        for d, label in sorted(_live_dirs(root, slug).items()):
            rel = d.relative_to(home).as_posix() if d.is_relative_to(home) else d.name
            yield slug, ("" if rel == "." else rel), label, d / "report.json"


def _load(items):
    for prog, rel, label, p in items:
        try:
            rep = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(rep, dict):
            yield prog, rel, label, rep


def _cause(rounds: list, name: str) -> str:
    for r in rounds:
        for d in r.get("diagnosis") or []:
            if isinstance(d, dict) and d.get("name") == name and isinstance(d.get("cause"), str):
                return d["cause"]
    return ""


def _names(rnd) -> set[str]:
    diag = rnd.get("diagnosis") if isinstance(rnd, dict) else None
    return {d["name"] for d in diag or [] if isinstance(d, dict)
            and isinstance(d.get("name"), str) and d.get("kind", "gate") == "gate"}


def _kept(rep: dict, rounds: list):
    n = rep.get("passed_round") or rep.get("kept_round") or len(rounds)
    return rounds[n - 1] if isinstance(n, int) and 0 < n <= len(rounds) else rounds[-1]


def diagnosis_patterns(root=ROOT, min_pages: int = 3, slugs=None) -> list[dict]:
    """slugs: the programmes to count (default: every folder under data/pages). Pages the user
    removed are not counted, nor old versions."""
    root = Path(root)
    stats: dict[str, dict] = {}
    total = 0
    for prog, rel, label, rep in _load(_reports(root, slugs)):
        total += 1
        rounds = [r for r in rep.get("rounds") or [] if isinstance(r, dict)] \
            if isinstance(rep.get("rounds"), list) else []
        if not rounds:
            continue
        seen = set().union(*(_names(r) for r in rounds))
        last = _names(_kept(rep, rounds))
        for name in seen:
            s = stats.setdefault(name, {"name": name, "label": LABELS.get(name, name),
                                        "pages": 0, "programmes": set(), "fixed": 0,
                                        "still_failing": 0, "proof": []})
            s["pages"] += 1
            s["proof"].append({"programme": prog, "page": rel, "label": label,
                               "rounds": [i for i, r in enumerate(rounds, 1) if name in _names(r)],
                               "still_failing": name in last, "cause": _cause(rounds, name)})
            s["programmes"].add(prog)
            s["still_failing" if name in last else "fixed"] += 1
    why = (f"Counted because the same check failed on {min_pages} or more pages in some round: "
           "a writer rule could stop it at the source instead of a reviser round per page.")
    out = [{**s, "check": s["name"], "why": why, "of_pages": total,
            "programmes": sorted(s["programmes"])}
           for s in stats.values() if s["pages"] >= min_pages]
    return sorted(out, key=lambda s: (-s["pages"], s["name"]))

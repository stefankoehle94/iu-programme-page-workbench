"""Lighthouse check on a built page (config/lighthouse.yaml). No run means "not run", never pass."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pipeline.checks.text import CheckResult, not_run

NAME = "lighthouse"
METRIC_WORDS = {"lcp_ms": ("Largest Contentful Paint", "ms"), "cls": ("Layout shift", ""),
                "tbt_ms": ("Total Blocking Time", "ms")}
MAX_AUDIT_LINES = 5


def load_result(page_dir: Path) -> dict | None:
    """lighthouse.json next to a page, or None if missing or unreadable. Adds the current
    page's fingerprint, so check_lighthouse can tell a result made on an older page."""
    try:
        data = json.loads((Path(page_dir) / "lighthouse.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        data["current_page_sha256"] = hashlib.sha256(
            (Path(page_dir) / "default.html").read_bytes()).hexdigest()
    except OSError:
        data["current_page_sha256"] = None
    return data


def _num(v) -> str:
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def check_lighthouse(result: dict | None, cfg: dict) -> CheckResult:
    kind = cfg.get("check_kind", "score")
    factors, cats = cfg.get("form_factors") or [], cfg.get("categories") or []
    th = cfg.get("thresholds") or {}
    if not factors or not cats:      # nothing to check is never a pass
        return not_run(NAME, kind, "no form factors or categories in config/lighthouse.yaml",
                       {"form_factors": list(factors)})
    missing_th = [k for k in [*cats, *METRIC_WORDS] if not isinstance(th.get(k), (int, float))]
    if missing_th:
        return not_run(NAME, kind, f"no threshold for {', '.join(missing_th)}",
                       {"form_factors": list(factors)})
    if not result:
        return not_run(NAME, kind, "no Lighthouse result for this page", {"form_factors": []})
    if "current_page_sha256" in result and result.get("page_sha256") != result["current_page_sha256"]:
        return not_run(NAME, kind, "the result is from an older version of the page (stale)",
                       {"form_factors": list(factors)})
    results = result.get("results") or {}
    for ff in factors:
        r = results.get(ff)
        if not isinstance(r, dict):
            return not_run(NAME, kind, f"no {ff} result", {"form_factors": sorted(results)})
        if r.get("error"):
            return not_run(NAME, kind, f"{ff} run failed: {r['error']}",
                           {"form_factors": sorted(results)})

    issues, lowest, audits = [], None, []
    for ff in factors:
        r = results[ff]
        scores, metrics = r.get("scores") or {}, r.get("metrics") or {}
        for cat in cats:
            s = scores.get(cat)
            if not isinstance(s, (int, float)):
                issues.append(f"{ff}: {cat} score is missing")
                continue
            lowest = s if lowest is None else min(lowest, s)
            if s < th[cat]:
                issues.append(f"{ff}: {cat} {_num(s)} is below {_num(th[cat])}")
        for key, (words, unit) in METRIC_WORDS.items():
            v = metrics.get(key)
            if not isinstance(v, (int, float)):
                issues.append(f"{ff}: {words} ({key}) is missing")
            elif v > th[key]:
                shown = round(v) if unit == "ms" else round(v, 3)
                issues.append(f"{ff}: {words} {_num(shown)}{unit} is above {_num(th[key])}{unit}")
        audits += r.get("failing") or []

    if issues:
        seen, lines = set(), []
        for a in sorted(audits, key=lambda a: (not a.get("fixable"), a.get("score") or 0)):
            line = a.get("plain") or a.get("title") or a.get("id")
            if line and line not in seen:
                seen.add(line)
                lines.append(line)
        issues += lines[:MAX_AUDIT_LINES]
    return CheckResult(NAME, kind, not issues, lowest, issues,
                       input={"form_factors": list(factors)},
                       checked=f"{len(factors)} form factors × {len(cats)} categories "
                               f"plus LCP, CLS and TBT")

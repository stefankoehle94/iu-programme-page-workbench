"""Lighthouse check on a built page (config/lighthouse.yaml). No run means "not run", never pass.
Switched off since 2026-12-07 (`enabled: false`); kept for docs/lighthouse.md."""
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
    from pipeline.lighthouse import variants_sha256
    data["current_variants_sha256"] = variants_sha256(Path(page_dir))
    from pipeline.lighthouse import live_set
    data["current_live"] = live_set(Path(page_dir))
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


NO_SHIFT = "no_layout_shift"


def check_no_layout_shift(result: dict | None, cfg: dict) -> CheckResult:
    """Gate: no view of a page with variations shifts its layout (CLS above thresholds.cls in
    config/lighthouse.yaml, per view and form factor). Missing or failed data is "not run"."""
    factors, limit = cfg.get("form_factors") or [], (cfg.get("thresholds") or {}).get("cls")
    if not factors or not isinstance(limit, (int, float)):
        return not_run(NO_SHIFT, "gate", "no form factors or no cls threshold in config/lighthouse.yaml",
                       {"form_factors": list(factors)})
    if not result:
        return not_run(NO_SHIFT, "gate", "no Lighthouse result for this page", {"views": 0})
    if "current_page_sha256" in result and result.get("page_sha256") != result["current_page_sha256"]:
        return not_run(NO_SHIFT, "gate", "the result is from an older version of the page (stale)",
                       {"views": len(result.get("views") or {})})
    if "current_variants_sha256" in result \
            and result.get("variants_sha256") != result["current_variants_sha256"]:
        return not_run(NO_SHIFT, "gate", "the views were audited on other variations (stale)",
                       {"views": len(result.get("views") or {})})
    if "current_live" in result and result.get("live") != result["current_live"]:
        return not_run(NO_SHIFT, "gate", "the views were audited for another set of live interests "
                       "(stale): run Lighthouse again", {"views": len(result.get("views") or {})})
    views = result.get("views")
    if not isinstance(views, dict) or not views:
        return not_run(NO_SHIFT, "gate", "the result has no per-view layout shift (page was not audited on its views)",
                       {"views": 0})
    issues, missing = [], []
    for name, v in sorted(views.items()):
        if not isinstance(v, dict) or not isinstance(v.get("results"), dict):
            missing.append(f"view {name}: unreadable result")
            continue
        who = f"view {v.get('interest', name)} × {v.get('stage', '')}".rstrip(" ×")
        for ff in factors:
            r = v["results"].get(ff)
            cls = ((r or {}).get("metrics") or {}).get("cls") if isinstance(r, dict) else None
            if not isinstance(r, dict) or r.get("error") or not isinstance(cls, (int, float)):
                why = (r or {}).get("error") if isinstance(r, dict) and r.get("error") else "no CLS value"
                missing.append(f"{who} ({ff}): {why}")
            elif cls > limit:
                issues.append(f"{who} ({ff}): layout shift {_num(round(cls, 3))} is above {_num(limit)}")
    n = len(views)
    if issues:       # a real shift is a fail even if another view has no data
        return CheckResult(NO_SHIFT, "gate", False, None, issues + missing,
                           input={"form_factors": list(factors), "views": n},
                           checked=f"CLS on {n} views × {len(factors)} form factors")
    if missing:
        return not_run(NO_SHIFT, "gate", "; ".join(missing),
                       {"form_factors": list(factors), "views": n})
    return CheckResult(NO_SHIFT, "gate", True, None, [],
                       input={"form_factors": list(factors), "views": n},
                       checked=f"CLS on {n} views × {len(factors)} form factors")

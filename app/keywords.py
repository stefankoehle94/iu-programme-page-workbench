"""A page's keywords for the Workbench (Handover §10 step 4): the keyword file the pipeline
wrote (data/keywords/<slug>.json), the keyword check on a page, and the view with the user's
decisions. Keyword research itself lives in pipeline/keywords."""
from __future__ import annotations

import json
from pathlib import Path




KEYWORDS_DIR = Path(__file__).resolve().parent.parent / "data" / "keywords"


def _keyword_file(slug: str, keywords_dir: Path | None) -> dict:
    """data/keywords/<slug>.json (agreed shape 2026-12-02). Missing or broken -> {}."""
    path = Path(keywords_dir or KEYWORDS_DIR) / f"{slug}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) and isinstance(data.get("keywords", []), list) else {}


def _user_decisions(decisions: list[dict]) -> dict[str, dict]:
    """The user's latest step-4 overrule per keyword (later lines win)."""
    return {d["subject"]: d for d in decisions if d.get("step") == "seo" and d.get("who") == "user"}


def page_keywords(slug: str, keywords_dir: Path | None = None,
                  decisions: list[dict] | None = None) -> list[str]:
    """Keywords the page checks look for: keyword research's picks minus the ones the user
    dropped. No research yet -> [] (the keyword check then reports 'not run')."""
    if decisions is None:
        from pipeline.decisions import DECISIONS_DIR, load_decisions
        decisions = load_decisions(DECISIONS_DIR, slug)
    user = _user_decisions(decisions)
    return [k["keyword"] for k in _keyword_file(slug, keywords_dir).get("keywords", [])
            if k.get("keyword") and user.get(k["keyword"], {}).get("action") != "drop"]


def keyword_check(html: str, slug: str, keywords_dir: Path | None = None,
                  decisions: list[dict] | None = None):
    """The keyword check for one page. 'No research yet' and 'the user dropped every
    keyword' are both 'not run', each with its own reason."""
    from pipeline.checks.text import check_keywords, not_run
    from pipeline.decisions import safe_slug
    try:
        safe_slug(slug)
    except ValueError:      # a saved page or pattern without a programme: nothing to look for
        return not_run("keywords", "score", "this page has no programme, so there are no "
                       "keywords to look for", {})
    kws = page_keywords(slug, keywords_dir, decisions)
    picked = [k for k in _keyword_file(slug, keywords_dir).get("keywords", []) if k.get("keyword")]
    if not kws and picked:
        return not_run("keywords", "score", f"the user dropped all {len(picked)} keywords "
                       "in step 4, so there is nothing to look for", {"keywords": 0,
                                                                     "dropped": len(picked)})
    return check_keywords(html, kws)


USER_ACTION_TEXT = {"drop": "dropped by the user", "keep_as_primary": "kept as primary by the user",
                    "keep_as_secondary": "kept as secondary by the user"}
INTENT_ORDER = ("transactional", "commercial", "informational", "navigational")


def keyword_view(slug: str, keywords_dir: Path | None, decisions: list[dict]) -> dict:
    """Step 4 (2026-12-02): what the pipeline picked, grouped by search intent, each with
    volume (or 'no volume data'), where it goes on the page, and the logged reason."""
    data = _keyword_file(slug, keywords_dir)
    if not data:
        return {}
    by_id = {d["id"]: d for d in decisions}
    latest_by_kw = {d["subject"]: d for d in decisions if d.get("step") == "seo"}
    users = _user_decisions(decisions)
    groups: dict[str, list[dict]] = {}
    for k in data.get("keywords", []):
        dec = by_id.get(k.get("decision_id")) or latest_by_kw.get(k.get("keyword"), {})
        user = users.get(k.get("keyword"))
        vol = k.get("volume")
        groups.setdefault(k.get("search_intent") or "unknown", []).append({
            "keyword": k.get("keyword"), "priority": k.get("priority"),
            "volume": "no volume data" if vol is None else f"{vol} ({k.get('volume_source')})",
            "goes into": f"{k.get('target')} · {k.get('section')}",
            "reason": dec.get("reason", ""),
            "overruled": USER_ACTION_TEXT.get(user["action"], user["action"]) if user else "",
            "decision_id": k.get("decision_id")})
    order = [i for i in INTENT_ORDER if i in groups] + [i for i in groups if i not in INTENT_ORDER]
    return {i: groups[i] for i in order}

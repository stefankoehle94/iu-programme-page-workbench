"""Placement (spec §6.1): signals in, (interest, stage, channel, reasons) out. Pure: no file,
clock or randomness. All rules (host lists, stage table) come from the spec.

Precedence, highest first: visitor's choice > saved profile > link params (intent) > default for
the interest. The stage is the highest of the candidates (it only moves up):
link `stage`, profile stage, the start stage of the channel (`ch` link param, else the referrer
category), and `deciding` for a known lead.

`lead_token`: place() cannot verify a token (no file access). A non-empty string counts as a known
lead -> stage deciding. Server-side verification is Part C. Hostile or unknown values are ignored
and the reason names only the kind of signal, never the raw value.
"""
from __future__ import annotations

from urllib.parse import urlsplit

DEFAULT = "default"
NONE_CATEGORY = "none"
LINK_KINDS = ("brand_search", "cost_search", "model_ad")


def referrer_category(referrer: str | None, spec: dict) -> str:
    """The category of a referrer, from its host only (path, query and port are never read or
    kept). The most specific listed host wins (mail.google.com is email, not search)."""
    if not isinstance(referrer, str) or not referrer.strip():
        return NONE_CATEGORY
    raw = referrer.strip()
    try:
        parts = urlsplit(raw if "//" in raw else "//" + raw)
        if parts.scheme not in ("", "http", "https"):
            return NONE_CATEGORY
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return NONE_CATEGORY
    if not host:
        return NONE_CATEGORY
    best, best_len = NONE_CATEGORY, 0
    cats = ((spec.get("signals") or {}).get("referrer_categories")) or {}
    for category, hosts in cats.items():
        for h in hosts or []:
            h = str(h).lower()
            if (host == h or host.endswith("." + h)) and len(h) > best_len:
                best, best_len = category, len(h)
    return best


def _stage_order(spec: dict) -> list[str]:
    return list((spec.get("stages") or {})) or ["exploring", "comparing", "deciding"]


def place(signals: dict, spec: dict, page: dict) -> dict:
    """Decide the view for one visit: {"interest", "stage", "channel", "reasons"}."""
    signals = signals if isinstance(signals, dict) else {}
    reasons: list[str] = []
    interests = set((spec.get("interests") or {}))
    order = _stage_order(spec)
    rules = (spec.get("signals") or {}).get("stage_rules") or {}
    start = rules.get("start") or {}
    available = set((((page.get("variants") or {}).get("slots") or {}).get("hero_hook") or {})
                    .get("alternatives") or {})

    # interest: the first signal that names an interest this page offers decides; a recognised
    # one the page does not offer falls through to the next signal (with a reason)
    interest = DEFAULT
    profile = signals.get("profile") if isinstance(signals.get("profile"), dict) else {}
    for source, value in (("choice", signals.get("choice")),
                          ("profile", profile.get("interest")),
                          ("link", signals.get("intent"))):
        if value in (None, ""):
            continue
        if not isinstance(value, str) or value not in interests:
            reasons.append(f"{source} interest value not recognised, ignored")
        elif value not in available:
            reasons.append(f"{source} interest not offered on this page, next signal tried")
        else:
            interest = value
            reasons.append(f"interest from {source}")
            break

    # channel (always one of the five categories). `ch` may be a category or a link kind; it is
    # never `known_lead` (only a lead_token makes a known lead). A link kind sets the stage only:
    # the channel stays the referrer category, or "search" when there is no referrer category.
    categories = set((spec.get("signals") or {}).get("referrer_categories") or {})
    ref_cat = referrer_category(signals.get("referrer"), spec)
    channel, ch_key = ref_cat, None
    ch = signals.get("ch")
    if ch not in (None, ""):
        if isinstance(ch, str) and ch in categories and ch in start:
            channel = ch_key = ch
            reasons.append("channel from link")
        elif isinstance(ch, str) and ch in LINK_KINDS and ch in start:
            ch_key = ch
            channel = ref_cat if ref_cat != NONE_CATEGORY else "search"
            reasons.append("link kind from link")
        else:
            reasons.append("channel value not recognised, ignored")
    if ch_key is None and ref_cat != NONE_CATEGORY:
        reasons.append(f"channel from referrer category {ref_cat}")

    # stage: the highest candidate
    candidates: list[str] = []
    for key in (ch_key, ref_cat):
        if key in start:
            candidates.append(start[key])
    link_stage = signals.get("stage")
    if link_stage not in (None, ""):
        if isinstance(link_stage, str) and link_stage in order:
            candidates.append(link_stage)
            reasons.append("stage from link")
        else:
            reasons.append("stage value not recognised, ignored")
    prof_stage = profile.get("stage")
    if prof_stage not in (None, ""):
        if isinstance(prof_stage, str) and prof_stage in order:
            candidates.append(prof_stage)
            reasons.append("stage from profile")
        else:
            reasons.append("profile stage value not recognised, ignored")
    token = signals.get("lead_token")
    if isinstance(token, str) and token.strip() and start.get("known_lead") in order:
        candidates.append(start["known_lead"])
        reasons.append("known lead")
    ranked = [s for s in candidates if s in order]
    fallback = start.get("none") if start.get("none") in order else order[0]
    stage = max(ranked, key=order.index) if ranked else fallback    # no signal: the spec's `none` start
    reasons.append(f"stage {stage}")
    return {"interest": interest, "stage": stage, "channel": channel, "reasons": reasons}

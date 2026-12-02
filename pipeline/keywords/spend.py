"""Spend approval for paid keyword volumes, through the decision log (contract 2026-12-02).

The pipeline asks (an exception "spend_approval" with the estimate), the user approves in the
Workbench (approve(): who="user", action "approve_spend"), a live run spends only against an
unused, matching, recent approval, and marks it used. Budget caps apply on top.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline.decisions import EXCEPTION_KINDS, append_decision, load_decisions
from pipeline.keywords.dataforseo import norm

SUBJECT = "search_volume_spend"
MAX_AGE_DAYS = 7                          # an approval older than this is void (Control rule)
CAP_KEYS = ("total_cap_usd", "per_run_cap_usd")


def _lines(decisions_dir: Path, slug: str) -> list[dict]:
    return [d for d in load_decisions(decisions_dir, slug)
            if d.get("step") == "seo" and d.get("subject") == SUBJECT]


def _answered(lines: list[dict]) -> set[str]:
    return {d["overrules"] for d in lines if d.get("overrules")}


def request_approval(decisions_dir: Path, slug: str, plan: dict) -> dict | None:
    """Ask the user to approve the paid call in `plan` (DataForSEOProvider.plan output)."""
    keywords = list(dict.fromkeys(norm(k) for k in plan.get("to_fetch") or []))
    if not keywords:
        return None
    evidence = {"keywords": keywords, "estimate_usd": plan["estimate_usd"],
                "spent_usd": plan["spent_usd"], "total_cap_usd": plan["total_cap_usd"],
                "per_run_cap_usd": plan["per_run_cap_usd"], "endpoint": plan["endpoint"]}
    lines = _lines(decisions_dir, slug)
    answered = _answered(lines)
    open_reqs = [d for d in lines if d["who"] == "pipeline" and d["action"] in ("exception", "hold")
                 and d["id"] not in answered]
    if open_reqs and all(open_reqs[-1]["evidence"].get(k) == evidence[k]
                         for k in ("keywords", "estimate_usd")):
        last = open_reqs[-1]
        if last["action"] == "hold" and "spend_approval" in EXCEPTION_KINDS:
            # Written before the exception kind existed: re-ask once as an inbox exception.
            return append_decision(decisions_dir, slug, step="seo", subject=SUBJECT,
                                   action="exception", exception_kind="spend_approval",
                                   reason=last["reason"], evidence=last["evidence"],
                                   who="pipeline", overrules=last["id"])
        return last                                              # already asked, nothing new
    reason = (f"Search volumes for {len(keywords)} keyword(s) would cost about "
              f"${plan['estimate_usd']:.4f} (spent ${plan['spent_usd']:.4f} of the "
              f"${plan['total_cap_usd']:.2f} cap). Approve to run the paid call.")
    if "spend_approval" in EXCEPTION_KINDS:
        return append_decision(decisions_dir, slug, step="seo", subject=SUBJECT,
                               action="exception", exception_kind="spend_approval",
                               reason=reason, evidence=evidence, who="pipeline")
    return append_decision(decisions_dir, slug, step="seo", subject=SUBJECT, action="hold",
                           reason=reason, evidence=evidence, who="pipeline")


def approve(decisions_dir: Path, slug: str, amount_usd: float, keywords: list[str],
            request_id: str | None = None, caps: dict | None = None) -> dict:
    """The user's approval (the Workbench "Approve $X" button calls this)."""
    if not isinstance(amount_usd, (int, float)) or isinstance(amount_usd, bool) or amount_usd <= 0:
        raise ValueError("amount_usd must be a positive number")
    kws = list(dict.fromkeys(norm(k) for k in keywords or [] if norm(k)))
    if not kws:
        raise ValueError("approve at least one keyword")
    evidence = {"amount_usd": float(amount_usd), "keywords": kws}
    if caps:
        evidence |= {k: caps.get(k) for k in CAP_KEYS}
    if request_id:
        lines = _lines(decisions_dir, slug)
        if any(d.get("overrules") == request_id and d["action"] == "approve_spend" for d in lines):
            raise ValueError(f"request {request_id} is already approved")   # double click guard
        req = next((d for d in lines if d["id"] == request_id), None)
        if req:                                   # remember the caps the user saw
            evidence |= {k: req["evidence"].get(k) for k in CAP_KEYS}
    return append_decision(decisions_dir, slug, step="seo", subject=SUBJECT,
                           action="approve_spend", who="user", overrules=request_id,
                           reason=f"The user approved up to ${amount_usd:.4f} for "
                                  f"{len(kws)} keyword volume(s).", evidence=evidence)


def _age_days(at: str, today: datetime) -> float:
    t = datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (today - t) / timedelta(days=1)


def usable_approval(decisions_dir: Path, slug: str, keywords: list[str], estimate_usd: float,
                    caps: dict | None = None, now: datetime | None = None) -> dict | None:
    """The latest unused user approval that covers these keywords and this estimate.

    Void when older than MAX_AGE_DAYS, or when the caps it was given under changed.
    """
    lines = _lines(decisions_dir, slug)
    used = {d["overrules"] for d in lines if d["action"] == "spend_used" and d.get("overrules")}
    want = {norm(k) for k in keywords}
    now = now or datetime.now(timezone.utc)
    # Only the newest user approval counts, used or not (a newer decision replaces older ones).
    latest_app = next((d for d in reversed(lines)
                       if d["who"] == "user" and d["action"] == "approve_spend"), None)
    if latest_app is None or latest_app["id"] in used:
        return None
    ev = latest_app.get("evidence") or {}
    amount, kws = ev.get("amount_usd"), ev.get("keywords")
    if (not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount != amount
            or amount <= 0 or not isinstance(kws, list)
            or not all(isinstance(k, str) for k in kws)):
        return None                               # malformed line: never spend on it
    try:
        if _age_days(latest_app["at"], now) > MAX_AGE_DAYS:
            return None
    except (KeyError, ValueError):
        return None
    if caps and any(ev.get(k) != caps.get(k) for k in CAP_KEYS):
        return None                               # caps changed, or unknown when approved
    if want <= set(kws) and amount >= estimate_usd:
        return latest_app
    return None


def mark_used(decisions_dir: Path, slug: str, approval: dict, cost_usd: float) -> dict:
    return append_decision(decisions_dir, slug, step="seo", subject=SUBJECT, action="spend_used",
                           who="pipeline", overrules=approval["id"],
                           reason=f"Paid volume call made against the user's approval "
                                  f"(real cost ${cost_usd:.4f}).",
                           evidence={"cost_usd": cost_usd})

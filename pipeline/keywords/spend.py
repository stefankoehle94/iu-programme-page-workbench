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
DEFAULT_QUIET_DAYS = 30                   # fallback; config/keyword_volume.yaml decline_quiet_days
ANSWERS = ("approve_spend", "decline_spend")
CAP_KEYS = ("total_cap_usd", "per_run_cap_usd")


def _lines(decisions_dir: Path, slug: str) -> list[dict]:
    return [d for d in load_decisions(decisions_dir, slug)
            if d.get("step") == "seo" and d.get("subject") == SUBJECT]


def _answered(lines: list[dict]) -> set[str]:
    return {d["overrules"] for d in lines if d.get("overrules")}


def _kw_list(d: dict) -> list[str] | None:
    kws = (d.get("evidence") or {}).get("keywords")
    return kws if isinstance(kws, list) and all(isinstance(k, str) for k in kws) else None


def declined_keywords(decisions_dir: Path, slug: str, quiet_days: int = DEFAULT_QUIET_DAYS,
                      now: datetime | None = None) -> set[str]:
    """Keywords whose newest user answer is a decline from the last quiet_days.
    A newer approval of a keyword wins over an older decline."""
    now = now or datetime.now(timezone.utc)
    last: dict[str, tuple[str, str]] = {}
    for d in _lines(decisions_dir, slug):
        if d.get("who") != "user" or d.get("action") not in ANSWERS:
            continue
        kws = _kw_list(d)
        if kws is None:
            continue                                  # malformed line: ignored
        for k in kws:
            last[k] = (d["action"], d.get("at", ""))
    out = set()
    for k, (action, at) in last.items():
        try:
            if action == "decline_spend" and _age_days(at, now) <= quiet_days:
                out.add(k)
        except ValueError:
            continue
    return out


def request_approval(decisions_dir: Path, slug: str, plan: dict,
                     quiet_days: int = DEFAULT_QUIET_DAYS,
                     now: datetime | None = None) -> dict | None:
    """Ask the user to approve the paid call in `plan` (DataForSEOProvider.plan output).

    Not asked again for quiet_days if the user declined exactly this keyword set.
    """
    keywords = list(dict.fromkeys(norm(k) for k in plan.get("to_fetch") or []))
    if not keywords:
        return None
    declined = declined_keywords(decisions_dir, slug, quiet_days, now)
    if set(keywords) <= declined:                 # the user skipped exactly these lately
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
        new = append_decision(decisions_dir, slug, step="seo", subject=SUBJECT,
                              action="exception", exception_kind="spend_approval",
                              reason=reason, evidence=evidence, who="pipeline")
    else:
        new = append_decision(decisions_dir, slug, step="seo", subject=SUBJECT, action="hold",
                              reason=reason, evidence=evidence, who="pipeline")
    for old in open_reqs:                          # one open request at a time in the inbox
        append_decision(decisions_dir, slug, step="seo", subject=SUBJECT, action="resolve",
                        who="pipeline", overrules=old["id"],
                        reason=f"Replaced by a newer spend request ({new['id']}).",
                        evidence={"replaced_by": new["id"]})
    return new


def approve(decisions_dir: Path, slug: str, amount_usd: float, keywords: list[str],
            request_id: str | None = None, caps: dict | None = None,
            reason: str | None = None) -> dict:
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
        if request_id in _answered(lines):
            raise ValueError(f"request {request_id} is already answered or replaced")
        req = next((d for d in lines if d["id"] == request_id), None)
        if req:                                   # remember the caps the user saw
            evidence |= {k: req["evidence"].get(k) for k in CAP_KEYS}
    return append_decision(decisions_dir, slug, step="seo", subject=SUBJECT,
                           action="approve_spend", who="user", overrules=request_id,
                           reason=((reason or "").strip()
                                   or f"The user approved up to ${amount_usd:.4f} for "
                                      f"{len(kws)} keyword volume(s)."), evidence=evidence)


def decline(decisions_dir: Path, slug: str, request_id: str, reason: str | None = None) -> dict:
    """The user declines the paid call (the Workbench "Skip" button). Closes the request; the
    same keyword set is not asked again for decline_quiet_days. Raises if already answered."""
    lines = _lines(decisions_dir, slug)
    req = next((d for d in lines if d["id"] == request_id and d["who"] == "pipeline"
                and d["action"] in ("exception", "hold")), None)
    if req is None:
        raise ValueError(f"no spend request {request_id!r} for {slug!r}")
    if request_id in _answered(lines):
        raise ValueError(f"request {request_id} is already answered or replaced")
    ev = req.get("evidence") or {}
    return append_decision(decisions_dir, slug, step="seo", subject=SUBJECT,
                           action="decline_spend", who="user", overrules=request_id,
                           reason=((reason or "").strip() or "The user skipped the paid volume check; "
                                   "these keywords stay without volume for now."),
                           evidence={"keywords": ev.get("keywords") or [],
                                     "estimate_usd": ev.get("estimate_usd")})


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

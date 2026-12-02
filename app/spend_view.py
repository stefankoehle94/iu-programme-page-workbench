"""Workbench side of paid search volume (Stefan, 2026-12-02: "the question about spend is
asked [in the UI], not in Claude Code"). Contract settled by Control: the pipeline writes the
request (exception spend_approval, subject search_volume_spend, evidence keywords,
estimate_usd, spent_usd, total_cap_usd, per_run_cap_usd, endpoint). The Approve button calls
pipeline.keywords.spend.approve(...); the Workbench never writes the decision line itself.
An approval is void after 7 days or when the caps change (Keyword research's matching)."""
from __future__ import annotations

from datetime import datetime, timezone

EXPIRY_DAYS = 7


def spend_api():
    """pipeline.keywords.spend.approve, or None while it isn't on main."""
    try:
        from pipeline.keywords import spend
    except ImportError:
        return None
    return getattr(spend, "approve", None)


def decline_api():
    """pipeline.keywords.spend.decline, or None while it isn't on main."""
    try:
        from pipeline.keywords import spend
    except ImportError:
        return None
    return getattr(spend, "decline", None)


ANSWERED = "This spend request was already answered."


def _answered(err: Exception) -> bool:
    """approve()/decline() refuse an id that was answered or replaced (ValueError)."""
    m = str(err).lower()
    return any(w in m for w in ("already answered", "already approved", "was replaced",
                                "is replaced", "replaced by"))


def show_reason(exc: dict) -> bool:
    """The spend card says the cost itself; the pipeline's own sentence would repeat it."""
    return exc.get("exception_kind") != "spend_approval"


def money(v) -> str:
    """Dollars; under $1 with 4 decimals so a $0.0125 request is never shown as $0.01."""
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return "unknown"
    return f"${v:.4f}" if abs(v) < 1 and round(v, 2) != v else f"${v:.2f}"


def spend_requests(open_exc: list[dict]) -> list[dict]:
    return [e for e in open_exc if e.get("exception_kind") == "spend_approval"]


def pending_holds(log: list[dict]) -> list[dict]:
    """The newest request the pipeline saved as action "hold" (before spend_approval was an
    exception kind) that nobody answered. Same evidence, so the same card and approve()."""
    answered = {d.get("overrules") for d in log if d.get("overrules")}
    holds = [d for d in log if d.get("action") == "hold" and d.get("who") == "pipeline"
             and d.get("step") == "seo" and d.get("subject") == "search_volume_spend"
             and d.get("id") not in answered]
    return holds[-1:]


def all_requests(log: list[dict], open_exc: list[dict]) -> list[dict]:
    """One card per open request: a real spend_approval exception replaces an older hold."""
    return spend_requests(open_exc) or pending_holds(log)


def _t(s) -> datetime | None:
    """ISO time; no zone = UTC; unreadable = None (never a crash)."""
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _usd(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def card_info(req: dict, now: str | None = None) -> dict:
    """What the Approve-spend card shows. valid=False (no button) when the estimate is
    missing or not a positive amount; within_cap checks the total and the per-run cap."""
    ev = req.get("evidence") or {}
    est, spent, cap = (_usd(ev.get(k)) for k in ("estimate_usd", "spent_usd", "total_cap_usd"))
    per_run = _usd(ev.get("per_run_cap_usd"))
    now_t = _t(now) if now else datetime.now(timezone.utc)
    at = _t(req.get("at"))
    age = (now_t - at) if (at and now_t) else None
    remaining = round((cap or 0) - (spent or 0), 4) if cap is not None else None
    valid = est is not None and est > 0 and cap is not None
    within = valid and est <= (remaining or 0) and (per_run is None or est <= per_run)
    return {"keywords": len(ev.get("keywords") or []), "estimate_usd": est,
            "spent_usd": spent or 0.0, "total_cap_usd": cap, "remaining_usd": remaining,
            "per_run_cap_usd": per_run, "age_days": age.days if age else None,
            "expired": bool(age and age.total_seconds() > EXPIRY_DAYS * 86400),
            "within_cap": bool(within), "valid": valid}


def already_handled(req: dict, log: list[dict]) -> bool:
    """True when a later line closed or approved this request (no second approval)."""
    rid = req.get("id")
    return any(d.get("overrules") == rid or (d.get("action") == "approve_spend" and
               (d.get("evidence") or {}).get("request_id") == rid) for d in log)


def approve_request(req: dict, decisions_dir, slug: str, approve,
                    log: list[dict] | None = None, reason: str | None = None) -> None:
    """Call the pipeline's approve() with exactly this request's amount and keywords. The
    decision log is read again first: a request already approved or closed is refused."""
    if log is None:
        from pipeline.decisions import load_decisions
        log = load_decisions(decisions_dir, slug)
    if already_handled(req, log):
        raise RuntimeError(ANSWERED)
    if approve is None:
        raise RuntimeError("Approving spend in the Workbench is not available yet "
                           "(pipeline/keywords/spend.py is not on main).")
    ev = req.get("evidence") or {}
    try:
        approve(decisions_dir, slug, amount_usd=ev.get("estimate_usd"),
                keywords=ev.get("keywords"), request_id=req["id"],
                reason=(reason or "").strip() or None)
    except ValueError as e:          # approve() refuses an answered or replaced request
        if _answered(e):
            raise RuntimeError(ANSWERED) from e
        raise RuntimeError(f"Approval not saved: {e}") from e
    except Exception as e:           # noqa: BLE001 - shown to the user, never a crash
        raise RuntimeError(f"Approval not saved: {e}") from e


def decline_request(req: dict, decisions_dir, slug: str, decline, reason: str | None = None,
                    log: list[dict] | None = None) -> None:
    """The user declines the paid lookup (pipeline.keywords.spend.decline): those keywords get
    no volume and the same set isn't asked again for 30 days. Reason optional."""
    if log is None:
        from pipeline.decisions import load_decisions
        log = load_decisions(decisions_dir, slug)
    if already_handled(req, log):
        raise RuntimeError(ANSWERED)
    if decline is None:
        raise RuntimeError("Declining spend in the Workbench is not available yet "
                           "(pipeline/keywords/spend.py has no decline() yet).")
    try:
        decline(decisions_dir, slug, request_id=req["id"],
                reason=(reason or "").strip() or None)
    except ValueError as e:
        if _answered(e):
            raise RuntimeError(ANSWERED) from e
        raise RuntimeError(f"Decline not saved: {e}") from e
    except Exception as e:           # noqa: BLE001 - shown to the user, never a crash
        raise RuntimeError(f"Decline not saved: {e}") from e

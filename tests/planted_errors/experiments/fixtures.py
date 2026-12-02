"""Shared fixtures for the Phase 8 A/B test tests (tests/test_experiments_*.py).

Made-up numbers only. Arms: current = "control" (today's page), challenger = "default".
Every helper returns fresh copies, so tests and planted errors can change them freely.
"""
import copy
import math

SLUG = "test-prog"
CURRENT, CHALLENGER = "control", "default"

SPEC = {
    "id": "exp-cta-1", "slug": SLUG,
    "hypothesis": "A shorter page gets more brochure clicks.",
    "arms": {"current": CURRENT, "challenger": CHALLENGER},
    "split": {CURRENT: 0.5, CHALLENGER: 0.5},
    "primary_metric": "cta_rate",
    "guardrails": ["bounce_rate", "read_to_end_rate"],
    "baseline_rate": 0.05, "mde": 0.2, "seed": 7,
    "unmeasured_guardrails": ["Applications after the click", "Time on page"],
}
RULE = {"alpha": 0.05, "power": 0.8, "guardrail_tolerance": 0.02}


def spec(**override) -> dict:
    return {**copy.deepcopy(SPEC), **override}


def rule(**override) -> dict:
    return {**copy.deepcopy(RULE), **override}


def arm(views: int, cta: int = 0, bounce: int = 0, read: int = 0) -> dict:
    """Stats of one arm, built from counts (rates are consistent with the counts)."""
    r = (lambda x: x / views if views else 0.0)
    return {"views": views, "cta": cta, "cta_rate": r(cta),
            "bounce_rate": r(bounce), "read_to_end_rate": r(read)}


def stats(current: dict, challenger: dict) -> dict:
    return {CURRENT: current, CHALLENGER: challenger}


def plan(min_per_arm: int = 100, spec_override: dict | None = None,
         rule_override: dict | None = None) -> dict:
    s, r = spec(**(spec_override or {})), rule(**(rule_override or {}))
    return {"spec": s, "rule": r, "min_per_arm": min_per_arm,
            "visits": math.ceil(min_per_arm / 0.5 * 1.1), "hash": "h" * 64,
            "frozen_at": "2026-12-02T10:00:00Z"}


def good_stats() -> dict:
    """Big samples, challenger clearly better on cta, guardrails flat."""
    return stats(arm(2000, cta=100, bounce=400, read=600),
                 arm(2000, cta=160, bounce=400, read=600))


# ---------- events ----------

def visit(variant, view_id, *, run_id="r1", simulated=True, intent="none", cta=0,
          depths=(), page=SLUG) -> list[dict]:
    """One visit: page_view, scroll_depth events for `depths`, `cta` cta_click events."""
    base = {"page": page, "variant": variant, "intent": intent, "view_id": view_id,
            "ts": "2026-12-02T09:00:00Z", "simulated": simulated}
    if run_id is not None:
        base["run_id"] = run_id
    out = [{**base, "event": "page_view"}]
    out += [{**base, "event": "scroll_depth", "depth": d} for d in depths]
    out += [{**base, "event": "cta_click", "cta_label": "CTA"} for _ in range(cta)]
    return out

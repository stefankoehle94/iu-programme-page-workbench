"""Count each arm and apply the fixed winner rule (decided 2026-12-02, docs/experiment_plan.md).

Only simulated events of one run count, so real visitors and other runs never mix in.
The rule: no decision below the minimum sample; the challenger wins only if p < alpha, its
primary metric is better and no guardrail is worse by more than the tolerance. Otherwise the
current arm stays ("hold"). No bandit, no peeking: the run happens once, with the frozen sample.
"""
from __future__ import annotations

import math

LOWER_IS_BETTER = {"bounce_rate"}


def _views(events: list[dict], run_id: str) -> dict[tuple, dict]:
    """(variant, view_id) → {"intent", "cta", "scrolled", "end"} for page views of this run."""
    mine = [e for e in events if e.get("simulated") is True and e.get("run_id") == run_id]
    views = {(e["variant"], e["view_id"]): {"intent": e.get("intent") or "none", "cta": False,
                                             "scrolled": False, "end": False}
             for e in mine if e.get("event") == "page_view"}
    for e in mine:
        v = views.get((e.get("variant"), e.get("view_id")))
        if v is None:
            continue
        if e["event"] == "cta_click":
            v["cta"] = True
        elif e["event"] == "scroll_depth":
            v["scrolled"] = True
            v["end"] = v["end"] or e.get("depth") == 100
    return views


def arm_stats(events: list[dict], run_id: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for (variant, _), v in _views(events, run_id).items():
        a = out.setdefault(variant, {"views": 0, "cta": 0, "bounce": 0, "end": 0})
        a["views"] += 1
        a["cta"] += v["cta"]
        a["bounce"] += not v["scrolled"]
        a["end"] += v["end"]
    return {k: {"views": a["views"], "cta": a["cta"], "cta_rate": a["cta"] / a["views"],
                "bounce_rate": a["bounce"] / a["views"],
                "read_to_end_rate": a["end"] / a["views"]} for k, a in sorted(out.items())}


def intent_views(events: list[dict], run_id: str, variant: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for (var, _), v in _views(events, run_id).items():
        if var != variant:
            continue
        i = out.setdefault(v["intent"], {"views": 0, "cta": 0})
        i["views"] += 1
        i["cta"] += v["cta"]
    return {k: {"views": i["views"], "cta_rate": i["cta"] / i["views"]}
            for k, i in sorted(out.items())}


def z_test(x1: int, n1: int, x2: int, n2: int) -> tuple[float, float]:
    """Pooled two-proportion z (positive = second group higher) and two-sided p."""
    if n1 <= 0 or n2 <= 0:
        raise ValueError("z_test needs at least one visitor in each group")
    p = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 0.0, 1.0
    z = (x2 / n2 - x1 / n1) / se
    return z, math.erfc(abs(z) / math.sqrt(2))


def _worse_by(metric: str, current: float, challenger: float) -> float:
    """How much worse the challenger is (positive = worse), in absolute points."""
    return challenger - current if metric in LOWER_IS_BETTER else current - challenger


def decide(stats: dict, plan: dict) -> dict:
    spec, rule = plan["spec"], plan["rule"]
    cur, cha = spec["arms"]["current"], spec["arms"]["challenger"]
    metric, n_min = spec["primary_metric"], plan["min_per_arm"]
    ev = {"rule": "two-sided pooled two-proportion z-test", "alpha": rule["alpha"],
          "power": rule["power"], "guardrail_tolerance": rule["guardrail_tolerance"],
          "min_per_arm": n_min, "plan_hash": plan.get("hash"), "primary_metric": metric,
          "arms": {k: dict(stats[k]) for k in (cur, cha) if k in stats}}

    short = [k for k in (cur, cha) if stats.get(k, {}).get("views", 0) < n_min]
    if short:
        seen = ", ".join(f"{k}: {stats.get(k, {}).get('views', 0)}" for k in short)
        return {"action": "not_run", "winner": None, "evidence": ev,
                "reason": f"Not run: fewer visitors than the minimum of {n_min} per arm "
                          f"({seen}). No decision before the minimum sample."}

    a, b = stats[cur], stats[cha]
    x1, x2 = round(a[metric] * a["views"]), round(b[metric] * b["views"])
    z, p = z_test(x1, a["views"], x2, b["views"])
    ev.update(z=z, p=p)
    guards = []
    for g in spec["guardrails"]:
        worse = _worse_by(g, a[g], b[g])
        guards.append({"metric": g, "current": a[g], "challenger": b[g],
                       "worse_by": round(worse, 4),
                       "ok": worse <= rule["guardrail_tolerance"] + 1e-12})
    ev["guardrails"] = guards
    better = _worse_by(metric, a[metric], b[metric]) < 0
    broken = [g["metric"] for g in guards if not g["ok"]]
    nums = f"{metric} {a[metric]:.1%} ({cur}) vs {b[metric]:.1%} ({cha}), p = {p:.4f}"

    if p < rule["alpha"] and better and not broken:
        return {"action": "winner", "winner": cha, "evidence": ev,
                "reason": f"{cha} wins: {nums} is below alpha {rule['alpha']}, and no guardrail "
                          f"got worse by more than {rule['guardrail_tolerance']:.0%} points."}
    if p >= rule["alpha"]:
        why = f"difference not clear enough: {nums}, not below alpha {rule['alpha']}"
    elif not better:
        why = f"{cha} is worse on the primary metric: {nums}"
    else:
        why = (f"guardrail broken: {', '.join(broken)} worse by more than "
               f"{rule['guardrail_tolerance']:.0%} points ({nums})")
    return {"action": "hold", "winner": cur, "evidence": ev,
            "reason": f"Hold: {cur} stays. {why[0].upper() + why[1:]}."}

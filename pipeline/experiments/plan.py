"""Fix an experiment before it starts: check it, compute the minimum sample, freeze it.

plan.json = {"spec", "rule", "min_per_arm", "visits", "hash", "frozen_at"}. Freezing again with
the same spec and rule returns the frozen plan; a changed spec or rule is refused, so a running
test can never move its goalposts. A changed test needs a new id.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist

REQUIRED = ("id", "slug", "hypothesis", "arms", "split", "primary_metric", "guardrails",
            "baseline_rate", "mde", "seed")
METRICS = ("cta_rate", "bounce_rate", "read_to_end_rate")
RULE_KEYS = ("alpha", "power", "guardrail_tolerance")
SPARE = 1.1   # simulate 10 % more visits than needed, so a random split still fills both arms


def sample_size(baseline: float, mde: float, alpha: float, power: float) -> int:
    """Minimum visitors per arm, two-sided two-proportion test (absolute effect `mde`)."""
    if not 0 < baseline < 1:
        raise ValueError("baseline must be between 0 and 1")
    if mde <= 0 or baseline + mde >= 1:
        raise ValueError("mde must be above 0 and baseline + mde below 1")
    p1, p2 = baseline, baseline + mde
    pbar = (p1 + p2) / 2
    z_a = NormalDist().inv_cdf(1 - alpha / 2)
    z_b = NormalDist().inv_cdf(power)
    top = z_a * math.sqrt(2 * pbar * (1 - pbar)) + z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil(top ** 2 / mde ** 2)


def _empty(v) -> bool:
    return v is None or (isinstance(v, (str, list, dict)) and not v) or \
        (isinstance(v, str) and not v.strip())


def validate_spec(spec: dict, rule: dict) -> list[str]:
    """Plain-words problems; an empty list means the experiment may start."""
    problems = [f"{k} is missing or empty" for k in REQUIRED if _empty(spec.get(k))]
    arms = spec.get("arms")
    if not _empty(arms) and (not isinstance(arms, dict) or set(arms) != {"current", "challenger"}
                             or arms["current"] == arms["challenger"]):
        problems.append("arms must be {current: <variant>, challenger: <other variant>}")
    split = spec.get("split")
    if not _empty(split):
        variants = set(arms.values()) if isinstance(arms, dict) else set()
        if not isinstance(split, dict) or set(split) != variants:
            problems.append("split must name exactly the two arm variants")
        elif not all(isinstance(v, (int, float)) for v in split.values()):
            problems.append("split shares must be numbers")
        elif abs(sum(split.values()) - 1) > 1e-9 or min(split.values()) <= 0:
            problems.append("split shares must be above 0 and add up to 1")
    if not _empty(spec.get("primary_metric")) and spec["primary_metric"] not in METRICS:
        problems.append(f"primary_metric must be one of {METRICS}")
    guards = spec.get("guardrails")
    if not _empty(guards):
        if not isinstance(guards, list):
            problems.append("guardrails must be a list")
        else:
            problems += [f"guardrails: unknown metric {g!r}" for g in guards if g not in METRICS]
    rule = rule or {}
    problems += [f"winner rule: {k} is missing" for k in RULE_KEYS if rule.get(k) is None]
    for k, lo, hi in (("alpha", 0, 1), ("power", 0, 1), ("guardrail_tolerance", 0, 1)):
        v = rule.get(k)
        if v is None:
            continue
        if not isinstance(v, (int, float)):
            problems.append(f"winner rule: {k} must be a number")
        elif not (lo < v < hi if k != "guardrail_tolerance" else lo <= v < hi):
            problems.append(f"winner rule: {k} = {v} is out of range")
    if not problems:
        try:
            sample_size(spec["baseline_rate"], spec["mde"], rule["alpha"], rule["power"])
        except (ValueError, TypeError) as e:
            problems.append(f"baseline_rate/mde: {e}")
    return problems


def plan_hash(spec: dict, rule: dict) -> str:
    blob = json.dumps({"spec": spec, "rule": rule}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _plan_path(exp_dir: Path, exp_id: str) -> Path:
    return Path(exp_dir) / exp_id / "plan.json"


def load_plan(exp_dir: Path, exp_id: str) -> dict:
    p = _plan_path(exp_dir, exp_id)
    if not p.is_file():
        raise FileNotFoundError(f"experiment {exp_id!r} is not frozen: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def freeze(spec: dict, rule: dict, exp_dir: Path, *, at: str | None = None) -> dict:
    problems = validate_spec(spec, rule)
    if problems:
        raise ValueError("experiment cannot start: " + "; ".join(problems))
    h = plan_hash(spec, rule)
    p = _plan_path(exp_dir, spec["id"])
    if p.is_file():
        old = json.loads(p.read_text(encoding="utf-8"))
        if old["hash"] != h:
            raise ValueError(f"plan changed after freeze for {spec['id']!r}: "
                             "a changed test needs a new id")
        return old
    n = sample_size(spec["baseline_rate"], spec["mde"], rule["alpha"], rule["power"])
    plan = {"spec": json.loads(json.dumps(spec)), "rule": json.loads(json.dumps(rule)),
            "min_per_arm": n, "visits": math.ceil(n / min(spec["split"].values()) * SPARE),
            "hash": h,
            "frozen_at": at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan

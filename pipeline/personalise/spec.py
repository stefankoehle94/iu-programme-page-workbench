"""The variation spec: load config/personalisation.yaml and check its shape.

validate_spec returns plain-English errors that name the culprit; an empty list is valid.
"""
from __future__ import annotations

from pathlib import Path

from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / "config" / "personalisation.yaml"

# Rule names are code (the model-card ordering); the table of values is config.
MODEL_FIRST_RULES = ("admits_without_abitur", "part_time", "most_flexible",
                     "matches_first_degree", "lowest_price", "none")


def load_spec(path: Path | None = None) -> dict:
    return read_yaml(path or SPEC_PATH)


def load_fact_fields() -> dict:
    """config/fact_fields.yaml as {key: field} (one loader: pipeline.facts.load_fields)."""
    from pipeline.facts import load_fields
    return {f["key"]: f for f in load_fields()}


def validate_spec(spec: dict, build_cfg: dict, fact_fields: dict) -> list[str]:
    errors: list[str] = []
    sections = {s["key"] for s in build_cfg.get("sections") or []}
    for name, rule in (spec.get("interests") or {}).items():
        for need in rule.get("needs") or []:
            field = need.get("field") if isinstance(need, dict) else None
            if field not in fact_fields:
                errors.append(f"{name}: needs '{field}' is not a fact field")
        up = rule.get("move_up")
        if up is not None and up not in sections:
            errors.append(f"{name}: move_up '{up}' is not a section "
                          f"(sections: {sorted(sections)})")
        model_rule = (rule.get("model_first") or {}).get("rule")
        if model_rule not in MODEL_FIRST_RULES:
            errors.append(f"{name}: model_first rule '{model_rule}' is not one of "
                          f"{list(MODEL_FIRST_RULES)}")
    steps = set((build_cfg.get("next_steps") or {})) or _next_steps()
    for stage, rule in (spec.get("stages") or {}).items():
        sec = (rule or {}).get("secondary")
        if sec != "none" and sec not in steps:
            errors.append(f"{stage}: secondary '{sec}' is not a next step "
                          f"({sorted(steps)} or 'none')")
    return errors


def _next_steps() -> set:
    return set(read_yaml(ROOT / "config" / "page_types.yaml").get("next_steps") or {})

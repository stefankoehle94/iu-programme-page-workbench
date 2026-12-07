"""The variation spec: load config/personalisation.yaml and check its shape.

validate_spec returns plain-English errors that name the culprit; an empty list is valid.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / "config" / "personalisation.yaml"
KEYWORD_TEMPLATES_PATH = ROOT / "config" / "keyword_templates.yaml"

# Rule names are code (the model-card ordering); the table of values is config.
MODEL_FIRST_RULES = ("admits_without_abitur", "part_time", "most_flexible",
                     "matches_first_degree", "lowest_price", "none")


def load_spec(path: Path | None = None) -> dict:
    return read_yaml(path or SPEC_PATH)


def load_fact_fields() -> dict:
    """config/fact_fields.yaml as {key: field} (one loader: pipeline.facts.load_fields)."""
    from pipeline.facts import load_fields
    return {f["key"]: f for f in load_fields()}


SLOT_KINDS = ("finder", "calculator", "boxes")
# In-visit events the page script (templates/personalise.js) can report: code, like the model
# rules. Which stage each one moves to is config (stage_rules.moves_up).
IN_VISIT_EVENTS = ("cost_table_opened", "model_link_opened", "finder_finished")


def validate_spec(spec: dict, build_cfg: dict, fact_fields: dict,
                  page_types: dict | None = None) -> list[str]:
    if page_types is None:
        from pipeline.build.request import load_page_types
        page_types = load_page_types()
    errors: list[str] = []
    url = (spec.get("consent") or {}).get("privacy_url")
    if "privacy_url" in (spec.get("consent") or {}):
        parts = urlsplit(url) if isinstance(url, str) else None
        if not parts or parts.scheme != "https" or parts.hostname not in ("iu.de", "www.iu.de"):
            errors.append(f"consent privacy_url '{url}' must be an https URL on iu.de or www.iu.de")
    sections = {s["key"] for s in build_cfg.get("sections") or []}
    inputs = page_types.get("inputs") or {}
    intents = inputs.get("audience_intent") or []
    stages = inputs.get("journey_stage") or []
    steps = set(page_types.get("next_steps") or {})
    for name, rule in (spec.get("interests") or {}).items():
        if name not in intents:
            errors.append(f"{name}: interest is not in page_types inputs.audience_intent {intents}")
        for need in rule.get("needs") or []:
            field = need.get("field") if isinstance(need, dict) else need
            if not isinstance(need, dict):
                errors.append(f"{name}: needs entry '{need}' must be a mapping with a 'field'")
            elif field not in fact_fields:
                errors.append(f"{name}: needs '{field}' is not a fact field")
        for field in (rule.get("hook") or {}).get("from_fields") or []:
            if field not in fact_fields:
                errors.append(f"{name}: hook field '{field}' is not a fact field")
        kind = (rule.get("slot") or {}).get("kind")
        if kind not in SLOT_KINDS:
            errors.append(f"{name}: slot kind '{kind}' is not one of {list(SLOT_KINDS)}")
        up = rule.get("move_up")
        if up is not None and up not in sections:
            errors.append(f"{name}: move_up '{up}' is not a section "
                          f"(sections: {sorted(sections)})")
        model_rule = (rule.get("model_first") or {}).get("rule")
        if model_rule not in MODEL_FIRST_RULES:
            errors.append(f"{name}: model_first rule '{model_rule}' is not one of "
                          f"{list(MODEL_FIRST_RULES)}")
    table = {}
    for ptype in (page_types.get("page_types") or {}).values():
        table = ptype.get("secondary_by_stage") or table
    for stage, rule in (spec.get("stages") or {}).items():
        sec = (rule or {}).get("secondary")
        if sec != "none" and sec not in steps:
            errors.append(f"{stage}: secondary '{sec}' is not a next step "
                          f"({sorted(steps)} or 'none')")
        elif stage in table and table[stage] != sec:
            errors.append(f"stage {stage}: secondary '{sec}' differs from page_types "
                          f"secondary_by_stage '{table[stage]}'")
    # the page script can relabel or remove a secondary button, never add one: once a stage has
    # none, no later stage may have a step
    seen_none = None
    for stage, rule in (spec.get("stages") or {}).items():
        sec = (rule or {}).get("secondary")
        if seen_none and sec != "none":
            errors.append(f"stage {stage}: secondary '{sec}' comes after stage {seen_none} with none; "
                          f"the page script cannot add a button back")
        if sec == "none":
            seen_none = seen_none or stage
    # the default view's brochure button must be today's: build.yaml cta.secondary
    today = (build_cfg.get("cta") or {}).get("secondary")
    start = ((spec.get("signals") or {}).get("stage_rules") or {}).get("start", {}).get("none")
    first = table.get(start)
    if today and first in (page_types.get("next_steps") or {}):
        step = page_types["next_steps"][first]
        for key in ("label", "href"):
            if step.get(key, "#") != today.get(key):
                errors.append(f"stage {start}: next step '{first}' {key} '{step.get(key, '#')}' differs "
                              f"from build.yaml cta.secondary {key} '{today.get(key)}'")
    rules = (spec.get("signals") or {}).get("stage_rules") or {}
    for group, mapping in rules.items():
        for key, value in (mapping or {}).items():
            if value not in stages:
                errors.append(f"signals stage_rules {group}.{key}: '{value}' is not a stage {stages}")
    for event in rules.get("moves_up") or {}:
        if event not in IN_VISIT_EVENTS:
            errors.append(f"signals stage_rules moves_up: '{event}' is not an event the page script "
                          f"reports {list(IN_VISIT_EVENTS)}")
    topics = set((read_yaml(KEYWORD_TEMPLATES_PATH).get("topics")) or {})
    for i, row in enumerate(spec.get("ad_keyword_interest") or []):
        row = row if isinstance(row, dict) else {}
        if row.get("topic") not in topics:
            errors.append(f"ad_keyword_interest row {i}: topic '{row.get('topic')}' is not a keyword "
                          f"template topic {sorted(topics)}")
        if row.get("interest") not in (spec.get("interests") or {}):
            errors.append(f"ad_keyword_interest row {i}: interest '{row.get('interest')}' is not an interest")
        if "contains" in row and not (isinstance(row["contains"], str) and row["contains"].strip()):
            errors.append(f"ad_keyword_interest row {i}: contains must be a non-empty text")
    for name, values in (spec.get("test_slots") or {}).items():
        if not isinstance(values, list) or not values:
            errors.append(f"test_slots {name}: must be a non-empty list, got {values!r}")
    slots = spec.get("test_slots") or {}
    labels = spec.get("test_slot_labels") or {}
    if not isinstance(labels, dict):
        errors.append(f"test_slot_labels: must be a mapping of slot to arms, got {labels!r}")
        labels = {}
    for slot, arms in labels.items():
        if slot not in slots:
            errors.append(f"test_slot_labels: '{slot}' is not a test slot {sorted(slots)}")
            continue
        allowed = [str(v) for v in slots[slot]] if isinstance(slots[slot], list) else []
        if not isinstance(arms, dict):
            errors.append(f"test_slot_labels {slot}: must map arm to label, got {arms!r}")
            continue
        for arm in arms:
            if str(arm) not in allowed:
                errors.append(f"test_slot_labels {slot}: arm '{arm}' is not one of {allowed}")
    return errors

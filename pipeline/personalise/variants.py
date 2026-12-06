"""The variants block (spec §6.4): built by code with the page, from the spec and usable facts.

No model call. The hooks come from the writer (one per interest); an interest whose facts are
missing, or that has no hook, is skipped and logged. `default` is in every slot, always.
"""
from __future__ import annotations

import copy
import logging

from pipeline.build.blocks import _by_field, _num, build_interactive, family, layers
from pipeline.build.inputs import is_regular_price
from pipeline.personalise.spec import SLOT_KINDS

DEFAULT = "default"
# today's behaviour of the test slots (the spec lists the same defaults first)
TODAY = {"lead_form_steps": 2, "sticky_bar": "off", "cta_swap": "standard"}
log = logging.getLogger(__name__)


def _need_met(need: dict, facts: list[dict]) -> str | None:
    """None when the need is met, else the plain-English reason."""
    field, part = need["field"], need.get("value_contains")
    have = _by_field(facts, field)
    if part is None:
        return None if have else f"fact {field} missing"
    return None if any(part in str(f.get("value") or "") for f in have) \
        else f"fact {field} containing '{part}' missing"


def _front(names: list[str], first: set[str]) -> list[str]:
    """Stable: the names in `first` move to the front; nothing else changes."""
    return [n for n in names if n in first] + [n for n in names if n not in first]


def model_order(rule: str, model_cards: list[dict], facts: list[dict]) -> list[str]:
    """Model names in display order for a model_first rule. Pure. If the fact that decides is
    missing, the original order stays."""
    names = [c["model"] for c in model_cards]
    fam = lambda f: family(f.get("model"), names)  # noqa: E731
    if rule == "admits_without_abitur":
        return _front(names, {fam(f) for f in _by_field(facts, "admission_ohne_abitur")} - {None})
    if rule == "matches_first_degree":
        return _front(names, {fam(f) for f in _by_field(facts, "admission_first_degree")} - {None})
    if rule == "part_time":
        hits = {fam(f) for f in facts if "Teilzeit" in str(f.get("model") or "")}
        return _front(names, hits - {None})
    if rule == "most_flexible":
        count = {n: len({f["model"] for f in facts if f.get("model") and f["model"] != n
                                 and fam(f) == n})
                 for n in names}
        top = max(count.values(), default=0)
        return _front(names, {n for n in names if count[n] == top}) \
            if top > 1 and list(count.values()).count(top) == 1 else names
    if rule == "lowest_price":
        low: dict[str, float] = {}
        for f in _by_field(facts, "price"):
            p = _num(f.get("value"))
            if is_regular_price(f) and p is not None and fam(f):
                low[fam(f)] = min(p, low.get(fam(f), p))
        return sorted(names, key=lambda n: (n not in low, low.get(n, 0)))
    return names


def _spec_errors(spec: dict, build_cfg: dict, page_types: dict) -> list[str]:
    from pipeline.personalise.spec import load_fact_fields, validate_spec
    return validate_spec(spec, build_cfg, load_fact_fields(), page_types)


def default_only(reasons: list[str], page: dict | None = None,
                 hooks: dict[str, str] | None = None) -> dict:
    """The fallback block: every slot has only `default` (today's page), no rules, and the
    reasons are logged in `skipped`, so a broken spec never stops a build. It renders exactly like
    today's page: the writer's default hook, and second_cta "keep" = leave page.cta.secondary
    unchanged (resolve must honour "keep"; "none" would remove the brochure button)."""
    kind = ((page or {}).get("interactive") or {}).get("kind") or "finder"
    current = copy.deepcopy((page or {}).get("interactive"))
    slots = {"hero_hook": {"group": "interest", "alternatives": {DEFAULT: {"text": (hooks or {}).get(DEFAULT, "")}}},
             "slot_tool": {"group": "interest",
                           "alternatives": {DEFAULT: {"kind": kind, "preset": {},
                                                      "block": current}}},
             "second_cta": {"group": "stage", "alternatives": {DEFAULT: "keep"}}}
    for name, value in TODAY.items():
        slots[name] = {"group": "test", "alternatives": {DEFAULT: {"value": value}}}
    return {"slots": slots, "rules": {}, "steps": {},
            "skipped": [{"interest": "*", "reason": r} for r in reasons]}


def drop_failed_hooks(page: dict, failed: dict[str, str]) -> None:
    """A hook alternative still failing after the check/revise loop leaves the block: its
    interest loses the hook, tool alternative and rule, and is logged in `skipped`. The default
    hook is never dropped here."""
    block = page.get("variants") or {}
    for name, issue in failed.items():
        if name == DEFAULT:
            continue
        for slot in ("hero_hook", "slot_tool"):
            ((block.get("slots") or {}).get(slot) or {}).get("alternatives", {}).pop(name, None)
        (block.get("rules") or {}).pop(name, None)
        block["skipped"] = [x for x in block.get("skipped") or [] if x.get("interest") != name]
        block.setdefault("skipped", []).append({"interest": name,
                                                "reason": f"hook failed: {issue}"})


def _arm_gap(kind: str, block: dict, model_cards: list[dict]) -> str | None:
    """Why this tool has nothing to show (so no test arm is built for it), else None."""
    if kind == "finder" and not block.get("questions"):
        return "no finder questions from the facts"
    if kind == "calculator" and not block.get("rows"):
        return "no calculator rows (price and duration) from the facts"
    if kind == "boxes" and not model_cards:
        return "no study models to put in boxes"
    return None


def eligible_interests(spec: dict, facts: list[dict]) -> list[tuple[str, dict]]:
    """The interests (not default) whose `needs` hold for these facts: (name, rule)."""
    return [(name, rule) for name, rule in (spec.get("interests") or {}).items()
            if name != DEFAULT
            and not any(_need_met(n, facts) for n in rule.get("needs") or [])]


def safe_build_variants(page: dict, usable: list[dict], build_cfg: dict, hooks: dict[str, str],
                        page_types: dict | None = None) -> dict:
    """The call site of the build: never raises. Any failure ends in a default-only block."""
    try:
        from pipeline.personalise.spec import load_spec
        return build_variants(page, usable, load_spec(), build_cfg, hooks, page_types)
    except Exception as e:                       # noqa: BLE001 - the page must still build
        log.warning("variants block failed, default-only: %s", e)
        return default_only([f"variants failed: {type(e).__name__}: {e}"], page, hooks)


def build_variants(page: dict, usable: list[dict], spec: dict, build_cfg: dict,
                   hooks: dict[str, str], page_types: dict | None = None) -> dict:
    if page_types is None:
        from pipeline.build.request import load_page_types
        page_types = load_page_types()
    errors = _spec_errors(spec, build_cfg, page_types)
    if errors:
        return default_only(errors, page, hooks)
    names = layers(usable)
    model_cards = [{"model": m} for m in names]
    hero = {DEFAULT: {"text": hooks.get(DEFAULT, "")}}
    cur = page.get("interactive") or {}
    tool = {DEFAULT: {"kind": cur.get("kind") or "finder", "preset": {},
                      "block": copy.deepcopy(cur) or None}}
    rules: dict = {}
    skipped: list[dict] = []
    for name, rule in (spec.get("interests") or {}).items():
        if name == DEFAULT:
            continue
        missing = next((r for n in rule.get("needs") or [] if (r := _need_met(n, usable))), None)
        if missing:
            skipped.append({"interest": name, "reason": missing})
        elif not hooks.get(name):
            skipped.append({"interest": name, "reason": "no hook written"})
        else:
            slot = rule.get("slot") or {}
            hero[name] = {"text": hooks[name]}
            preset = dict(slot.get("preset") or {})
            tool[name] = {"kind": slot["kind"], "preset": preset,
                          "block": build_interactive(slot["kind"], usable, build_cfg, preset)}
            rules[name] = {"move_up": rule.get("move_up"),
                           "model_first": model_order(
                               (rule.get("model_first") or {}).get("rule", "none"),
                               model_cards, usable)}
    stages = {s: (r or {}).get("secondary", "none") for s, r in (spec.get("stages") or {}).items()}
    start = ((spec.get("signals") or {}).get("stage_rules") or {}).get("start", {}).get("none")
    cta = {DEFAULT: stages.get(start, "none"), **stages}
    steps = {k: {"label": page_types["next_steps"][k]["label"],
                 "href": page_types["next_steps"][k].get("href", "#")}
             for k in dict.fromkeys(cta.values()) if k != "none"}
    arm_blocks = {}
    for k in SLOT_KINDS:                  # a test arm is built only for a tool with something to show
        block = build_interactive(k, usable, build_cfg)
        gap = _arm_gap(k, block, model_cards)
        if gap:
            skipped.append({"interest": "*", "reason": f"slot_tool arm {k}: {gap}"})
        else:
            arm_blocks[k] = block
    slots = {"hero_hook": {"group": "interest", "alternatives": hero},
             # slot_tool alternatives carry their full interactive block ("block"); a test arm
             # picks a kind, so "arm_blocks" holds one preset-free block per kind (resolve reads both)
             "slot_tool": {"group": "interest", "alternatives": tool,
                           "arm_blocks": arm_blocks},
             "second_cta": {"group": "stage", "alternatives": cta}}
    for name, values in (spec.get("test_slots") or {}).items():
        if name == "slot_tool":
            continue                      # the interest group owns slot_tool (default = page kind)
        slots[name] = {"group": "test", "alternatives": {
            DEFAULT: {"value": values[0]}, **{str(v): {"value": v} for v in values[1:]}}}
    return {"slots": slots, "rules": rules, "skipped": skipped, "steps": steps}

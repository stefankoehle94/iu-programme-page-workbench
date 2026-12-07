"""Resolve (spec §6.4-6.5, §7a): one page with a variants block in, one concrete view out.

Pure: no file, clock or randomness. Deep-copies the page; the output has no `variants` key and
never loses a section (a variation reorders and frames, it never removes).
page["view"] = {"interest", "stage", "arms", "personalised"}; view["arms"] holds the resolved value
of each test slot (the default value when no valid arm is given) for the later render.
"""
from __future__ import annotations

import copy

from pipeline.personalise.spec import SLOT_KINDS

ViewKey = tuple[str, str]
DEFAULT = "default"
# resolve stays pure (no spec read): this fallback is asserted equal to the spec's stages and
# stage_rules.start.none in tests/test_personalise_resolve.py
STAGES = ("exploring", "comparing", "deciding")


def _slots(page: dict) -> dict:
    return (page.get("variants") or {}).get("slots") or {}


def _alts(page: dict, slot: str) -> dict:
    return (_slots(page).get(slot) or {}).get("alternatives") or {}


def reachable_views(page: dict) -> list[ViewKey]:
    """Every (interest, stage) pair whose interest has a hero_hook alternative."""
    return [(i, s) for i in _alts(page, "hero_hook") for s in _stages(page)]


def _stages(page: dict) -> list[str]:
    return [s for s in _alts(page, "second_cta") if s != DEFAULT] or list(STAGES)


def _arms(page: dict, arms: dict | None) -> dict:
    """Resolved value per test-group slot (not slot_tool, which the interest group owns)."""
    arms = arms if isinstance(arms, dict) else {}
    out = {}
    for name, slot in _slots(page).items():
        if slot.get("group") != "test":
            continue
        alts = slot.get("alternatives") or {}
        arm = arms.get(name)
        pick = alts.get(str(arm)) if arm is not None else None
        out[name] = (pick or alts.get(DEFAULT) or {}).get("value")
    return out


def with_moves(resolved: dict, spec: dict) -> dict:
    """Add spec-driven values to a resolved page's view: the in-visit moves (spec
    signals.stage_rules.moves_up: event -> stage, read by the page script) and the consent bar's
    privacy link (spec consent.privacy_url -> view["privacy_url"]). Server and Workbench preview
    both call this."""
    moves = (((spec or {}).get("signals") or {}).get("stage_rules") or {}).get("moves_up")
    if isinstance(resolved.get("view"), dict):
        resolved["view"]["moves"] = {k: v for k, v in (moves or {}).items()
                                     if isinstance(k, str) and isinstance(v, str)}
        url = ((spec or {}).get("consent") or {}).get("privacy_url")
        if isinstance(url, str) and url:
            resolved["view"]["privacy_url"] = url
    return resolved


def resolve(page: dict, interest: str, stage: str, arms: dict[str, str] | None = None) -> dict:
    out = copy.deepcopy(page)
    stage = stage if isinstance(stage, str) and stage in _stages(page) else STAGES[0]
    block = out.pop("variants", None) or {}
    hooks = _alts(page, "hero_hook")
    interest = interest if isinstance(interest, str) and interest in hooks else DEFAULT
    resolved_arms = _arms(page, arms)

    # hero hook
    text = (hooks.get(interest) or {}).get("text")
    if text:
        out.setdefault("hero", {})["hook"] = {**(out.get("hero", {}).get("hook") or {}), "text": text}

    # section order: move_up directly after the hero; nothing removed
    rule = (block.get("rules") or {}).get(interest) or {}
    up = rule.get("move_up")
    secs = out.get("sections")
    if up and isinstance(secs, list):
        moved = [s for s in secs if s.get("key") == up]
        rest = [s for s in secs if s.get("key") != up]
        if moved and up != "hero":
            at = next((i for i, s in enumerate(rest) if s.get("key") == "hero"), -1) + 1
            out["sections"] = rest[:at] + moved + rest[at:]

    # model cards: model_first names first (unknown names ignored), nothing dropped
    first = rule.get("model_first") or []
    cards = out.get("model_cards")
    if first and isinstance(cards, list):
        rank = {n: i for i, n in enumerate(first)}
        out["model_cards"] = sorted(cards, key=lambda c: rank.get(c.get("model"), len(rank)))

    # interactive slot: the chosen alternative's full block (built with the page, variants.py);
    # a valid test arm decides the kind (preset only for the finder, §7a.4). No block = unchanged.
    tool = _alts(page, "slot_tool")
    pick = tool.get(interest) or tool.get(DEFAULT) or {}
    block_ = pick.get("block")
    arm_kind = (arms or {}).get("slot_tool") if isinstance(arms, dict) else None
    if isinstance(arm_kind, str) and arm_kind in SLOT_KINDS:
        arm_block = ((_slots(page).get("slot_tool") or {}).get("arm_blocks") or {}).get(arm_kind)
        if arm_block:
            block_ = copy.deepcopy(arm_block)
            if arm_kind == "finder":
                block_["preset"] = dict(pick.get("preset") or {})
            resolved_arms["slot_tool"] = arm_kind
    if block_:
        out["interactive"] = copy.deepcopy(block_)

    # second button by stage: keep / none / a step; a missing step keeps the page's
    cta = out.get("cta")
    stage_alts = _alts(page, "second_cta")
    steps = block.get("steps") or {}
    old = cta.get("secondary") if isinstance(cta, dict) else None

    def second_for(st: str):
        """The secondary button for a stage: the page's own (keep), None (none) or a step."""
        key = stage_alts.get(st, stage_alts.get(DEFAULT, "keep"))
        if key == "none":
            return None
        if key != "keep" and key in steps:
            return {**steps[key], "places": (old or {}).get("places", [])}
        return old

    if isinstance(cta, dict):
        cta["secondary"] = second_for(stage)
        # E-swap: the brochure becomes the primary, "Studienplatz sichern" the secondary
        brochure = steps.get("brochure")
        if resolved_arms.get("cta_swap") == "swapped" and brochure:
            cta["secondary"] = {"label": cta.get("label"), "href": cta.get("href"),
                                "places": (old or {}).get("places") or cta.get("places", [])}
            cta["label"], cta["href"] = brochure["label"], brochure["href"]

    # what the page script needs for in-visit moves up (§7a.5): the secondary button of each
    # LATER stage (label/href, or None). Never other slots' alternatives.
    order = _stages(page)
    later = order[order.index(stage) + 1:] if stage in order else []
    swapped = resolved_arms.get("cta_swap") == "swapped"
    stage_secondary = {} if swapped or not isinstance(cta, dict) else {
        st: (lambda b: {"label": b["label"], "href": b["href"]} if b else None)(second_for(st))
        for st in later}

    out["view"] = {"interest": interest, "stage": stage, "arms": resolved_arms,
                   "personalised": interest != DEFAULT, "stages": order,
                   "stage_secondary": stage_secondary}
    return out

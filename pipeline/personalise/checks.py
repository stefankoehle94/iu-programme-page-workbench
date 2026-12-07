"""Variation checks (personalisation spec §6.5-6.6, task B2).

`same_facts_every_view` and `variant_spec_fits` run once per page, `primary_cta_label` once per
resolved view (pipeline/personalise/view_checks.py). A check with nothing to look at is "not run"
with its reason, never a pass.
"""
from __future__ import annotations

from pipeline.checks.text import CheckResult, _soup, not_run
from pipeline.personalise.resolve import DEFAULT, STAGES
from pipeline.personalise.variants import _need_met

SAME_FACTS, SPEC_FITS, PRIMARY_LABEL = "same_facts_every_view", "variant_spec_fits", "primary_cta_label"
HOOK_TOPIC = "hook_matches_interest"


def _label(key) -> str:
    return f"view {key[0]} × {key[1]}" if isinstance(key, tuple) else str(key)


def _section_facts(view: dict) -> dict[str, set[str]]:
    """Section key -> fact ids its sentences cite. The interactive tool block is not a section:
    a test arm legitimately swaps the tool."""
    out: dict[str, set[str]] = {}
    for sec in view.get("sections") or []:
        ids = out.setdefault(str(sec.get("key")), set())
        for s in sec.get("sentences") or []:
            ids.update(s.get("fact_ids") or [])
    return out


def check_same_facts_every_view(default_view: dict, views: dict) -> CheckResult:
    """Every view keeps the default view's sections and the fact ids they cite: a variation
    reorders and frames, it never removes."""
    base = _section_facts(default_view or {})
    if not base:
        return not_run(SAME_FACTS, "gate", "the default view has no sections to compare",
                       {"views": len(views or {}), "sections": 0})
    issues: list[str] = []
    for key, view in (views or {}).items():
        have = _section_facts(view)
        for sec, ids in base.items():
            if sec not in have:
                issues.append(f"{_label(key)}: section {sec} is missing")
            elif ids - have[sec]:
                issues.append(f"{_label(key)}: section {sec} lost fact {', '.join(sorted(ids - have[sec]))}")
        issues += [f"{_label(key)}: section {sec} is not in the default view"
                   for sec in have if sec not in base]
    n = len(views or {})
    return CheckResult(SAME_FACTS, "gate", not issues, None, issues,
                       input={"views": n, "sections": len(base)},
                       checked=f"{n} views against the default view: same sections, same cited facts")


def check_variant_spec_fits(page: dict, spec: dict | None, facts_by_id: dict | None) -> CheckResult:
    """The variants block still fits the spec and today's facts: rules name real sections and
    models, every served interest still meets its `needs`, no skipped interest is served."""
    block = page.get("variants")
    if not block or not spec or not facts_by_id:
        what = ("the page has no variants block" if not block else
                "no variation spec given" if not spec else "no facts given to check the needs against")
        return not_run(SPEC_FITS, "gate", what, {"spec": bool(spec), "facts": len(facts_by_id or {})})
    facts = list(facts_by_id.values())
    sections = {s.get("key") for s in page.get("sections") or []}
    models = {c.get("model") for c in page.get("model_cards") or []}
    issues: list[str] = []
    for name, rule in (block.get("rules") or {}).items():
        up = (rule or {}).get("move_up")
        if up and up not in sections:
            issues.append(f"{name}: move_up '{up}' is not a section of the page")
        issues += [f"{name}: model_first names '{m}', which is not a model of the page"
                   for m in (rule or {}).get("model_first") or [] if m not in models]
    hooks = ((block.get("slots") or {}).get("hero_hook") or {}).get("alternatives") or {}
    served = [i for i in hooks if i != DEFAULT]
    skipped = {s.get("interest"): s.get("reason") for s in block.get("skipped") or []}
    interests = spec.get("interests") or {}
    for name in served:
        if name not in interests:
            issues.append(f"{name}: not in the variation spec")
            continue
        issues += [f"{name}: {why}" for n in interests[name].get("needs") or []
                   if (why := _need_met(n, facts))]
        if name in skipped:
            issues.append(f"{name}: skipped ({skipped[name]}) but still served")
    return CheckResult(SPEC_FITS, "gate", not issues, None, issues,
                       input={"rules": len(block.get("rules") or {}), "served": len(served),
                              "facts": len(facts)},
                       checked=f"{len(served)} served interests and {len(block.get('rules') or {})} "
                               "rules against the spec and today's facts")


def check_primary_cta_label(html: str, arms: dict | None, build_cfg: dict | None,
                            rules: dict | None) -> CheckResult:
    """The view's primary button says the standard label, or the brochure label when the
    cta_swap arm is on."""
    cfg = ((build_cfg or {}).get("cta") or {})
    standard, brochure = cfg.get("label"), (cfg.get("secondary") or {}).get("label")
    cta_rules = ((rules or {}).get("cta") or {})
    attr, value = cta_rules.get("attribute"), cta_rules.get("primary_value")
    if not (standard and brochure and attr and value):
        return not_run(PRIMARY_LABEL, "gate", "no cta labels in config/build.yaml or no primary marker "
                       "in config/text_rules.yaml", {"labels": bool(standard and brochure)})
    found = [" ".join(t.get_text(" ").split()) for t in _soup(html).find_all(["a", "button"])
             if t.get(attr) == value]
    if not found:
        return not_run(PRIMARY_LABEL, "gate", "the view has no primary button", {"primary": 0})
    swapped = (arms or {}).get("cta_swap") == "swapped"
    want = brochure if swapped else standard
    issues = [f"primary button reads „{lab}“, need „{want}“" + (" (cta_swap arm)" if swapped else "")
              for lab in dict.fromkeys(found) if lab != want]
    return CheckResult(PRIMARY_LABEL, "gate", not issues, None, issues,
                       input={"primary": len(found), "cta_swap": "swapped" if swapped else "standard"},
                       checked=f"{len(found)} primary button(s) read „{want}“")


def check_hook_matches_interest(page: dict, judge: dict | None) -> CheckResult:
    """Each alternative hook speaks to its interest's topic (cost hook: cost and funding, not
    something generic). The verdict comes from the judge call (`topic` on `hook:<interest>`); a
    hook with no verdict is "not run", never a pass. The default hook is always applicable
    (topic "the programme in general") and is not read here."""
    from pipeline.build.basics_checks import hook_entries
    alts = [n for n in hook_entries(page) if n != DEFAULT]
    if not alts:
        return not_run(HOOK_TOPIC, "gate", "the page has no alternative hook to check", {"hooks": 0})
    if not isinstance(judge, dict):
        return not_run(HOOK_TOPIC, "gate", "the judge was not asked", {"hooks": len(alts)})
    verdicts = {v.get("id"): v for v in judge.get("sentences") or [] if isinstance(v, dict)}
    issues: list[str] = []
    missing: list[str] = []
    for name in alts:
        v = verdicts.get(f"hook:{name}") or {}
        if v.get("topic") == "off_topic":
            issues.append(f"hook:{name}: the hook does not speak to its interest "
                          f"({v.get('reason') or 'off topic'})")
        elif v.get("topic") != "on_topic":
            missing.append(f"hook:{name}: the judge gave no topic verdict")
    if not issues and missing:
        return not_run(HOOK_TOPIC, "gate", "; ".join(missing), {"hooks": len(alts)})
    return CheckResult(HOOK_TOPIC, "gate", not issues, None, issues, input={"hooks": len(alts)},
                       checked=f"{len(alts)} alternative hook(s) against their interest's topic")

"""Checks per resolved view (personalisation spec §6.5-6.6).

A page with a `variants` block is never checked as a whole: every reachable interest x stage view,
plus one view per test arm (each non-default arm of a test slot, each slot_tool kind), is resolved,
rendered and run through `run_gates`. Results merge per check name: fail if any view fails, issues
naming the view(s) they occur in (one line per distinct issue). The judge is not called again: its verdicts are shared, and each view
reads the verdict of the hook it shows (`hook:<interest>` is read as the view's `hook:default`
inside the view; issues name it `hook:<interest>` again, the id the reviser knows).
A page without `variants` is checked exactly as before.
"""
from __future__ import annotations

import dataclasses
import logging
import re

from pipeline.checks.text import CheckResult, load_rules
from pipeline.personalise import checks as vc
from pipeline.personalise.resolve import DEFAULT, STAGES, reachable_views, resolve, with_moves

log = logging.getLogger(__name__)
_ORDER = {"pass": 0, "not_run": 1, "fail": 2}


def _view_list(page: dict) -> list[tuple[str, str, dict, str]]:
    """(interest, stage, arms, label) for every view to check."""
    views = [(i, s, {}, f"view {i} × {s}") for i, s in reachable_views(page)]
    slots = (page.get("variants") or {}).get("slots") or {}
    for name, slot in slots.items():
        arms = [a for a in (slot.get("alternatives") or {}) if a != DEFAULT] \
            if slot.get("group") == "test" else []
        if name == "slot_tool":
            default_kind = (((slot.get("alternatives") or {}).get(DEFAULT) or {}).get("block")
                            or {}).get("kind")
            # an arm of the kind the default already shows is the default view again
            arms = [k for k, b in (slot.get("arm_blocks") or {}).items()
                    if not (default_kind and ((b or {}).get("kind") or k) == default_kind)]
        views += [(DEFAULT, STAGES[0], {name: a}, f"view default × {STAGES[0]} [{name}={a}]")
                  for a in arms]
    return views


def _view_judge(judge: dict | None, interest: str) -> dict | None:
    """The shared judge answer as one view sees it: only the hook it shows, under the id the
    rendered page has for it (`hook:default`). Nothing is changed in place."""
    if judge is None:
        return None
    sents = judge.get("sentences") or []
    own = [{**v, "id": "hook:default"} for v in sents if v.get("id") == f"hook:{interest}"]
    return {**judge, "sentences": [v for v in sents if not str(v.get("id", "")).startswith("hook:")] + own}


def _own_hook_id(r: CheckResult, interest: str) -> CheckResult:
    """A view reads its hook as `hook:default`; its issues name the hook by its true id."""
    if interest == DEFAULT:
        return r
    fix = lambda t: re.sub(r"\bhook:default\b", f"hook:{interest}", t)    # noqa: E731
    return dataclasses.replace(r, issues=[fix(i) for i in r.issues], warnings=[fix(w) for w in r.warnings])


def _merge(name: str, rows: list[tuple[str, bool, CheckResult]], crashed: list[str]) -> CheckResult:
    """One result for a check across views (rows: label, is_arm_view, result).
    Fail if any view fails. Not run if a view could not be built, if it did not run in ANY
    interest x stage view (those are the pages visitors can get), or if it ran in no view. Only an
    arm view may be lenient: a check not run there (an arm with nothing for it to look at) is a
    warning naming that view."""
    from pipeline.build.gates import status
    states = [(label, arm, status(r)) for label, arm, r in rows]
    page_not_run = any(st == "not_run" for _, arm, st in states if not arm)
    worst = ("fail" if any(st == "fail" for _, _, st in states)
             else "not_run" if crashed or page_not_run or all(st == "not_run" for _, _, st in states)
             else "pass")
    shown = next((r for _, _, r in rows if status(r) == worst), rows[0][2])
    labels = list(dict.fromkeys(label for label, _, _ in rows))
    # one entry per distinct issue: the views it occurs in, and its finding (when the check has
    # them, aligned one to one with its issues) so findings and issues stay in step
    groups: dict = {}
    has_findings = False
    for label, arm, r in rows:
        if worst == "pass" or status(r) != worst or (worst == "not_run" and page_not_run and arm):
            continue
        found = r.input.get("findings") if isinstance(r.input, dict) else None
        aligned = isinstance(found, list) and len(found) == len(r.issues)
        has_findings = has_findings or isinstance(found, list)
        for k, i in enumerate(r.issues):
            f = found[k] if aligned and isinstance(found[k], dict) else None
            key = (f.get("rule"), str(f.get("evidence")), i) if f is not None else i
            g = groups.setdefault(key, {"text": i, "views": [], "finding": f})
            if label not in g["views"]:
                g["views"].append(label)
    issues, merged_findings = [], []
    for g in groups.values():
        i = g["text"]
        if i.startswith("not run: "):         # a not-run reason is the same in every view: said once
            issues.append(i)
        elif len(g["views"]) == 1:
            issues.append(f"{g['views'][0]}: {i}")
        elif len(labels) > 1 and set(g["views"]) == set(labels):
            issues.append(f"in all views: {i}")
        else:
            issues.append("views " + ", ".join(v.removeprefix("view ") for v in g["views"]) + f": {i}")
        if g["finding"] is not None:
            merged_findings.append(g["finding"])
    if worst == "not_run" and crashed:
        issues = [f"not run: {c}" for c in crashed] + [i for i in issues if i not in crashed]
    warnings = [f"{label}: {w}" for label, _, r in rows for w in r.warnings]
    warnings += [f"{label}: {r.issues[0]}" for label, arm, r in rows
                 if arm and status(r) == "not_run" and worst == "pass"]
    warnings += [c for c in crashed]                # also when another view's failure leads the issues
    hits = list(dict.fromkeys(h for _, _, r in rows for h in r.hits))
    inp = shown.input if isinstance(shown.input, dict) else {"input": shown.input}
    if has_findings:                  # every view's findings, not the shown view's alone
        inp = {**inp, "findings": merged_findings}
    if worst == "fail":               # for the loop: which views carry the failure
        inp = {**inp, "failing_views": [label for label, _, r in rows if status(r) == "fail"]}
    n = len({label for label, _, _ in rows}) + len(crashed)
    return CheckResult(name, shown.kind, worst == "pass", shown.score, issues, warnings, hits,
                       status=worst,
                       input={**inp, "views": n, "view_labels": sorted(labels)},
                       checked=f"{shown.checked} ({n} views)".strip())


def run_view_gates(page: dict, html: str, facts_by_id: dict, allowed: set, source_urls: dict,
                   sources_cfg: dict, *, source_info: dict | None = None, spec: dict | None = None,
                   **kw) -> list[CheckResult]:
    from pipeline.build.gates import not_run, run_gates
    from pipeline.build.render import render
    if "variants" not in page:
        return run_gates(page, html, facts_by_id, allowed, source_urls, sources_cfg, **kw)
    kw.pop("fit", None)                       # the caller's keyword_fit is of the whole page
    judge = kw.pop("judge", None)
    # a page that shows nothing but its default (no other interest, no test arm) varies nothing:
    # it gets the primary label rule (true everywhere) but not same_facts / variant_spec_fits
    varies = any(a or i != DEFAULT for i, _, a, _ in _view_list(page))
    entries: list[tuple[str, bool, list[CheckResult]]] = []
    views: dict = {}                          # every view that was built, for same_facts_every_view
    rules = kw.get("rules") or load_rules()
    crashed: list[str] = []
    for interest, stage, arms, label in _view_list(page):
        try:
            view = resolve(page, interest, stage, arms)
            vj = _view_judge(judge, interest)
            views[(interest, stage) if not arms else label] = view
            htmls = [render(with_moves(view, spec), facts_by_id, source_urls, source_info, kw.get("build_cfg"))]
            if (interest, stage, arms) == (DEFAULT, STAGES[0], {}):
                # the page as the caller shows it: its html is checked too, so an edit made to
                # that html is caught, and so is the resolved view (its secondary button)
                htmls.insert(0, html)
            for h in htmls:
                res = (run_gates(view, h, facts_by_id, allowed, source_urls, sources_cfg, judge=vj, **kw)
                       + [vc.check_primary_cta_label(h, view["view"]["arms"], kw.get("build_cfg"), rules)])
                entries.append((label, bool(arms), [_own_hook_id(r, interest) for r in res]))
        except Exception as e:     # noqa: BLE001 - a view that cannot be built is "not run", never a pass
            crashed.append(f"{label} could not be built ({type(e).__name__}: {e})")
    if not entries:
        return [not_run("views_unbuilt", "gate", "no view of the page could be built")]
    names = list(dict.fromkeys(r.name for _, _, rs in entries for r in rs))
    out = [_merge(n, [(label, arm, r) for label, arm, rs in entries for r in rs if r.name == n], crashed)
           for n in names]
    if not varies:
        return out
    # once per page, not merged per view
    same = vc.check_same_facts_every_view(views.get((DEFAULT, STAGES[0])) or {}, views)
    if spec is None:                  # no spec given: the one in config/personalisation.yaml
        from pipeline.personalise.spec import load_spec
        try:
            spec = load_spec()
        except Exception as e:                 # noqa: BLE001 - no spec = not run, never a pass
            spec = None
            log.warning("variation spec not loaded: %s", e)
    fits = vc.check_variant_spec_fits(page, spec, facts_by_id)
    topic = vc.check_hook_matches_interest(page, judge)
    if crashed:               # a view that could not be built was neither compared nor checked
        n_ = {"views": len(views)}
        same, fits = (not_run(r.name, "gate", "; ".join(crashed), n_) if r.passed else r
                      for r in (same, fits))
    n = len(views) + len(crashed)
    # the hook-topic check reads the shared judge answer, not the views: it keeps its own input
    return out + [dataclasses.replace(r, input={**r.input, "views": n}) for r in (same, fits)] \
        + ([dataclasses.replace(topic, input={**topic.input, "views": n})]
           if topic.input.get("hooks") != 0 else [])

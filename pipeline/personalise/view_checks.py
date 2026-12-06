"""Checks per resolved view (personalisation spec §6.5-6.6).

A page with a `variants` block is never checked as a whole: every reachable interest x stage view,
plus one view per test arm (each non-default arm of a test slot, each slot_tool kind), is resolved,
rendered and run through `run_gates`. Results merge per check name: fail if any view fails, issues
prefixed with the view. The judge is not called again: its verdicts are shared, and each view
reads the verdict of the hook it shows (`hook:<interest>` is read as the view's `hook:default`).
A page without `variants` is checked exactly as before.
"""
from __future__ import annotations

from pipeline.checks.text import CheckResult
from pipeline.personalise.resolve import DEFAULT, STAGES, reachable_views, resolve

_ORDER = {"pass": 0, "not_run": 1, "fail": 2}


def _view_list(page: dict) -> list[tuple[str, str, dict, str]]:
    """(interest, stage, arms, label) for every view to check."""
    views = [(i, s, {}, f"view {i} × {s}") for i, s in reachable_views(page)]
    slots = (page.get("variants") or {}).get("slots") or {}
    for name, slot in slots.items():
        arms = [a for a in (slot.get("alternatives") or {}) if a != DEFAULT] \
            if slot.get("group") == "test" else []
        if name == "slot_tool":
            arms = list(slot.get("arm_blocks") or {})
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
    issues: list[str] = []
    for label, arm, r in rows:
        if worst == "pass" or status(r) != worst or (worst == "not_run" and page_not_run and arm):
            continue
        for i in r.issues:
            # a not-run reason is the same in every view: said once, with its "not run:" lead
            line = i if i.startswith("not run: ") else f"{label}: {i}"
            if line not in issues:
                issues.append(line)
    if worst == "not_run" and crashed:
        issues = [f"not run: {c}" for c in crashed] + [i for i in issues if i not in crashed]
    warnings = [f"{label}: {w}" for label, _, r in rows for w in r.warnings]
    warnings += [f"{label}: {r.issues[0]}" for label, arm, r in rows
                 if arm and status(r) == "not_run" and worst == "pass"]
    warnings += [c for c in crashed]                # also when another view's failure leads the issues
    hits = list(dict.fromkeys(h for _, _, r in rows for h in r.hits))
    inp = shown.input if isinstance(shown.input, dict) else {"input": shown.input}
    n = len({label for label, _, _ in rows}) + len(crashed)
    return CheckResult(name, shown.kind, worst == "pass", shown.score, issues, warnings, hits,
                       status=worst, input={**inp, "views": n},
                       checked=f"{shown.checked} ({n} views)".strip())


def run_view_gates(page: dict, html: str, facts_by_id: dict, allowed: set, source_urls: dict,
                   sources_cfg: dict, *, source_info: dict | None = None,
                   **kw) -> list[CheckResult]:
    from pipeline.build.gates import not_run, run_gates
    from pipeline.build.render import render
    if "variants" not in page:
        return run_gates(page, html, facts_by_id, allowed, source_urls, sources_cfg, **kw)
    kw.pop("fit", None)                       # the caller's keyword_fit is of the whole page
    judge = kw.pop("judge", None)
    entries: list[tuple[str, bool, list[CheckResult]]] = []
    crashed: list[str] = []
    for interest, stage, arms, label in _view_list(page):
        try:
            view = resolve(page, interest, stage, arms)
            vj = _view_judge(judge, interest)
            htmls = [render(view, facts_by_id, source_urls, source_info, kw.get("build_cfg"))]
            if (interest, stage, arms) == (DEFAULT, STAGES[0], {}):
                # the page as the caller shows it: its html is checked too, so an edit made to
                # that html is caught, and so is the resolved view (its secondary button)
                htmls.insert(0, html)
            for h in htmls:
                entries.append((label, bool(arms), run_gates(view, h, facts_by_id, allowed, source_urls,
                                                             sources_cfg, judge=vj, **kw)))
        except Exception as e:     # noqa: BLE001 - a view that cannot be built is "not run", never a pass
            crashed.append(f"{label} could not be built ({type(e).__name__}: {e})")
    if not entries:
        return [not_run("views_unbuilt", "gate", "no view of the page could be built")]
    names = list(dict.fromkeys(r.name for _, _, rs in entries for r in rs))
    return [_merge(n, [(label, arm, r) for label, arm, rs in entries for r in rs if r.name == n], crashed)
            for n in names]

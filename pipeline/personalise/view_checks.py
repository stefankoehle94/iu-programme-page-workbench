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


def _merge(name: str, rows: list[tuple[str, CheckResult]], crashed: list[str]) -> CheckResult:
    """One result for a check across views. Fail if any view fails. A view that could not be
    built blocks as not run. A check that did not apply in some views (e.g. the finder check on an
    arm with no finder questions) but ran in others is a pass with a warning naming those views;
    it is not run only when it ran in no view."""
    from pipeline.build.gates import not_run, status
    states = [status(r) for _, r in rows]
    worst = ("fail" if "fail" in states else "not_run" if crashed or all(x == "not_run" for x in states)
             else "pass")
    shown = next((r for _, r in rows if status(r) == worst), rows[0][1])
    issues: list[str] = []
    for label, r in rows:
        if worst != "pass" and status(r) == worst:
            for i in r.issues:
                # a not-run reason is the same in every view: said once, with its "not run:" lead
                line = i if i.startswith("not run: ") else f"{label}: {i}"
                if line not in issues:
                    issues.append(line)
    if worst == "not_run" and crashed:
        issues = [f"not run: {c}" for c in crashed]
    warnings = [f"{label}: {w}" for label, r in rows for w in r.warnings]
    if worst == "pass":
        warnings += [f"{label}: {r.issues[0]}" for label, r in rows if status(r) == "not_run"]
    hits = list(dict.fromkeys(h for _, r in rows for h in r.hits))
    inp = shown.input if isinstance(shown.input, dict) else {"input": shown.input}
    return CheckResult(name, shown.kind, worst == "pass", shown.score, issues, warnings, hits,
                       status=worst, input={**inp, "views": len(rows) + len(crashed)},
                       checked=f"{shown.checked} ({len(rows) + len(crashed)} views)".strip())


def run_view_gates(page: dict, html: str, facts_by_id: dict, allowed: set, source_urls: dict,
                   sources_cfg: dict, *, source_info: dict | None = None,
                   **kw) -> list[CheckResult]:
    from pipeline.build.gates import not_run, run_gates
    from pipeline.build.render import render
    if "variants" not in page:
        return run_gates(page, html, facts_by_id, allowed, source_urls, sources_cfg, **kw)
    kw.pop("fit", None)                       # the caller's keyword_fit is of the whole page
    judge = kw.pop("judge", None)
    per_view: list[tuple[str, list[CheckResult] | None]] = []
    views = _view_list(page)
    first = views[0][3] if views else None
    for interest, stage, arms, label in views:
        try:
            view = resolve(page, interest, stage, arms)
            # the first view is the page as the caller shows it (default x exploring): its html is
            # the caller's, so an edit made to that html is still caught
            view_html = html if label == first else render(view, facts_by_id, source_urls,
                                                           source_info, kw.get("build_cfg"))
            per_view.append((label, run_gates(view, view_html, facts_by_id, allowed, source_urls,
                                              sources_cfg, judge=_view_judge(judge, interest), **kw)))
        except Exception as e:     # noqa: BLE001 - a view that cannot be built is "not run", never a pass
            per_view.append((f"{label}", [not_run("view", "gate",
                                                  f"{label} could not be built ({type(e).__name__}: {e})")]))
    ok = [(label, rs) for label, rs in per_view if not (len(rs) == 1 and rs[0].name == "view")]
    crashed = [rs[0].issues[0][len("not run: "):] for _, rs in per_view
               if len(rs) == 1 and rs[0].name == "view"]
    if not ok:
        return [not_run("views_unbuilt", "gate", "no view of the page could be built")]
    names = list(dict.fromkeys(r.name for _, rs in ok for r in rs))
    return [_merge(n, [(label, r) for label, rs in ok for r in rs if r.name == n], crashed)
            for n in names]

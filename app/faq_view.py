"""The page's FAQ plan in plain words (the user via Control, 2026-12-03): which questions are
on the page and why, which are not and why, what changed since the last build, and when the
questions were researched. Reads report.faq_plan / report.faq_changes (pipeline.build.faq) and
data/questions/<slug>.json; a missing part says so, nothing is guessed."""
from __future__ import annotations

from html import escape

CHANGE = {"added": "Added", "removed": "Removed"}


def _q(x: dict) -> str:
    return f"„{escape(str(x.get('question') or 'question not recorded'))}“"


def _list(title: str, items: list[str]) -> str:
    return (f"<h4>{escape(title)} · {len(items)}</h4><ul class='wb-findings'>"
            + "".join(f"<li>{i}</li>" for i in items) + "</ul>") if items else ""


def plan_html(report: dict, questions: dict | None, when) -> str:
    report = report if isinstance(report, dict) else {}
    at = (questions or {}).get("generated_at") if isinstance(questions, dict) else None
    out = [f"<p class='wb-small'>Questions researched {escape(when(at))}</p>" if at else
           "<p class='wb-small'>Questions researched: not yet (the next Rebuild researches "
           "them)</p>"]
    plan = report.get("faq_plan")
    if not isinstance(plan, dict):
        out.append("<p class='wb-small'>FAQ plan: not recorded (this page was built before the "
                   "FAQ step)</p>")
        return "<div class='wb-faq-plan'>" + "".join(out) + "</div>"
    if plan.get("note"):
        out.append(f"<p class='wb-small'>{escape(str(plan['note']))}</p>")
    picked = [x for x in plan.get("picked") or [] if isinstance(x, dict)]
    skipped = [x for x in plan.get("skipped") or [] if isinstance(x, dict)]
    out.append(_list("On the page", [f"{_q(x)}: {escape(str(x.get('why') or 'reason not recorded'))}"
                                     for x in picked]))
    out.append(_list("Not on the page", [f"{_q(x)}: {escape(str(x.get('reason') or 'reason not recorded'))}"
                                         for x in skipped]))
    ch = [x for x in report.get("faq_changes") or [] if isinstance(x, dict)]
    out.append(_list("Changed since the last build",
                     [f"{CHANGE.get(str(x.get('change')), escape(str(x.get('change') or 'Changed')))}: "
                      f"{_q(x)}: {escape(str(x.get('reason') or 'reason not recorded'))}" for x in ch]))
    if not picked and not skipped and not plan.get("note"):
        out.append("<p class='wb-small'>No questions yet.</p>")
    return "<div class='wb-faq-plan'>" + "".join(out) + "</div>"

"""The page's FAQ plan in plain words (the user via Control, 2026-12-03): which questions are
on the page and why, which are not and why, what changed since the last build, and when the
questions were researched. Reads report.faq_plan / report.faq_changes (pipeline.build.faq) and
data/questions/<slug>.json; a missing part says so, nothing is guessed."""
from __future__ import annotations

import re
from html import escape

SHOWN = 5                               # "Not on the page": 5 rows, then "Show all"

# pick()'s and question research's reasons, in plain words (the user 2026-12-03)
_RULES = [
    (r"^lifestyle fit\b", lambda m, t: "Fits study into life: always shown when a fact answers it"),
    (r"the most asked question on topic (\w+)", lambda m, t: (
        "Most asked of the other questions" if m.group(1) == "other" else
        f"Most asked about {t.get(m.group(1)) or 'its topic'}")),
    (r"fills the FAQ once every topic is covered", lambda m, t: "Fills the FAQ once every topic has a question"),
    (r"over the limit of (\d+) questions", lambda m, t: f"Left off: the FAQ shows {m.group(1)} questions"),
    (r"waits for Facts' question research", lambda m, t: "New: the next Rebuild researches it"),
    (r"no matched fact is usable on the page", lambda m, t: "Its fact can't be used on the page (missing, rejected or outdated)"),
    (r"^only (\d+) answerable question\(s\), fewer than (\d+)", lambda m, t: (
        f"Only {m.group(1)} questions have a checked answer (the FAQ aims for at least "
        f"{m.group(2)}); unanswered ones are never added.")),
    (r"research failed|^gap: \w+ error\b", lambda m, t: "Research failed; the next Rebuild tries again"),
    (r"no fact field answers", lambda m, t: "No checked fact answers this yet"),
]


def _field_gap(t: str, fields: dict) -> str | None:
    """questions.py's per-field form "gap: <field> <status>: …; <field> not researched"."""
    if not fields or not t.startswith("gap: "):
        return None
    keys = [m.group(1) for m in re.finditer(r"(?:^gap: |;\s*)(\w+) ", t) if m.group(1) in fields]
    return ("No checked answer yet for: " + ", ".join(dict.fromkeys(fields[k] for k in keys))) if keys else None


def plain_reason(text, topics: dict, fields: dict | None = None) -> str:
    """One plain reason; never a raw topic or field key, never "asked 1×"."""
    t = " ".join(str(text or "").split())
    for pat, say in _RULES:
        m = re.search(pat, t)
        if m:
            return say(m, topics or {})
    named = _field_gap(t, fields or {})
    if named:
        return named
    if t.startswith("gap"):
        return "No checked fact answers this yet"
    for k, lab in {**(topics or {}), **(fields or {})}.items():   # unknown reason: only real
        if "_" in k:                                             # keys (with "_") as labels
            t = re.sub(rf"\b{re.escape(k)}\b", lambda _m, lab=lab: lab, t)
    t = re.sub(r";?\s*asked \d+×", "", t)
    return re.sub(r"\b(\w+)_(\w+)\b", lambda m: m.group(0).replace("_", " "), t).replace("_", " ").strip(" ;") \
        or "reason not recorded"


CHANGE = {"added": "Added", "removed": "Removed"}


def _q(x: dict) -> str:
    return f"„{escape(str(x.get('question') or 'question not recorded'))}“"


def _list(title: str, items: list[str]) -> str:
    return (f"<h4>{escape(title)} · {len(items)}</h4><ul class='wb-findings'>"
            + "".join(f"<li>{i}</li>" for i in items) + "</ul>") if items else ""  # html-safe: every caller escapes the items


def _folded(title: str, items: list[str]) -> str:
    """Folded (the user: "too long"): the first SHOWN rows, then "Show all N"."""
    if not items:
        return ""
    li = lambda xs: "".join(f"<li>{i}</li>" for i in xs)  # noqa: E731  # html-safe: every caller escapes the items
    more = (f"<details class='wb-more'><summary>Show all {len(items)}</summary>"  # html-safe: li() of escaped items
            f"<ul class='wb-findings'>{li(items[SHOWN:])}</ul></details>" if len(items) > SHOWN else "")
    return (f"<details class='wb-more'><summary>{escape(title)} · {len(items)}</summary>"  # html-safe: li() of escaped items; more is built above
            f"<ul class='wb-findings'>{li(items[:SHOWN])}</ul>{more}</details>")


def plan_html(report: dict, questions: dict | None, when, topics: dict | None = None,
              fields: dict | None = None) -> str:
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
        out.append(f"<p class='wb-small'>{escape(plain_reason(plan['note'], topics))}</p>")
    picked = [x for x in plan.get("picked") or [] if isinstance(x, dict)]
    skipped = [x for x in plan.get("skipped") or [] if isinstance(x, dict)]
    out.append(_list("On the page", [f"{_q(x)}: {escape(plain_reason(x.get('why'), topics, fields))}"
                                     for x in picked]))
    out.append(_folded("Not on the page", [f"{_q(x)}: {escape(plain_reason(x.get('reason'), topics, fields))}"
                                           for x in skipped]))
    ch = [x for x in report.get("faq_changes") or [] if isinstance(x, dict)]
    out.append(_list("Changed since the last build",
                     [f"{CHANGE.get(str(x.get('change')), escape(str(x.get('change') or 'Changed')))}: "
                      f"{_q(x)}: {escape(plain_reason(x.get('reason'), topics, fields))}" for x in ch]))
    if not picked and not skipped and not plan.get("note"):
        out.append("<p class='wb-small'>No questions yet.</p>")
    return "<div class='wb-faq-plan'>" + "".join(out) + "</div>"


SOURCE_KIND = {"iu_faq": "IU FAQ pages", "forum": "Forums, question text only",
               "user": "Added in the chat"}


def _n(k: int) -> str:
    return f"{k} question{'s' if k != 1 else ''}"


def sources_html(questions: dict | None) -> str:
    """Where the questions come from: per kind and site, how many questions."""
    qs = [q for q in (questions or {}).get("questions") or [] if isinstance(q, dict)] \
        if isinstance(questions, dict) else []
    if not qs:
        return "<p class='wb-small'>Sources: not researched yet (the next Rebuild researches them)</p>"
    count: dict[tuple, set] = {}
    for q in qs:
        for s in q.get("sources") or []:
            if not isinstance(s, dict):
                continue
            from urllib.parse import urlsplit
            try:
                host = urlsplit(str(s.get("url") or "")).hostname
            except ValueError:
                host = None
            count.setdefault((s.get("kind"), host), set()).add(q.get("id") or q.get("question"))
    rows = [f"{escape(SOURCE_KIND.get(k, str(k or 'Other source')))}"
            + (f" ({escape(h)})" if h and k != "user" else "") + f": {_n(len(ids))}"
            for (k, h), ids in sorted(count.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))]
    return _list("Where the researched questions come from", rows)


def _topic(k: str, topics: dict) -> str:
    return (topics or {}).get(k) or str(k).replace("_", " ").capitalize()


def rules_html(cfg: dict, topics: dict) -> str:
    """config build.yaml faq, in plain words (labels from config/question_topics.yaml)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    order = ", ".join(_topic(k, topics) for k in cfg.get("topic_order") or [])
    life = ", ".join(_topic(k, topics) for k in cfg.get("lifestyle_topics") or [])
    rows = [f"At most {escape(str(cfg.get('max', 'not set')))} questions; at least {escape(str(cfg.get('min', 'not set')))} "
            "when enough have a checked answer, never padded with unanswered ones",
            "Every answer comes only from checked facts matched to its question",
            f"One question about fitting study into life ({escape(life) or 'not set'}) is always "
            "shown when a fact answers it",
            "A question about this programme comes before a general one; then the most asked",
            "Each topic gets its most asked question first, topics in this order (it also "
            "breaks ties): " + (escape(order) or "not set"),
            "Forums give only the question text, never their answers",
            f"The questions are rebuilt on every Rebuild; forum pages are fetched again after "
            f"{escape(str(cfg.get('refresh_days', 'not set')))} days"]
    return _list("Rules", rows)

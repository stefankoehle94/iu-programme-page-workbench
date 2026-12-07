"""The page's FAQ from the questions people really ask (the user via Control, 2026-12-03).

Facts writes data/questions/<slug>.json (IU FAQ pages and robots-allowed forums, question
text only; shape agreed 2026-12-03): per question its topic, sources, `seen` (how many
sources asked it), the fact fields and live fact ids that answer it, status answerable | gap.

Here:
- pick(): 6–8 questions (config build.yaml `faq`). Only answerable ones with a fact usable on
  the page; scope "programme" before "general" at every step; config faq.topic_order breaks
  ties and orders the topic coverage. Facts' `general` forms are what is shown (a split
  double question gives one pick per part); a question with no general form is skipped. A lifestyle-fit question (job, family, time, lifestyle) is always picked when a
  fact answers it; then the most asked question of each topic not yet covered; then the most
  asked of the rest. Every pick and every skip has a reason (report + rationale).
- check_faq(): gate `faq_questions` (catalogue row "faq"). Fails when a picked question is
  missing or its answer cites no fact matched to it. No questions file, or nothing
  answerable = not run (never a pass). Not in required_checks: until Facts' research has
  run it shows "not run" without blocking; a fail blocks like every gate.
- add_user_question(): a question the user adds in the Workbench chat goes into the file
  (kind "user", status gap until Facts' research matches facts). is_stale(): the file is
  researched again after `refresh_days`. changes(): what the FAQ gained or lost, with why.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from pipeline.build.safe_path import segment   # no ../ in file paths (audit 2026-12-05)

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = Path("data") / "questions"
NO_FILE = "no questions file yet (Facts' question research)"


def norm(text: str) -> str:
    return " ".join(str(text or "").split())


def question_id(text: str) -> str:
    """q_ + sha256 of the whitespace-collapsed, lower-cased question (shared with Facts)."""
    return "q_" + hashlib.sha256(norm(text).lower().encode("utf-8")).hexdigest()[:12]


def path_for(slug: str, root: Path = ROOT) -> Path:
    return root / QUESTIONS / f"{segment(slug)}.json"


def load_questions(slug: str, root: Path = ROOT) -> dict | None:
    p = path_for(slug, root)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


# ---------- 1. pick ----------

def _parts(questions: list[dict], skipped: list[dict]) -> list[dict]:
    """What may reach the page: Facts' `general` forms (bb0c074: a list; a double question is
    split, each part with its own topic, fields, fact_ids, status; IU's and the user's own
    questions carry [the question itself]). An empty list = no form passed Facts' rule check:
    skipped with Facts' reasons. No `general` key (older file): the question as it is. The
    original text and sources stay in the file for the record."""
    out = []
    for item in questions:
        oid = item.get("id") or question_id(item.get("question", ""))
        forms = item.get("general")
        if forms is None:
            out.append({**item, "id": oid})
            continue
        if not forms:
            why = "; ".join(item.get("general_problems") or []) or "no general form passed"
            skipped.append({"id": oid, "question": norm(item.get("question")),
                            "reason": f"no general form without personal details ({why})"})
            continue
        for k, g in enumerate(forms, 1):
            out.append({**item, **{x: g[x] for x in ("question", "topic", "fields", "fact_ids",
                                                     "status") if x in g},
                        "id": oid if len(forms) == 1 else f"{oid}#{k}",
                        "gap_reason": g.get("gap_reason") or item.get("gap_reason")})
    return out


def pick(doc: dict | None, usable_ids: set, cfg: dict) -> dict:
    """{picked: [{id, question, topic, seen, fact_ids, why}], skipped: [{id, question,
    reason}], note}. fact_ids keeps only the matched facts usable on this page."""
    if doc is None:
        return {"picked": [], "skipped": [], "note": NO_FILE}
    limit, low = int(cfg.get("max", 8)), int(cfg.get("min", 6))
    lifestyle = set(cfg.get("lifestyle_topics") or [])
    order = list(cfg.get("topic_order") or [])

    def rank(topic):
        return order.index(topic) if topic in order else len(order)
    ready, skipped = [], []
    for item in _parts(doc.get("questions") or [], skipped):
        base = {"id": item["id"], "question": norm(item.get("question"))}
        if item.get("status") != "answerable":
            skipped.append({**base, "reason": f"gap: {item.get('gap_reason') or 'no fact answers it yet'}"})
            continue
        ids = [f for f in item.get("fact_ids") or [] if f in usable_ids]
        if not ids:
            skipped.append({**base, "reason": "no matched fact is usable on the page "
                                              "(a gap, rejected or outdated fact)"})
            continue
        ready.append({**base, "topic": item.get("topic") or "other",
                      "scope": item.get("scope") or "programme",
                      "seen": int(item.get("seen") or 1), "fact_ids": ids})
    # a question about this programme before a general study-life one (Facts 2026-12-03),
    # then the most asked, then the topic order (config faq.topic_order: ties and coverage)
    ready.sort(key=lambda x: (x["scope"] != "programme", -x["seen"], rank(x["topic"]),
                              x["question"]))
    picked: list[dict] = []

    def take(x, why):
        picked.append({**x, "why": why})

    first = next((x for x in ready if x["topic"] in lifestyle), None)
    if first:
        take(first, f"lifestyle fit (topic {first['topic']}): always picked when a fact "
                    f"answers it; asked {first['seen']}×")
    # coverage: one per topic, topics in the config order (others after, by their best question)
    best = {}
    for x in ready:
        best.setdefault(x["topic"], x)
    for t in sorted(best, key=lambda t: (rank(t), ready.index(best[t]))):
        x = best[t]
        if len(picked) >= limit:
            break
        if x["id"] not in {p["id"] for p in picked} and t not in {p["topic"] for p in picked}:
            where = f" (topic order #{rank(t) + 1})" if t in order else ""
            take(x, f"asked {x['seen']}×; the most asked question on topic {t}{where}")
    done = {p["id"] for p in picked}
    for x in ready:                                     # then the most asked of the rest
        if len(picked) >= limit:
            break
        if x["id"] not in done:
            take(x, f"asked {x['seen']}×; fills the FAQ once every topic is covered")
            done.add(x["id"])
    # over the limit = the reserve, in pick order: code swaps one in when a picked question
    # can't be answered (Control 2026-12-03)
    skipped += [{**x, "reserve": True,
                 "reason": f"over the limit of {limit} questions (asked {x['seen']}×)"}
                for x in ready if x["id"] not in done]
    note = (f"only {len(picked)} answerable question(s), fewer than {low}: said here, never "
            "padded with unanswered ones" if len(picked) < low else None)
    return {"picked": picked, "skipped": skipped, "note": note}


def is_yes_no(question: str, openers) -> bool:
    """A yes/no question (build.yaml faq_yes_no_openers), the faq_answer_first gate's rule: its
    first word is a yes/no verb and it offers no choice („oder")."""
    import re
    first = (re.findall(r"[\wÄÖÜäöüß]+", question or "") or [""])[0].lower()
    return first in {w.lower() for w in openers or []} and not re.search(r"\boder\b", question or "", re.I)


def code_answer(p: dict, facts_by_id: dict, openers=()) -> list[dict]:
    """The FAQ is code-owned (Control 2026-12-03): a picked question the writer/reviser left
    out or renamed is answered from its matched facts' own quotes, one fact sentence each,
    when the quote reads as a sentence. The judge checks it like any sentence. [] = none.
    A yes/no question is never filled this way (2026-12-07): a quote never starts with „Ja"
    or „Nein" and code can't decide which, so it would fail faq_answer_first every round;
    [] makes it unanswered and the swap brings in a reserve question."""
    if is_yes_no(p.get("question") or "", openers):
        return []
    out = []
    for fid in p.get("fact_ids") or []:
        q = norm((facts_by_id.get(fid) or {}).get("quote"))
        # a sentence: starts with a capital, digit or quote mark („denn keiner …" is a fragment)
        if q and q[-1] in ".!?" and 4 <= len(q.split()) <= 30 and (q[0].isupper() or q[0] in "0123456789„‚»«\"'(€"):
            out.append({"text": q, "type": "fact", "fact_ids": [fid]})
    return out[:2]


# ---------- 2./3. the check ----------

def _answers(page: dict) -> dict[str, list[dict]]:
    sec = next((s for s in page.get("sections") or [] if s.get("key") == "faq"), None) or {}
    by_id = {s["id"]: s for s in sec.get("sentences") or []}
    return {norm(i.get("question")).lower(): [by_id[x] for x in i.get("sentence_ids") or [] if x in by_id]
            for i in sec.get("faq") or []}


def answer_problem(sentences: list[dict], fact_ids) -> str | None:
    """None when the answer has a fact sentence and cites only the question's matched facts."""
    allowed = set(fact_ids or [])
    facts = [s for s in sentences if s.get("type") == "fact"]
    if not facts or not any(set(s.get("fact_ids") or []) & allowed for s in facts):
        return "the answer has no fact matched to this question"
    if any(set(s.get("fact_ids") or []) - allowed for s in facts):
        return "the answer cites a fact not matched to this question"
    return None


def check_faq(page: dict):
    from pipeline.checks.text import CheckResult, not_run
    plan = page.get("faq_plan")
    if plan is None:
        return not_run("faq_questions", "gate", NO_FILE, {"questions": 0})
    if not plan:
        return not_run("faq_questions", "gate", "no answerable question in the questions file",
                       {"questions": 0})
    answers, issues = _answers(page), []
    left_out = set(page.get("faq_left_out") or [])
    removed = set(page.get("faq_removed") or [])
    gaps, taken_off = [], []
    for p in plan:
        got = answers.get(norm(p["question"]).lower())
        if got is None and p.get("id") in left_out:
            # no fact answers it and code may not fill it: an FAQ gap, swapped or dropped by
            # the loop, never a guess and never a fail (the user 2026-12-07)
            gaps.append(p["question"])
        elif got is None and p.get("id") in removed:
            taken_off.append(p["question"])      # its answer failed; the loop swapped it out
        elif got is None:
            issues.append(f"missing frequent question: '{p['question']}'")
        else:
            why = answer_problem(got, p.get("fact_ids"))
            if why:
                issues.append(f"'{p['question']}': {why}")
    return CheckResult("faq_questions", "gate", not issues, None, issues,
                       input={"questions": len(plan), "gaps": gaps, "removed": taken_off},
                       checked=f"{len(plan)} picked question(s), each answered from its facts")


# ---------- 4. keeps updating ----------

def _now(now=None) -> str:
    return (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def log_changes(slug: str, entries: list[dict], root: Path = ROOT, now=None) -> None:
    """data/questions/<slug>.changes.jsonl: one line per FAQ change, with its reason."""
    if not entries:
        return
    p = root / QUESTIONS / f"{segment(slug)}.changes.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        for e in entries:
            fh.write(json.dumps({"at": _now(now), **e}, ensure_ascii=False) + "\n")


def add_user_question(slug: str, text: str, root: Path = ROOT, now=None) -> dict:
    """The user's question from the Workbench chat. Stored once (same text = same id), as a
    gap until Facts' question research matches facts to it. Never an answer."""
    question = norm(text)
    if not question:
        raise ValueError("empty question")
    p = path_for(slug, root)
    doc = load_questions(slug, root) or {"slug": slug, "generated_at": None, "questions": []}
    qid = question_id(question)
    if any(x.get("id") == qid or norm(x.get("question")).lower() == question.lower()
           for x in doc.get("questions") or []):
        return {"added": False, "id": qid}
    at = _now(now)
    doc.setdefault("questions", []).append({
        "id": qid, "question": question, "topic": "other",
        "sources": [{"kind": "user", "url": None, "retrieved_at": at}],
        "seen": 1, "first_seen": at, "fields": [], "fact_ids": [], "status": "gap",
        "gap_reason": "new: waits for Facts' question research"})
    _write_atomic(p, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    log_changes(slug, [{"change": "added", "id": qid, "question": question, "by": "user",
                        "reason": "the user added it in the Workbench chat"}], root, now)
    return {"added": True, "id": qid}


def is_stale(doc: dict | None, now=None, days: int = 30) -> bool:
    at = (doc or {}).get("generated_at")
    if not at:
        return True
    then = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    return ((now or datetime.now(timezone.utc)) - then).days >= days


def changes(prev: list[dict] | None, picked: list[dict], skipped: list[dict]) -> list[dict]:
    """What the page's FAQ gained or lost since the last build, each with its reason."""
    before = {p["id"]: p for p in prev or []}
    now_ids = {p["id"] for p in picked}
    why_out = {s["id"]: s["reason"] for s in skipped}
    out = [{"change": "added", "id": p["id"], "question": p["question"], "reason": p.get("why", "")}
           for p in picked if p["id"] not in before]
    out += [{"change": "removed", "id": i, "question": p["question"],
             "reason": why_out.get(i, "no longer in the questions file")}
            for i, p in before.items() if i not in now_ids]
    return out


if __name__ == "__main__":
    # python -m pipeline.build.faq add <slug> "<question>"   (the Workbench chat)
    if len(sys.argv) == 4 and sys.argv[1] == "add":
        print(json.dumps(add_user_question(sys.argv[2], sys.argv[3]), ensure_ascii=False))
        sys.exit(0)
    print(__doc__)
    sys.exit(2)

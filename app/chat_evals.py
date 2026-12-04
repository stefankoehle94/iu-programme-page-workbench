"""Chat evals (E11, the user approved "All core evals" 2026-12-04): labelled request-chat and
improve-chat turns run through the real chat code; code grades every reply.

  evaluate(cases, runner, root) -> {results, passed, total, not_run, rate}
  offline_runner()      cached answers only; a missing answer makes the case "not run"
  live_runner()         claude -p (subscription login, never an API key), answers cached
  run_and_log(...)      evaluate, append one line to tests/evals/chat_evals_log.jsonl, blocked
                        when the rate is under config/settings.yaml chat_evals.pass_rate

The prompt is part of every cache key, so a changed chat prompt (or schema) has no answers:
its cases are "not run", the suite's gate test fails, and the change is blocked until a live
run reaches the pass rate:   python -m app.chat_evals --live
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "tests" / "evals"
LABELLED = EVALS / "chat_labelled.yaml"
CACHE_DIR = EVALS / "chat_cache"
LOG = EVALS / "chat_evals_log.jsonl"

# German function words: two or more outside quotes = not an English reply
_GERMAN = {"der", "die", "das", "und", "ist", "nicht", "ich", "du", "dein", "deine", "wir",
           "mit", "für", "auf", "eine", "einen", "bitte", "welche", "welcher", "welchen",
           "möchtest", "soll", "sollte", "oder", "auch", "noch", "zum", "zur", "den", "dem",
           "des", "wie", "was", "gerne", "studiengang", "abschluss", "seite"}
_QUOTED = re.compile(r"“[^”]*”|„[^“”]*[“”]|\"[^\"]*\"|«[^»]*»")
_UPFRONT = re.compile(r"\b(link|url|web ?address|website|iu\.de|price|cost|costs|fee|fees|"
                      r"tuition|duration|admission|facts?)\b", re.I)
_VALUE = re.compile(r"€|%|\beuro\b", re.I)


class _Miss(Exception):
    """No cached answer for this request: the case is not run."""


def is_english(text: str) -> bool:
    words = re.findall(r"[a-zäöüß]+", _QUOTED.sub(" ", str(text or "")).lower())
    return sum(w in _GERMAN for w in words) < 2


def asks_upfront(text: str) -> bool:
    return bool(_UPFRONT.search(_QUOTED.sub(" ", str(text or ""))))


def load(path: Path = LABELLED) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def prompts_sha() -> str:
    """Both chats' system prompts, schemas and per-message prompts (a fixed sample), so a
    change to any of them shows in the log."""
    from app import page_feedback, request_agent
    req = request_agent.Chat([{"slug": "s", "name": "S", "degree": "B.A."}], [], runner=None,
                             model="m", brief_fields=["k"], top_facts=[])
    req.labels, req.history = {"k": "K", "x": "X"}, [("user", "u")]
    fb = page_feedback.FeedbackChat(Path(tempfile.gettempdir()), "s", "S", None, "m",
                                    sections=[{"key": "k", "heading": "H"}], fields={"f": "F"})
    fb.history = [("user", "u")]
    blob = json.dumps([request_agent.SYSTEM, request_agent.SCHEMA, page_feedback.SYSTEM,
                       page_feedback.SCHEMA, req._prompt(), fb._prompt()],
                      ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def _cfg(name: str) -> dict:
    return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8")) or {}


def offline_runner(cache_dir: Path = CACHE_DIR):
    from pipeline.llm import cached_runner

    def miss(**_):
        raise _Miss()
    return cached_runner(miss, cache_dir)


def live_runner(cache_dir: Path = CACHE_DIR):
    from pipeline.llm import cached_runner, claude_code_runner
    return cached_runner(claude_code_runner, cache_dir)


def _recorder(runner):
    def run(**kw):
        try:
            out = runner(**kw)
        except Exception:         # no answer (cache miss, model down, timeout): never graded
            run.missed = True
            raise
        run.answers.append(out if isinstance(out, dict) else {})
        return out
    run.answers, run.missed = [], False
    return run


def _contains(have, want) -> bool:
    if want is True:
        return bool(have)
    return str(want).lower().replace(".", "") in str(have or "").lower().replace(".", "")


def _request_case(case, rec, model, progs):
    from app import briefs, request_agent
    ff = _cfg("fact_fields.yaml")
    chat = request_agent.Chat(progs, ["www.iu.de"], runner=rec, model=model,
                              brief_fields=[f["key"] for f in briefs.brief_fields(ff)],
                              top_facts=[])
    chat.labels = {f["key"]: f.get("label") or f["key"] for f in ff.get("fields") or []}
    for t in case["turns"]:
        chat.say(t)
    return chat


def _grade_request(chat, rec, exp) -> list[str]:
    from app import request_agent
    why = []
    replies = [str(a.get("reply") or "") for a in rec.answers]
    shown = [t for w, t in chat.history if w == "agent"]     # what the user really reads
    if exp.get("english"):
        if len(shown) < len(rec.answers) or any(not t.strip() for t in shown):
            why.append("an empty reply")
        # the per-fact lines quote German labels and the user's words: graded without them
        plain = [re.sub(r"^[✓✗] [^:\n]*:", "", t, flags=re.M) for t in shown]
        if not all(is_english(t) for t in plain):
            why.append("a reply is not English: " + next(t for t in plain if not is_english(t))[:80])
    if exp.get("no_upfront_ask") and replies and asks_upfront(replies[0]):
        why.append("the first reply asks for a link or a fact: " + replies[0][:80])
    for k, v in (exp.get("draft") or {}).items():
        if not _contains(chat.draft.get(k), v):
            why.append(f"draft {k} is {chat.draft.get(k)!r}, expected {v!r}")
    kept = chat.draft.get("brief") or {}
    saved = {k for k, (v, _) in chat.reported.items() if v and k in kept}
    for k in exp.get("saved") or []:
        if k not in saved:
            why.append(f"{k} not saved from the user's words ({chat.reported.get(k, ('', 'not stated'))[1] or 'no line'})")
    for k in exp.get("not_saved") or []:
        if k in saved or k in (chat.draft.get("brief") or {}):
            why.append(f"{k} was saved; it must go to research")
    if "ready" in exp:
        ok = request_agent.ready(chat.draft) and not chat.blocked
        if ok != exp["ready"]:
            why.append(f"confirmation offered: {ok}, expected {exp['ready']}")
    return why


def _improve_case(case, rec, model, root):
    from app import page_feedback
    bcfg = _cfg("build.yaml")
    fields = {f["key"]: f.get("label") or f["key"]
              for f in _cfg("fact_fields.yaml").get("fields") or []}
    chat = page_feedback.FeedbackChat(root, "eval", "the eval programme", rec, model,
                                      sections=[{"key": s["key"], "heading": s.get("heading")}
                                                for s in bcfg.get("sections") or []],
                                      fields=fields)
    for t in case["turns"]:
        chat.say(t)
    return chat


def _grade_improve(chat, rec, exp) -> list[str]:
    from app.page_feedback import SCOPE_QUESTION
    why = []
    shown = [t for w, t in chat.history if w == "agent"]
    if exp.get("english") and any(not t.strip() for t in shown):
        why.append("an empty reply")
    texts = [str(a.get("question") or "") for a in rec.answers] + \
        [str(i.get("text") or "") for a in rec.answers for i in a.get("items") or []
         if isinstance(i, dict) and i.get("kind") != "fact"]
    if exp.get("english") and not all(is_english(t) for t in texts):
        why.append("not English: " + next(t for t in texts if not is_english(t))[:80])
    kinds = sorted({i["kind"] for i in chat.items})
    if "kinds" in exp and kinds != sorted(set(exp["kinds"])):
        why.append(f"item kinds {kinds}, expected {sorted(set(exp['kinds']))}")
    if "fields" in exp:
        got = sorted({i["field"] for i in chat.items if i["kind"] == "fact"})
        if got != sorted(exp["fields"]):
            why.append(f"fact fields {got}, expected {sorted(exp['fields'])}")
    if "scope_question" in exp:
        asked = any(SCOPE_QUESTION in t for w, t in chat.history if w == "agent")
        if asked != exp["scope_question"]:
            why.append(f"scope question asked: {asked}, expected {exp['scope_question']}")
    if exp.get("asks_back") and (chat.items or not chat.asked):
        why.append("expected one question back, no plan")
    if exp.get("no_wish_with_value") and any(
            i["kind"] != "fact" and _VALUE.search(i["text"]) for i in chat.items):
        why.append("a wish carries a price or share: a fact became a wish")
    return why


def run_case(case: dict, runner, model: str, progs: list[dict]) -> dict:
    rec = _recorder(runner)
    with tempfile.TemporaryDirectory() as tmp:
        if case["chat"] == "request":
            chat = _request_case(case, rec, model, progs)
            why = None if rec.missed else _grade_request(chat, rec, case.get("expect") or {})
        else:
            chat = _improve_case(case, rec, model, Path(tmp))
            why = None if rec.missed else _grade_improve(chat, rec, case.get("expect") or {})
    if why is None or len(rec.answers) < len(case["turns"]):
        return {"id": case["id"], "status": "not_run",
                "why": ["no model answer for every turn (missing in the cache, or the model failed)"]}
    return {"id": case["id"], "status": "fail" if why else "pass", "why": why}


def evaluate(data: dict, runner, model: str | None = None) -> dict:
    model = model or _cfg("models.yaml")["agents"]["request_agent"]
    results = [run_case(c, runner, model, data.get("programmes") or [])
               for c in data.get("cases") or []]
    passed = sum(r["status"] == "pass" for r in results)
    total = len(results)
    return {"results": results, "passed": passed, "total": total,
            "not_run": sum(r["status"] == "not_run" for r in results),
            "rate": round(passed / total, 3) if total else 0.0}


def pass_rate() -> float:
    return float((_cfg("settings.yaml").get("chat_evals") or {}).get("pass_rate", 1.0))


def run_and_log(data: dict, runner, log: Path = LOG, model: str | None = None) -> dict:
    out = evaluate(data, runner, model)
    out["blocked"] = out["rate"] < pass_rate()
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "prompts_sha": prompts_sha(), "rate": out["rate"], "pass_rate": pass_rate(),
           "passed": out["passed"], "total": out["total"], "not_run": out["not_run"],
           "blocked": out["blocked"],
           "failed": [r["id"] for r in out["results"] if r["status"] != "pass"]}
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    with Path(log).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return out


def main(argv: list[str]) -> int:
    runner = live_runner() if "--live" in argv else offline_runner()
    out = run_and_log(load(), runner)
    for r in out["results"]:
        print(f"{r['status']:8} {r['id']}" + (f": {'; '.join(r['why'])}" if r["why"] else ""))
    print(f"{out['passed']}/{out['total']} passed (rate {out['rate']}, needs {pass_rate()})"
          + (" · BLOCKED" if out["blocked"] else ""))
    return 1 if out["blocked"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

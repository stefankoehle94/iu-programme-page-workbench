"""The build loop's moves, apart from the page itself (the user 2026-12-06: faster rounds, fewer
human steps, more rounds OK; job 1 of docs/OPEN_2026-12-06.md).

    write       the writer writes the page once
    checks      code checks first (hard gates among them); the judge (Opus) runs only when no
                hard gate failed, and reads only sentences that changed (pipeline/build/sticky.py)
    decide      nothing fails: the fresh check; else the failures go to ONE reviser call
    revise      one reviser call per round; it gets every failure ordered by priority and every
                passing check as a constraint, and patches only the flagged sections (merge)
    guard       after a patch every hard gate and every check that reads a changed section runs
                again; a patch that breaks a check of equal or higher priority is reverted
    keep_best   the page is never worse than an earlier one; rounds used, or the same failures
                again after another approach was tried: the stop card names the conflict

Checks and their priority (hard_gate > facts > style_guide > seo) are declared in
config/build.yaml `loop`. A patch that fixes check A but breaks a LOWER priority check B is kept,
B goes on the next round's list and the pair is logged (data/conflicts.jsonl); a break of equal
or higher priority (any hard gate always) is reverted and the next reviser call names it.

LOOP_STEPS / LOOP_EDGES are what loop_diagram.py draws; tests/test_loop_steps.py runs the loop
and fails when it marks a step or makes a move not listed here.
"""
from __future__ import annotations

import copy
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from pipeline.util import utc_now

FRESH = "fresh_check"
HARD = "hard_gate"

# Plain words first, the technical term in brackets (the user 2026-12-07). The keys never change.
LOOP_STEPS = {"write": "AI writes the page (writer)",
              "checks": "Automatic checks, then a second AI reviews changed text (judge)",
              "decide": "Everything OK?",
              "fresh_check": "Final read-through by a new AI reviewer (fresh check)",
              "other_approach": "Same problems came back: try a different way, whole page can change",
              "revise": "AI fixes only the parts that failed (reviser)",
              "guard": "Safety check: keep the fix, or undo it if it broke something (regression guard)",
              "keep_best": "Keep the best version and ask the user (stop card)"}
LOOP_EDGES = (("start", "write", None), ("write", "checks", None),
              ("checks", "decide", "first time"), ("checks", "guard", "after a fix"),
              ("guard", "decide", "fix kept: nothing broke, or only a lesser one (logged)"),
              ("guard", "decide", "fix undone: a must-pass or equal/higher check broke"),
              ("decide", "fresh_check", "all checks pass"),
              ("decide", "revise", "something failed"),
              ("decide", "other_approach", "the same problems came back"),
              ("other_approach", "revise", "one more try, a different way"),
              ("decide", "keep_best", "out of tries, or the same problems came back"),
              ("fresh_check", "done", "reviewer agrees: release decision"),
              ("fresh_check", "revise", "reviewer's findings join the list"),
              ("fresh_check", "other_approach", "the same findings came back"),
              ("fresh_check", "keep_best", "out of tries, or the same problems came back"),
              ("revise", "checks", None), ("keep_best", "done", "best version kept"))

# What each step does and why, for the How it works screen (app/how_view.py shows it; a drift
# test makes sure every LOOP_STEPS key has one).
LOOP_WHY = {
    "write": "The AI writer drafts the whole page once, only from the saved facts. One draft "
             "keeps later tries (rounds) cheap: they fix that draft instead of starting again.",
    "checks": "Automatic checks run first, the must-pass rules (hard gates) among them. The "
              "second AI (judge) waits while a must-pass rule fails, so the cheap fix comes "
              "first; then it reads only the sentences that changed.",
    "decide": "If nothing fails, the page goes to the final read-through (fresh check). "
              "Otherwise the problems go to the AI fixer (reviser), most important first.",
    "fresh_check": "A new AI reviewer with no memory of the earlier tries reads the whole page "
                   "once more. It catches what the try-by-try view got used to.",
    "other_approach": "The same problems came back, so the AI fixer (reviser) may rework the "
                      "whole page and leave out a less important check that keeps clashing. "
                      "This happens once per repeat of the same problems, before the cycle "
                      "gives up.",
    "revise": "One fixer call per try gets every problem, most important first, and every "
              "passing check as a limit, and fixes only the parts that failed (a patch).",
    "guard": "After a fix, every must-pass rule and every check that reads a changed section "
             "runs again. This stops a fix for one check from quietly breaking another.",
    "keep_best": "The page is never worse than an earlier one. When the tries run out or "
                 "nothing moves, the best version is kept and a card (stop card) tells the "
                 "user what is still open.",
}

# ---------- check declarations: config/build.yaml `loop` ----------

def _loop(cfg: dict) -> dict:
    return (cfg or {}).get("loop") or {}


def tier(name: str, cfg: dict) -> str:
    d = (_loop(cfg).get("checks") or {}).get(name) or {}
    return d.get("tier") or _loop(cfg).get("default_tier") or "style_guide"


def rank(name: str, cfg: dict) -> int:
    """0 = highest priority. A tier the config doesn't list ranks last."""
    tiers = list(_loop(cfg).get("tiers") or [])
    t = tier(name, cfg)
    return tiers.index(t) if t in tiers else len(tiers)


def reads(name: str, cfg: dict) -> list[str]:
    """The sections a check reads (`all`, `head`, section keys); undeclared = all."""
    d = (_loop(cfg).get("checks") or {}).get(name) or {}
    return list(d.get("reads") or ["all"])


def cost(name: str, cfg: dict) -> str:
    """`code` (deterministic) or `llm` (needs the judge); an undeclared check counts as code."""
    return ((_loop(cfg).get("checks") or {}).get(name) or {}).get("cost") or "code"


def order(names: Iterable[str], cfg: dict) -> list[str]:
    """Check names, highest priority first; ties by name so the order is stable."""
    return sorted(set(names), key=lambda n: (rank(n, cfg), n))


def guard(old: Iterable[str], new: Iterable[str], cfg: dict, unknown: Iterable[str] = ()) -> dict:
    """The regression guard on the failing sets before and after a patch.
    keep: nothing broke; or something broke that ranks LOWER than the best check fixed (option
    b: it goes on the next round's list). Reverted: a hard gate broke, a check of equal or
    higher priority broke, or something broke and nothing was fixed. The fresh check isn't
    re-run by a patch, so it is neither fixed nor broken here. `unknown`: checks the page
    before the patch could not run (the judge was not asked): their findings are new, never a
    break."""
    old, new = set(old), set(new) - set(unknown)
    fixed = order(old - new - {FRESH}, cfg)
    broke = order(new - old - {FRESH}, cfg)
    top = fixed[0] if fixed else None
    out = {"keep": True, "fixed": fixed, "broke": broke, "top": top, "reason": ""}
    if not broke:
        return out
    if any(tier(b, cfg) == HARD for b in broke):
        why = "a hard gate broke"
    elif top is None:
        why = "it broke a check and fixed none"
    elif all(rank(b, cfg) > rank(top, cfg) for b in broke):
        return out
    else:
        why = f"it broke a check of equal or higher priority than {top}"
    return {**out, "keep": False, "reason": why}


def standing(keys: Iterable[str], total: float, cfg: dict) -> tuple:
    """How good a page is, lower = better: failing checks per tier (highest priority first),
    then the score. The fresh check isn't re-run by a patch, so it doesn't count."""
    tiers = list(_loop(cfg).get("tiers") or [])
    keys = [k for k in keys if k != FRESH]
    return tuple(sum(1 for k in keys if tier(k, cfg) == t) for t in tiers) + (-total,)


def worse(new: tuple, old: tuple) -> bool:
    """More failures in a higher tier, or the same failures and a lower score. A patch that
    fixes a higher tier may lose score."""
    return new[:-1] > old[:-1] or (new[:-1] == old[:-1] and new[-1] > old[-1])


def better(new: tuple, old: tuple) -> bool:
    return new < old


class Oscillation:
    """The same failure set twice: first another approach, again after that: escalate."""

    def __init__(self) -> None:
        self.seen: dict[frozenset, int] = {}

    def step(self, failing: frozenset) -> str:
        n = self.seen[failing] = self.seen.get(failing, 0) + 1
        return "ok" if n == 1 else "other" if n == 2 else "escalate"


def waivable(names: Iterable[str], rejected: dict | None, cfg: dict) -> list[str]:
    """The other approach after a reverted patch: the failing checks that rank LOWER than the
    check the patch kept breaking are left out of the next reviser call (the caller logs why).
    Never all of them: a call with nothing to fix is no approach."""
    names = list(names)
    if not rejected or not rejected.get("broke"):
        return []
    limit = min(rank(b, cfg) for b in rejected["broke"])
    drop = [k for k in names if rank(k, cfg) > limit]
    return [] if set(drop) >= set(names) else drop


def without_waived(f: dict, waived: list[str], tone_split: dict) -> dict:
    """The failures without the checks left out of this reviser call. tone_split = the tone
    gate's issues by kind {"hard": […], "soft": […]}: waiving tone_voice keeps the du and
    pressure findings (tone_hard), and the other way round."""
    names = set(waived)
    f = copy.deepcopy(f)
    gates = []
    for g in f["gates"]:
        if g["name"] == "tone_voice":
            keep = ([] if "tone_hard" in names else tone_split.get("hard", [])) + (
                [] if "tone_voice" in names else tone_split.get("soft", []))
            if not keep:
                continue
            g = {**g, "issues": keep}
        elif g["name"] in names:
            continue
        gates.append(g)
    f["gates"] = gates
    if "readability" in names and f.get("readability"):
        f["readability"] = {**f["readability"], "below_target": False, "sentences": []}
    if names & {"keyword_fit", "keyword_minimum", "keyword_placement"}:
        f.pop("keywords", None)
    if "partly_backed" in names:
        f["sentences"] = [v for v in f["sentences"] if v["verdict"] != "partly"]
    if "coverage" in names:
        f["coverage"] = []
    f["diagnosis"] = [i for i in f["diagnosis"] if i["name"] not in names]
    return f


# ---------- where a check points: the sections the reviser patches ----------

SENTENCE_ID = re.compile(r"\bs\d+\b")
HEAD = ("title", "meta_description", "hook")
HEAD_WORDS = {"title": re.compile(r"\btitle\b|<title>", re.I),
              "meta_description": re.compile(r"\bmeta\b|meta_description|meta description", re.I),
              "hook": re.compile(r"\bhook\b", re.I)}
KEY_ALIASES = {"meta": ["meta_description"], "head": ["title", "meta_description"]}


def flagged_sections(page: dict, ids=(), texts=(), keys=()) -> list[str]:
    """What findings point to: head lines (title, meta_description, hook) and section keys, by
    sentence id, by name, or by a quoted piece of text found in a sentence. Empty = the
    findings name nothing on the page."""
    sec_of = {s["id"]: sec["key"] for sec in page.get("sections") or []
              for s in sec.get("sentences") or []}
    keys_on_page = [sec["key"] for sec in page.get("sections") or []]
    known = list(HEAD) + keys_on_page
    out: list[str] = []

    def add(k):
        k = "hook" if str(k).startswith("hook:") else k       # hook:<interest> = the hook line
        for k2 in KEY_ALIASES.get(k, [k]):
            if k2 in known and k2 not in out:
                out.append(k2)
    for i in ids:
        add(sec_of.get(str(i)))
        add(str(i))
    for k in keys:
        add(k)
    for text in texts:
        raw = str(text or "")
        t = " ".join(raw.split()).lower()
        for sid in SENTENCE_ID.findall(t):
            add(sec_of.get(sid))
        for k in keys_on_page:
            if re.search(rf"(^|[\s:(]){re.escape(k)}($|[\s:,)])", t):
                add(k)
        for h, rx in HEAD_WORDS.items():
            if rx.search(raw):
                add(h)
        for q in re.findall(r"'([^']{6,})'", raw) + re.findall(r"„([^“]{6,})“", raw):
            qn = " ".join(q.split()).lower()
            for sec in page.get("sections") or []:
                if any(qn in " ".join(s.get("text", "").split()).lower()
                       for s in sec.get("sentences") or []):
                    add(sec["key"])
    return [k for k in known if k in out]


def partial_page(page_for_reviser: dict, flagged: list[str], faq: list | None = None) -> dict:
    """What the reviser sees: the head (the answer schema needs title and meta; only flagged
    ones may change) and only the flagged sections. With the faq flagged it also gets the
    written questions and answers, which it returns as `faq`."""
    return {**{k: v for k, v in page_for_reviser.items() if k != "sections"},
            "sections": [s for s in page_for_reviser["sections"] if s["key"] in flagged],
            **({"faq": faq} if faq and "faq" in flagged else {})}


def merge(base_out: dict, fix_out: dict, flagged: list[str]) -> dict:
    """The reviser's answer merged into the output it patched: only flagged head lines and
    sections can change; everything else stays word for word. The FAQ answers change only when
    the faq section was flagged and the reviser returned them."""
    out = {**base_out}
    for k in HEAD:
        if k == "hook" or k not in flagged:
            continue
        if str(fix_out.get(k) or "").strip():
            out[k] = fix_out[k]
    if "hook" in flagged:    # hook lines by interest: a returned line replaces that one only
        new = {k: str(v).strip() for k, v in (fix_out.get("hooks") or {}).items()
               if str(v or "").strip()}
        if not new and str(fix_out.get("hook") or "").strip():
            new = {"default": fix_out["hook"].strip()}
        if new:
            old = dict(base_out.get("hooks") or {})
            if not old and str(base_out.get("hook") or "").strip():
                old = {"default": base_out["hook"]}
            out["hooks"] = {**old, **new}
            if "hook" in base_out and "default" in new:
                out["hook"] = new["default"]
    got = {s.get("key"): s for s in fix_out.get("sections") or []}
    out["sections"] = [got[s["key"]] if s["key"] in flagged and s["key"] in got else s
                       for s in base_out.get("sections") or []]
    have = {s["key"] for s in out["sections"]}
    out["sections"] += [got[k] for k in flagged if k in got and k not in have and k != "faq"]
    if "faq" in flagged and fix_out.get("faq"):         # an empty list never wipes the answers
        out["faq"] = fix_out["faq"]
    if fix_out.get("feedback_used"):
        out["feedback_used"] = fix_out["feedback_used"]
    return out


# ---------- conflicts log, parallel LLM checks ----------

def log_conflict(path: Path | None, entry: dict) -> None:
    """One JSON line in data/conflicts.jsonl (path given by the caller; none = no file)."""
    if path is None:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": utc_now(), **entry}, ensure_ascii=False) + "\n")


def run_parallel(tasks: dict[str, Callable[[], Any]]) -> dict[str, Any]:
    """Independent LLM checks at the same time; each result by name. All finish before the
    first failure is raised, so no call is left running behind an error."""
    if len(tasks) <= 1:
        return {k: fn() for k, fn in tasks.items()}
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futures = {k: pool.submit(fn) for k, fn in tasks.items()}
        results, errors = {}, []
        for k, f in futures.items():
            try:
                results[k] = f.result()
            except Exception as e:      # noqa: BLE001 - re-raised below, after all finished
                errors.append(e)
    if errors:
        raise errors[0]
    return results


# ---------- the driver ----------

@dataclass
class LoopSteps:
    """The loop's steps (loop._build_page); run_loop calls them in order."""
    write: Callable[[], dict]                         # -> the writer's answer
    check: Callable[[int, dict, dict | None], dict]   # n, answer, base round -> this round
    failing: Callable[[dict], dict]                   # round -> {check name: detail}
    fresh: Callable[[dict], dict]                     # round -> the fresh check {agree, …}
    finish: Callable[[dict], dict]                    # round -> the release decision
    revise: Callable[[int, dict, dict, dict], dict]   # n, base, failing, hints -> answer
    guard: Callable[[int, dict, dict, dict], tuple[bool, dict | None]]  # n, base, new, failing
    # a kept patch whose round has "improved" true (fewer or lower-tier failures, or a higher
    # score) starts the oscillation count again
    keep_best: Callable[[dict, str], dict]            # base, kind -> exception result
    # kind: "rounds" (used up), "oscillation" (the same failures again after another approach),
    # "code_owned" (only checks built by code are open)
    on_step: Callable[[str], None] | None = None

    def mark(self, step: str) -> None:
        if self.on_step is not None:
            self.on_step(step)


def run_loop(s: LoopSteps, max_rounds: int) -> dict:
    """Write once, then revise until nothing fails and the fresh check agrees, the rounds are
    used, or the same failures come back after another approach was tried. A patch that is
    reverted gets one plain retry (it names the check it broke) before that counts. A kept
    patch that improved the page starts the count again: a slowly improving page is never
    escalated before max_rounds (the user: more rounds are fine, less human intervention)."""
    s.mark("write")
    out = s.write()
    s.mark("checks")
    base = s.check(1, out, None)
    n, osc, note, retried = 1, Oscillation(), None, set()
    while True:
        s.mark("decide")
        failing = s.failing(base)
        if not failing:
            s.mark("fresh_check")
            if s.fresh(base).get("agree"):
                return s.finish(base)
            failing = s.failing(base)            # the fresh check's findings joined the list
        if all(d.get("code_owned") for d in failing.values()):
            s.mark("keep_best")                  # only parts built by code are left: no reviser
            return s.keep_best(base, "code_owned")
        if n >= max_rounds:
            s.mark("keep_best")
            return s.keep_best(base, "rounds")
        key, act = frozenset(failing), "ok"
        if note is not None and key not in retried:
            retried.add(key)         # the first retry after a revert only names what broke
        else:
            act = osc.step(key)
        if act == "escalate":
            s.mark("keep_best")
            return s.keep_best(base, "oscillation")
        n += 1
        if act == "other":
            s.mark("other_approach")
        s.mark("revise")
        out = s.revise(n, base, failing, {"other": act == "other", "rejected": note})
        s.mark("checks")
        r = s.check(n, out, base)
        s.mark("guard")
        keep, note = s.guard(n, base, r, failing)
        if keep:
            if r.get("improved"):
                osc, retried = Oscillation(), set()
            base, note = r, None

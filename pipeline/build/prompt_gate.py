"""Prompt & rule gate: E1 loop regression evals + E2 judge eval auto-run (Control 2026-12-04, the
user: "All core evals"; docs/reviews/2026-12-04_eval-coverage.md). Goal: fewer human
interventions, because a prompt or rule change that breaks the loop never reaches a real build.

Before a real build (pipeline/build/command.py, the real root only), the gated set (the writer,
reviser and judge prompts and the rule config) is hashed. When it changed since the last
passing run:
  E2  the judge prompt changed → the labelled judge set (tests/evals/judge_labelled.yaml) runs
      live; its answers go to tests/evals/judge_cache.json, so the offline eval shows the real
      result, never "not run". Below config settings.yaml evals.judge_min_pass_rate → rejected.
  E1  the fixed planted failing pages (tests/evals/loop_cases.json: tone, readability, keyword
      placement, fact_once, hook, SEO) go through the real loop with the current prompts and
      config; each must be fixed within max_rounds → else rejected.
Accepted → the set is copied to data/evals/active/ and is what builds use. Rejected → the
previous active set stays in use (prompts and config), the change is flagged with its reason
(data/evals/gate_log.jsonl) and isn't evaluated again until it changes. With no earlier passing
set there is nothing to fall back to: the current set is used and the rejection says so.
Live calls go through the runner the build got (claude -p with the answer cache): no API spend.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from pipeline.util import utc_now as _now
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parents[2]
GATED = ("prompts/writer.md", "prompts/reviser.md", "prompts/judge.md",
         "config/build.yaml", "config/text_rules.yaml")
JUDGE = "prompts/judge.md"
LOOP_CASES = ROOT / "tests" / "evals" / "loop_cases.json"


def hashes(root: Path) -> dict:
    out = {}
    for rel in GATED:
        p = Path(root) / rel
        out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else None
    return out


def _dir(root: Path) -> Path:
    return Path(root) / "data" / "evals"


def load_state(root: Path) -> dict:
    try:
        return json.loads((_dir(root) / "gate_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(root: Path, state: dict, entry: dict) -> None:
    d = _dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / "gate_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(d / "gate_log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _active_complete(root: Path) -> bool:
    """The active set is whole and is exactly the last accepted one (its own hash list)."""
    act = _dir(root) / "active"
    try:
        stamp = json.loads((act / "hashes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return stamp == (load_state(root).get("accepted") or {}) and \
        all((act / rel).exists() for rel, h in stamp.items() if h)


def _make_active(root: Path, current: dict) -> None:
    """Copy the set into active.tmp, stamp it, then swap it in: never a mixed set."""
    d = _dir(root)
    tmp, act, old = d / "active.tmp", d / "active", d / "active.old"
    shutil.rmtree(tmp, ignore_errors=True)
    for rel in GATED:
        if (root / rel).exists():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / rel, tmp / rel)
    (tmp / "hashes.json").write_text(json.dumps(current, indent=1), encoding="utf-8")
    shutil.rmtree(old, ignore_errors=True)
    if act.exists():
        act.rename(old)
    tmp.rename(act)
    shutil.rmtree(old, ignore_errors=True)


def run_gate(root: Path, runner, models: dict, *, min_rate: float, run_judge=None, run_loop=None) -> dict:
    """The decision: {status: unchanged|accepted|rejected, use: current|active, reason, changed,
    results}. run_judge(runner, model) -> {passed, total, failed}; run_loop(runner, models) ->
    {passed, total, failed} (injected in tests; the real ones below)."""
    root = Path(root)
    current = hashes(root)
    state = load_state(root)
    accepted = state.get("accepted") or {}
    if current == accepted:
        return {"status": "unchanged", "use": "current", "changed": [],
                "reason": "no prompt or rule changed since the last passing eval"}
    rejected = state.get("rejected") or {}
    if rejected.get("hashes") == current:          # evaluated before: never twice for one change
        return {"status": "rejected", "use": "active" if _active_complete(root) else "current",
                "changed": rejected.get("changed"), "reason": rejected.get("reason"), "cached": True}
    changed = [r for r in GATED if current.get(r) != accepted.get(r)]
    results, why = {}, None
    try:
        why = _evaluate(changed, runner, models, min_rate, run_judge, run_loop, results)
    except Exception as e:  # noqa: BLE001 - a runner or loop error must not block every build
        use = "active" if _active_complete(root) else "current"
        reason = f"not run: the evals failed with {type(e).__name__}: {e}; using the {use} set, retried next build"
        _save(root, state, {"at": _now(), "changed": changed, "hashes": current, "status": "not_run",
                            "use": use, "reason": reason})
        return {"status": "not_run", "use": use, "changed": changed, "reason": reason}
    entry = {"at": _now(), "changed": changed, "hashes": current, "results": results}
    if why is None:
        _make_active(root, current)
        state = {**state, "accepted": current, "accepted_at": entry["at"], "rejected": None}
        _save_state_only(root, state)
        decision = {"status": "accepted", "use": "current", "changed": changed, "results": results,
                    "reason": "the evals pass: this prompt and rule set is now the active one"}
    else:
        use = "active" if _active_complete(root) else "current"
        if use == "current":
            why += " — no earlier passing set to fall back to: the current set is used, flagged"
        state = {**state, "rejected": {"hashes": current, "reason": why, "use": use,
                                       "changed": changed, "at": entry["at"]}}
        decision = {"status": "rejected", "use": use, "changed": changed, "results": results, "reason": why}
    _save(root, state, {**entry, "status": decision["status"], "use": decision["use"],
                        "reason": decision["reason"]})
    return decision


def summary(gate: dict) -> dict:
    """What report.json keeps (the page's 'What the agents did' line): the decision and the
    passed/total counts per eval, never the full results."""
    out = {k: gate.get(k) for k in ("status", "use", "reason", "changed")}
    counts = {name: {"passed": r.get("passed"), "total": r.get("total")}
              for name, r in (gate.get("results") or {}).items()
              if isinstance(r, dict) and "passed" in r and "total" in r}
    if counts:
        out["counts"] = counts
    return out


def _evaluate(changed, runner, models, min_rate, run_judge, run_loop, results) -> str | None:
    """E2 when the judge prompt changed, then E1. The reason a set fails, or None."""
    if JUDGE in changed:
        j = (run_judge or judge_live)(runner, models["judge"])
        rate = j["passed"] / j["total"] if j["total"] else 0.0
        results["judge"] = {**j, "rate": round(rate, 3), "min_rate": min_rate}
        if rate < min_rate:
            return (f"judge eval {j['passed']}/{j['total']} ({rate:.0%}) is below "
                    f"{min_rate:.0%} (config settings.yaml evals.judge_min_pass_rate)")
    lo = (run_loop or loop_live)(runner, models)
    results["loop"] = lo
    if lo["failed"]:
        return "loop regression: " + "; ".join(f"{f['id']} ({f['target']}): {f['why']}" for f in lo["failed"])
    return None


def _save_state_only(root: Path, state: dict) -> None:
    d = _dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / "gate_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def effective(root: Path, decision: dict) -> dict:
    """What the build uses: {"prompts": {name: text} (empty = the files in prompts/),
    "build_yaml": path, "text_rules": path}."""
    base = _dir(root) / "active" if decision.get("use") == "active" else Path(root)
    prompts = ({Path(r).stem: (base / r).read_text(encoding="utf-8") for r in GATED if r.startswith("prompts/")}
               if decision.get("use") == "active" else {})
    return {"prompts": prompts, "build_yaml": base / "config/build.yaml",
            "text_rules": base / "config/text_rules.yaml"}


# ---------- E2: the labelled judge set, live ----------

def judge_live(runner, model: str) -> dict:
    from pipeline.build import evals
    cases = evals.load_labelled()
    out = evals.run_live(cases, runner, model)     # writes the cache: the real result shows
    return {"passed": out["passed"], "total": len(cases),
            "failed": [{"id": f["id"], "why": f["why"]} for f in out["failed"]] +
                      [{"id": i, "why": "no answer"} for i in out["not_run"]]}


# ---------- E1: loop regression cases ----------

def load_loop_cases(path: Path = LOOP_CASES) -> list[dict]:
    cases = json.loads(Path(path).read_text(encoding="utf-8"))["cases"]
    for c in cases:                               # JSON keys are strings; tiers are numbers
        tiers = (c.get("sources_cfg") or {}).get("tiers") or {}
        c["sources_cfg"] = {**c["sources_cfg"], "tiers": {int(k): v for k, v in tiers.items()}}
    return cases


def target_status(report: dict, target: str, rules: dict) -> tuple[str, str]:
    """(pass|fail|not_run, why) of the target check in the loop's last round."""
    rounds = report.get("rounds") or []
    if not rounds:
        return "fail", "the loop ran no round"
    last = rounds[-1]
    if target == "readability":
        score = (last.get("readability") or {}).get("prose_score")
        need = ((rules.get("readability") or {}).get("target_min"))
        if score is None or need is None:
            return "not_run", "no readability score"
        return ("pass" if score >= need else "fail"), f"readability {score} (target {need})"
    g = next((g for g in last.get("gates") or [] if g.get("name") == target), None)
    if g is None:
        return "not_run", f"{target} didn't run"
    return g.get("status") or "fail", "; ".join(g.get("issues") or [])[:200]


def run_case(case: dict, runner, models: dict, *, build_cfg: dict, settings: dict,
             rules: dict | None = None, glossary: dict | None = None) -> dict:
    """The planted page goes to the reviser (round 1), then the normal loop until max_rounds."""
    from pipeline.build.inputs import usable_facts
    from pipeline.build.loop import assemble, build_page
    from pipeline.checks.text import load_rules
    rules = rules or load_rules()
    cfg = {**build_cfg, "sections": [s for s in build_cfg["sections"]
                                     if s["key"] not in (case.get("skip_sections") or [])],
           # the eval measures the reviser: code's default-hook fallback would hide a reviser
           # that never fixes the hook (2026-12-07)
           "hook_fallback": False}
    usable = usable_facts(case["fact_doc"], set(cfg["allowed_statuses"]))
    page = assemble(case["planted_output"], case["programme"], usable, cfg, keyword_map=case.get("keyword_map"))
    res = build_page(case["programme"], case["fact_doc"], runner, settings=settings, build_cfg=cfg,
                     models=models, source_urls=case["source_urls"], sources_cfg=case["sources_cfg"],
                     keyword_map=case.get("keyword_map"), rules=rules, glossary=glossary,
                     revise_from={"page": page, "failures": {"checks": {case["target"]: [
                         f"planted: the {case['target']} check fails on this page; fix it"]}}})
    st, why = target_status(res["report"], case["target"], rules)
    return {"id": case["id"], "target": case["target"], "status": st, "why": why,
            "rounds": len(res["report"].get("rounds") or [])}


def loop_eval(cases: list[dict], runner, models: dict, *, build_cfg: dict, settings: dict,
              rules: dict | None = None, glossary: dict | None = None) -> dict:
    results = [run_case(c, runner, models, build_cfg=build_cfg, settings=settings, rules=rules,
                        glossary=glossary) for c in cases]
    return {"passed": sum(r["status"] == "pass" for r in results), "total": len(results),
            "failed": [r for r in results if r["status"] != "pass"], "results": results}


def loop_live(runner, models: dict, root: Path = ROOT) -> dict:
    from pipeline.build.inputs import load_build_config
    from pipeline.checks.text import load_rules
    settings = read_yaml(Path(root) / "config/settings.yaml")
    return loop_eval(load_loop_cases(), runner, models,
                     build_cfg=load_build_config(Path(root) / "config/build.yaml"), settings=settings,
                     rules=load_rules(Path(root) / "config/text_rules.yaml"))

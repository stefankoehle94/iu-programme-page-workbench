"""Evals that recheck every check (the user's plan, 2026-12-03, item 2: "build in evals to
recheck everything").

Two kinds:
1. Check evals (offline, every test run): per Workbench check (config/build.yaml `checks`) one
   known-good page and one planted-bad page. A check counts only if it passes the good page
   and fails the bad one. Cases: tests/evals/check_cases.py.
2. Judge evals: labelled sentences (supported / partly / unsupported / framing_ok /
   framing_has_claim, tone ok / bad) in tests/evals/judge_labelled.yaml. Offline they read
   cached judge answers (tests/evals/judge_cache.json); a case without a cached answer is
   "not run", never a pass. A live run is only on demand and goes through Claude Code
   (claude -p, no API spend):
       python -m pipeline.build.evals judge --live
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import sys
from pathlib import Path
from unittest import mock

from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parents[2]
EVALS = ROOT / "tests" / "evals"
LABELLED = EVALS / "judge_labelled.yaml"
CACHE = EVALS / "judge_cache.json"


# ---------- 1. check evals ----------

def row_statuses(inputs: dict, build_cfg: dict, rules: dict | None = None,
                 glossary: dict | None = None) -> dict[str, str]:
    """Status of every catalogue row for one page. inputs: page, html, facts_by_id, judge,
    keyword_map, allowed, source_urls, sources_cfg, top_gaps (list), lighthouse (result or
    None), lighthouse_cfg, programme_name, patches (optional, see _patched)."""
    from pipeline.checks.text import load_glossary, load_rules
    rules = rules or load_rules()
    glossary = glossary if glossary is not None else load_glossary()
    with _patched(inputs.get("patches")):
        return _row_statuses(inputs, build_cfg, rules, glossary)


@contextlib.contextmanager
def _patched(patches):
    """Planted bugs for evals: (module path, attribute, replacement) set for the one run. A
    check that guards code against its own regression (same_facts_every_view) needs the bug."""
    with contextlib.ExitStack() as stack:
        for target, attr, new in patches or ():
            stack.enter_context(mock.patch(f"{target}.{attr}", new))
        yield


def _row_statuses(inputs: dict, build_cfg: dict, rules: dict, glossary: dict) -> dict[str, str]:
    from pipeline.build.gates import check_keyword_fit, status
    from pipeline.personalise.view_checks import run_view_gates
    from pipeline.build.loop import catalogue_rows, prose_html
    from pipeline.checks.lighthouse import check_lighthouse, check_no_layout_shift
    from pipeline.checks.text import CheckResult, check_readability, check_seo
    page, html = inputs["page"], inputs["html"]
    kw_cfg = build_cfg.get("keywords") or {}
    fit = check_keyword_fit(page, html, inputs.get("keyword_map"))
    gates = run_view_gates(page, html, inputs["facts_by_id"], set(inputs["allowed"]),
                      inputs["source_urls"], inputs["sources_cfg"], judge=inputs.get("judge"),
                      rules=rules, glossary=glossary, keyword_map=inputs.get("keyword_map"),
                      stuffing_max=kw_cfg.get("stuffing_max"), min_fit=kw_cfg.get("min_fit"),
                      fit=fit, build_cfg=build_cfg, programme_name=inputs.get("programme_name"))
    gaps = list(inputs.get("top_gaps") or [])
    top = CheckResult("top_facts", "gate", not gaps, None, [f"top fact is a gap: {f}" for f in gaps])
    read = check_readability(prose_html(page), rules)
    seo = check_seo(html, rules)
    seo_status = ("not_run" if status(seo) == "not_run" or seo.score is None
                  else "pass" if seo.score >= 100 else "fail")
    lh = check_lighthouse(inputs.get("lighthouse"), inputs.get("lighthouse_cfg") or {})
    shift = ([check_no_layout_shift(inputs.get("lighthouse"), inputs.get("lighthouse_cfg") or {})]
             if "variants" in page else [])
    rows = [{"name": c.name, "status": status(c)} for c in gates + [fit, top, read, lh] + shift]
    rows.append({"name": "seo", "status": seo_status})
    cat = build_cfg.get("checks") or {}
    out = {r["name"]: r["status"] for r in catalogue_rows(rows, cat, "variants" in page) if r["name"] in cat}
    # a hidden_unless_fail row is left out only while it passes
    return {k: out.get(k, "pass") for k in cat}


# kept for tests/evals/test_evals.py: the check-eval API the eval suite runs (module doc, kind 1)
def check_eval(row: str, good: dict, bad: dict, build_cfg: dict) -> dict:
    """One check's eval: counts only if it passes the good page and fails the bad one."""
    g, b = row_statuses(good, build_cfg).get(row), row_statuses(bad, build_cfg).get(row)
    return {"check": row, "good": g, "bad": b, "counts": g == "pass" and b == "fail"}


# ---------- 2. judge evals ----------

def load_labelled(path: Path = LABELLED) -> list[dict]:
    return read_yaml(path)["cases"]


def case_payload(case: dict) -> dict:
    """A one-sentence judge payload, the same shape the build sends (loop._judge_payload)."""
    facts = [{"id": f["id"], "field": f.get("field", "x"), "model": f.get("model"),
              "quote": f["quote"], "authority": f.get("authority", "iu"), "source_url": None,
              "publisher": f.get("publisher"), "data_as_of": f.get("data_as_of"),
              **({"price_kind": f["price_kind"], "label": f.get("label")} if f.get("price_kind") else {})}
             for f in case.get("facts") or []]
    return {"sections": [{"key": case.get("section", "content"), "heading": case.get("heading")}],
            "question_sections": [], "tone_rubric": case.get("tone_rubric"),
            "sentences": [{"id": "s1", "section": case.get("section", "content"),
                           "text": case["sentence"], "type": case["type"],
                           "cited_facts": facts}]}


def judge_prompt() -> str:
    return (ROOT / "prompts" / "judge.md").read_text(encoding="utf-8")


def case_key(case: dict, prompt: str | None = None) -> str:
    """Payload + the judge prompt: an answer to an older prompt never grades a new one."""
    body = json.dumps(case_payload(case), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256((body + "\n" + (prompt if prompt is not None else judge_prompt()))
                          .encode()).hexdigest()[:16]


def grade(case: dict, answer: dict | None) -> dict:
    """Compare a judge answer with the case's labels. No answer = not_run, never a pass."""
    if answer is None:
        return {"id": case["id"], "status": "not_run", "why": "no cached judge answer"}
    got = next((v["verdict"] for v in answer.get("sentences") or [] if v.get("id") == "s1"), None)
    want = case["label"]
    problems = [] if got == want else [f"verdict {got!r}, label {want!r}"]
    if "tone" in case:
        found = bool(answer.get("tone"))
        if found != (case["tone"] == "bad"):
            problems.append(f"tone findings {found}, label {case['tone']!r}")
    return {"id": case["id"], "status": "fail" if problems else "pass", "why": "; ".join(problems)}


def judge_eval(cases: list[dict], cache: dict) -> dict:
    """Offline: grade every labelled case against the cached answers."""
    results = [grade(c, cache.get(case_key(c))) for c in cases]
    return {"results": results,
            "passed": sum(r["status"] == "pass" for r in results),
            "failed": [r for r in results if r["status"] == "fail"],
            "not_run": [r["id"] for r in results if r["status"] == "not_run"]}


def run_live(cases: list[dict], runner, model: str, cache_path: Path = CACHE) -> dict:
    """On demand only: ask the judge (via `runner`) for every case and store the answers."""
    from pipeline.build import agents
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    for c in cases:
        cache[case_key(c)] = agents.judge(runner, model, case_payload(c))
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                          encoding="utf-8")
    return judge_eval(cases, cache)


def main(argv: list[str]) -> int:
    if argv[:1] != ["judge"]:
        print(__doc__)
        return 2
    cases = load_labelled()
    if "--live" in argv:
        from pipeline.llm import claude_code_runner
        models = read_yaml(ROOT / "config" / "models.yaml")
        out = run_live(cases, claude_code_runner, models["agents"]["judge"])
    else:
        cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
        out = judge_eval(cases, cache)
    print(f"judge evals: {out['passed']} passed, {len(out['failed'])} failed, "
          f"{len(out['not_run'])} not run")
    for r in out["failed"]:
        print(f"  FAIL {r['id']}: {r['why']}")
    return 1 if out["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

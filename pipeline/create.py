"""One "Create page" run (Stefan, 2026-12-02): the whole defined process for one page.

research -> facts -> keywords -> write + checks + revise -> release decision.
Each step is the owner's own command, called unchanged. The run stops only for exceptions;
every outcome is written to the decision log (data/decisions/<slug>.jsonl), where the
Workbench exception inbox shows it.

CLI: python -m pipeline.run create --programme <slug>
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from pipeline.decisions import (DECISIONS_DIR, append_decision, load_decisions,
                                open_exceptions)

ROOT = Path(__file__).resolve().parent.parent
PAGES_DIR = ROOT / "data" / "pages"
STEP_ORDER = ("research", "facts", "seo", "write")
STEP_LABEL = {"research": "Research", "facts": "Facts", "seo": "Keywords", "write": "Write"}
# exit codes a step may return and still let the run go on
OK_CODES = {"research": {0}, "facts": {0, 1}, "seo": {0}, "write": {0, 1}}
RUN_KINDS = ("step_failed", "not_built", "release_blocked", "hard_fail_3x", "ready_to_publish")


def step_args(step: str, slug: str) -> list[str]:
    return {"research": ["-m", "pipeline.run", "fetch", "--programme", slug],
            "facts": ["-m", "pipeline.run", "facts", "--programme", slug],
            "seo": ["-m", "pipeline.keywords", slug],
            "write": ["-m", "pipeline.run", "build", "--programme", slug]}[step]


def subprocess_runner(step: str, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _max_rounds() -> int:
    import yaml
    cfg = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
    return int(cfg.get("max_rounds", 3))


def built_steps() -> dict:
    import yaml
    steps = yaml.safe_load((ROOT / "config" / "workflow.yaml").read_text(encoding="utf-8"))
    keys = {"research": "research", "facts": "facts", "seo": "seo", "write": "write"}
    built = {s["key"]: s.get("built", False) for s in steps["steps"]}
    return {step: built.get(key, False) for step, key in keys.items()}


def _close_run_exceptions(decisions_dir: Path, slug: str, keep: tuple = ()) -> None:
    """A new run replaces the last run's outcome: close its open run exceptions."""
    for e in open_exceptions(load_decisions(decisions_dir, slug)):
        if e.get("exception_kind") in RUN_KINDS and e["who"] == "pipeline" \
                and (e["subject"], e["exception_kind"], e["reason"]) not in keep:
            append_decision(decisions_dir, slug, step=e["step"], subject=e["subject"],
                            action="resolve", reason="Replaced by a new Create-page run.",
                            evidence={}, overrules=e["id"])


def _exception(decisions_dir, slug, step, kind, reason, evidence) -> dict:
    """Log this run's outcome. Older run outcomes are closed; the same one already open is kept
    (re-runs don't duplicate)."""
    key = (f"run:{step}", kind, reason)
    _close_run_exceptions(decisions_dir, slug, keep=(key,))
    for e in open_exceptions(load_decisions(decisions_dir, slug)):
        if (e["subject"], e.get("exception_kind"), e["reason"]) == key:
            return e
    return append_decision(decisions_dir, slug, step=step, subject=f"run:{step}",
                           action="exception", exception_kind=kind, reason=reason,
                           evidence=evidence)


def create_page(slug: str, *, runner=subprocess_runner, built: dict | None = None,
                decisions_dir: Path = DECISIONS_DIR, pages_dir: Path = PAGES_DIR,
                log=lambda line: None) -> dict:
    """Run the whole process for one page. Returns {status, stopped_at, outputs}.
    status: 'ready_to_publish' (released, waits for the user to publish) or 'exception'."""
    built = built if built is not None else built_steps()
    outputs = {}
    write_started = None
    for step in STEP_ORDER:
        if not built.get(step):
            _exception(decisions_dir, slug, step, "not_built",
                       f"{STEP_LABEL[step]} is not built yet, so the page can't be made "
                       "properly. The run stopped here instead of skipping it.", {"step": step})
            return {"status": "exception", "stopped_at": step, "outputs": outputs}
        log(f"▶ {STEP_LABEL[step]}")
        if step == "write":
            write_started = time.time()
        code, out = runner(step, step_args(step, slug))
        outputs[step] = {"code": code, "output": out[-4000:]}
        for line in out.splitlines()[-15:]:
            log(f"   {line}")
        if code not in OK_CODES[step]:
            _exception(decisions_dir, slug, step, "step_failed",
                       f"{STEP_LABEL[step]} failed (exit {code}): "
                       f"{(out.strip().splitlines() or ['no output'])[-1][:200]}",
                       {"step": step, "exit_code": code})
            return {"status": "exception", "stopped_at": step, "outputs": outputs}
    path = Path(pages_dir) / slug / "report.json"
    if not path.exists() or (write_started and path.stat().st_mtime < write_started):
        # an old report.json from the last run never counts for this run
        _exception(decisions_dir, slug, "write", "step_failed",
                   "The build wrote no new report, so there is nothing to release.", {})
        return {"status": "exception", "stopped_at": "write", "outputs": outputs}
    rep = json.loads(path.read_text(encoding="utf-8"))
    decision = rep.get("decision") or {}
    status, reason = rep.get("status") or decision.get("status"), decision.get("reason", "")
    if status == "auto_released":
        _exception(decisions_dir, slug, "write", "ready_to_publish",
                   f"The page passed every check and was released ({reason}). Publish it?",
                   {"report": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT)
                    else str(path)})
        return {"status": "ready_to_publish", "stopped_at": None, "outputs": outputs}
    rounds = rep.get("rounds") or []
    kept = next((r for r in rounds if r.get("round") == rep.get("kept_round")),
                rounds[-1] if rounds else {})
    kind = "hard_fail_3x" if rounds and len(rounds) >= _max_rounds() and kept.get("failed") \
        else "release_blocked"
    _exception(decisions_dir, slug, "write", kind,
               f"Not released: {reason or 'the build reported an exception'}",
               {"report_status": status, "not_run": decision.get("not_run", []),
                "top_fact_gaps": decision.get("top_fact_gaps", [])})
    return {"status": "exception", "stopped_at": "write", "outputs": outputs}


def main(slug: str) -> int:
    out = create_page(slug, log=print)
    print(f"Create page {slug}: {out['status']}"
          + (f" (stopped at {out['stopped_at']})" if out["stopped_at"] else ""))
    # a stop for an exception is the run working as designed; crashes raise instead
    return 0

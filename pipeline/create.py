"""One "Create page" run (Stefan, 2026-12-02): the whole defined process for one page.

research -> facts -> images -> keywords -> write + checks + revise -> release decision.
Each step is the owner's own command, called unchanged. No step and no step gate stops the run
(the user 2026-12-07: every build reaches Write and the check loop): a step that failed, is not
built, or missed its gate (missing top facts, images, keywords) becomes an ISSUE (a decision-log
card the page's one issue list shows, with its action: resolve it or accept it with a reason).
Only a Write that produced no report stops: there is nothing to check, one card says "Try again".
Every outcome is written to the decision log (data/decisions/<slug>.jsonl), where the
Workbench exception inbox shows it.

CLI: python -m pipeline.run create --programme <slug>
     python -m pipeline.run create --all        (Phase 10: every programme, one command)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from pipeline.decisions import (DECISIONS_DIR, append_decision, load_decisions,
                                open_exceptions)
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent
PAGES_DIR = ROOT / "data" / "pages"
RUNS_DIR = ROOT / "data" / "runs"
STEP_ORDER = ("research", "facts", "images", "seo", "write")
STEP_LABEL = {"research": "Research", "facts": "Facts", "images": "Images", "seo": "Keywords",
              "write": "Write"}
# exit codes a step may return and still let the run go on
OK_CODES = {"research": {0}, "facts": {0, 1}, "images": {0}, "seo": {0}, "write": {0, 1}}
# Rule-based image selection, owned by Design system (on main since 6073bec):
# python -m pipeline.images.select <slug>; exit 1 = image problems (listed in its output).
RUN_KINDS = ("step_failed", "not_built", "release_blocked", "hard_fail_3x", "ready_to_publish",
             "missing_facts")


def step_args(step: str, slug: str, volume: str | None = None,
              approve_usd: float | None = None, refresh: bool = False) -> list[str]:
    """The owner's own command per step. Keyword volume: cached/none by default; a paid
    call only with volume='live' and the user's approve_usd cap."""
    seo = ["-m", "pipeline.keywords", slug]
    if volume:
        seo += ["--volume", volume]
    if approve_usd is not None:
        seo += ["--approve-usd", str(approve_usd)]
    fetch = ["-m", "pipeline.run", "fetch", "--programme", slug] + ([] if refresh else ["--reuse"])
    return {"research": fetch,
            "facts": ["-m", "pipeline.run", "facts", "--programme", slug],
            "images": ["-m", "pipeline.images.select", slug],       # per programme
            "seo": seo,
            "write": ["-m", "pipeline.run", "build", "--programme", slug]}[step]


def subprocess_runner(step: str, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _max_rounds() -> int:
    import yaml
    cfg = read_yaml(ROOT / "config" / "settings.yaml")
    return int(cfg.get("max_rounds", 3))


def built_steps() -> dict:
    import yaml
    steps = read_yaml(ROOT / "config" / "workflow.yaml")
    # images is part of step 5 (write) in the Workbench's 8 steps
    keys = {"research": "research", "facts": "facts", "images": "write", "seo": "seo",
            "write": "write"}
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


def _exception(decisions_dir, slug, step, kind, reason, evidence, keep: tuple = ()) -> dict:
    """Log this run's outcome. Older run outcomes are closed; the same one already open is kept
    (re-runs don't duplicate). Images is part of Workbench step 'write'. keep: other cards of
    this same run that stay open (the feedback's missing-facts card)."""
    step = {"images": "write"}.get(step, step)
    key = (f"run:{step}", kind, reason)
    _close_run_exceptions(decisions_dir, slug, keep=(key, *keep))
    for e in open_exceptions(load_decisions(decisions_dir, slug)):
        if (e["subject"], e.get("exception_kind"), e["reason"]) == key:
            return e
    return append_decision(decisions_dir, slug, step=step, subject=f"run:{step}",
                           action="exception", exception_kind=kind, reason=reason,
                           evidence=evidence)


# Which fact fields an open check needs (the stop card routes it to facts_research).
FACT_FIELDS_OF = {"price_label": ["price"]}


def facts_to_research(rep: dict) -> list[str]:
    """Fact fields the stop card routes to Facts research (the user's plan 2026-12-03, item 3):
    the top-fact gaps, plus the fields named in FACT_FIELDS_OF."""
    routes = (rep.get("stop_card") or {}).get("routes") or {}
    fields: list[str] = []
    for check, to in routes.items():
        if to != "facts_research":
            continue
        new = (list((rep.get("decision") or {}).get("top_fact_gaps") or [])
               if check == "top_facts" else FACT_FIELDS_OF.get(check, []))
        fields += [f for f in new if f not in fields]
    return fields


def default_research(slug: str, fields: list[str]) -> dict:
    """Facts' hook (pipeline/research.py, agreed 2026-12-03): allowed sources only, cached."""
    from pipeline.research import research
    return research(slug, fields)


def _research_requested(slug, pages_dir, decisions_dir, research_fn, tried, log) -> dict:
    """Facts the user asked for in "Improve with the agent" (pipeline/build/feedback): Facts
    research looks for them before Write (a field already found costs no run), so the writer
    can use them. Never a value from the chat. Returns {field: result}; {} = nothing asked."""
    from pipeline.build.feedback import requested_fields
    from pipeline.build.loop import accepted_gaps
    from pipeline.decisions import load_decisions
    fields = [f for f in requested_fields(pages_dir, slug) if f not in tried]
    if fields:            # a field the user accepted as a gap is never asked again
        done = {a["field"] for a in accepted_gaps(load_decisions(decisions_dir, slug), slug, fields)}
        fields = [f for f in fields if f not in done]
    if not fields:
        return {}
    if not research_fn:                       # a missing input is "not run", never a gap
        log(f"▶ Facts research not run (no research step): {', '.join(fields)}")
        return {f: {"status": "not_run", "reason": "no research step in this run"} for f in fields}
    log(f"▶ Facts research (asked for in the feedback): {', '.join(fields)}")
    tried.update(fields)
    try:
        got = research_fn(slug, fields) or {}
    except Exception as e:                    # an error is reported, never taken as a gap
        log(f"   research error: {type(e).__name__}: {e}")
        return {f: {"status": "error", "reason": f"{type(e).__name__}: {e}"} for f in fields}
    out = {f: got.get(f) if isinstance(got.get(f), dict) else {"status": "not_found"}
           for f in fields}
    from pipeline.build.feedback import mark_done
    mark_done(pages_dir, slug, [f for f, r in out.items() if r.get("status") == "found"])
    return out


def _requested_card(slug, decisions_dir, asked: dict, keep: tuple = ()) -> tuple:
    """A requested IU fact research didn't find: the missing-facts card asks the user (it
    doesn't stop the run: the wording feedback still goes on the page). An outside-world fact
    stays with research; it is never typed in."""
    from pipeline.step_gates import missing_fact_fields
    # only what research really looked for and didn't find; an error or a research that
    # didn't run is reported in the log, never shown as "the sources don't state it"
    left = [f for f, r in asked.items()
            if (r or {}).get("status") not in ("found", "error", "not_run")]
    fields = [f for f in missing_fact_fields(left) if f["authority"] != "external"]
    if not fields:
        return ()
    e = _exception(decisions_dir, slug, "facts", "missing_facts",
                   "Facts you asked for that the sources don't state: "
                   + ", ".join(f["label"] for f in fields),
                   {"step": "feedback", "fields": fields, "research": asked}, keep=keep)
    return ((e["subject"], e["exception_kind"], e["reason"]),)   # the run's outcome keeps it


# a failed exit is never re-run: the same input gives the same result.
RERUN_ON_EXIT: set = set()       # the user 2026-12-04: never re-run with the same input


def _run_gate(step, slug, gate, code, out, log, research_fn, tried, run_again, pre=None):
    """Check the step's result; while it isn't good enough and tries are left, re-run only this
    step (Facts: research only the missing fields). Returns (code, out, gate record).
    pre collects the facts research results and error for the card after Write."""
    pre = pre if pre is not None else {"results": {}, "error": None}
    history, used = [], 0
    while True:
        if code in OK_CODES[step]:
            res = gate["check"](slug)
        else:
            res = {"ok": False, "missing": [], "retry": step in RERUN_ON_EXIT,
                   "reason": f"the step ended with exit {code}"}
        history.append({k: res.get(k) for k in ("ok", "missing", "reason")})
        if res["ok"] or used >= int(gate.get("tries", 0)) or not res.get("retry"):
            break
        if step == "facts":
            todo = [f for f in res.get("missing") or [] if f not in tried]
            if not research_fn or not todo:
                break
            used += 1
            log(f"▶ Facts research before Write: {', '.join(todo)}")
            try:
                got = research_fn(slug, todo)
            except Exception as e:          # an error is reported, never taken as a gap; the
                err = f"{type(e).__name__}: {e}"[:300]     # research after Write tries again
                history[-1]["research_error"] = pre["error"] = err
                break
            tried.update(todo)
            pre["results"].update(got or {})
            continue
        used += 1
        log(f"▶ {STEP_LABEL[step]} again, only this step: {res.get('reason') or 'not good enough'}")
        code, out = run_again()
    return code, out, {"step": step, "ok": bool(res["ok"]), "tries_used": used,
                       "reason": res.get("reason") or "", "missing": res.get("missing") or [],
                       "history": history}


def _save_gates(pages_dir: Path, slug: str, gate_log: list[dict]) -> None:
    """data/pages/<slug>/step_gates.json: this run's gate results, for the Workbench."""
    folder = Path(pages_dir) / slug
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "step_gates.json.tmp"
    tmp.write_text(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "gates": gate_log}, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(folder / "step_gates.json")


def _stopped(pages_dir: Path, slug: str, step: str, outputs: dict) -> dict:
    """A stop before Write (Control 2026-12-03): progress.json says where the run stopped and
    how old the page on screen is, so the Workbench never shows an old page as current."""
    from pipeline.build.command import write_progress
    folder = Path(pages_dir) / slug
    rep = folder / "report.json"
    page_from = (datetime.fromtimestamp(rep.stat().st_mtime, timezone.utc)
                 .isoformat(timespec="seconds") if rep.exists() else None)
    msg = (f"Stopped at {STEP_LABEL[step]}; "
           + (f"the page shown is from {page_from}." if page_from else "no page yet."))
    write_progress(folder / "progress.json", {"done": True, "status": "exception",
                                              "stopped_at": step, "page_from": page_from,
                                              "message": msg})
    return {"status": "exception", "stopped_at": step, "page_from": page_from,
            "outputs": outputs}


def default_question_research(slug: str):
    """Facts' question research (data/questions/<slug>.json; agreed 2026-12-03)."""
    from pipeline import questions                     # Facts' module
    return questions.research_questions(slug)


def refresh_questions(slug: str, questions_fn, root: Path = ROOT, log=lambda line: None) -> dict:
    """The FAQ keeps updating (the user 2026-12-03): a missing or stale questions file
    (config build.yaml faq.refresh_days) is researched again before Write. An error or a
    missing hook is reported, never a stop: the page then uses the file as it is."""
    if questions_fn is None:                      # also: no hook = no read of data/
        return {"status": "not_run", "reason": "no question research hook"}
    from pipeline.build import faq
    from pipeline.build.inputs import load_build_config
    days = int((load_build_config(root / "config" / "build.yaml").get("faq") or {})
               .get("refresh_days", 30)) if (root / "config" / "build.yaml").exists() else 30
    if not faq.is_stale(faq.load_questions(slug, root), days=days):
        return {"status": "fresh"}
    log("▶ Questions research")
    try:
        got = questions_fn(slug)
    except ImportError as e:
        return {"status": "not_run", "reason": f"Facts' question research is not merged yet ({e})"}
    except Exception as e:                       # noqa: BLE001 - a FAQ never blocks a page
        return {"status": "error", "error": f"{type(e).__name__}: {e}"[:300]}
    return {"status": "researched", "result": got}


BUILD_LOCK = "build.lock"


@contextmanager
def page_lock(pages_dir: Path, slug: str):
    """data/pages/<slug>/build.lock holds this run's pid while it runs (audit 2026-12-05: a
    killed run left progress.json "running" forever). The Workbench counts an unfinished
    progress.json as running only while that pid lives; a crash still removes the lock.
    A lock another live process holds (the create run that started this build, or a second
    run of the page) is left alone, never stolen. Written atomically (tmp file + rename).
    Limit of pid locks: a dead run's pid reused by another process reads as alive until that
    process ends."""
    import re
    lock = Path(pages_dir) / slug / BUILD_LOCK
    mine = str(os.getpid())
    held = None
    if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug or ""):
        lock.parent.mkdir(parents=True, exist_ok=True)
        tmp = lock.with_name(f"{BUILD_LOCK}.{mine}.tmp")
        try:
            tmp.write_text(mine, encoding="utf-8")
            try:
                os.link(tmp, lock)                   # exclusive: fails if a lock exists
                held = lock
            except FileExistsError:
                try:
                    other = int(lock.read_text(encoding="utf-8").strip())
                except (OSError, ValueError):
                    other = None
                if other is None or other == os.getpid() or not _pid_alive(other):
                    tmp.replace(lock)                # a dead or broken lock is taken over
                    held = lock
        finally:
            tmp.unlink(missing_ok=True)
    try:
        yield held
    finally:
        try:
            if held is not None and held.read_text(encoding="utf-8").strip() == mine:
                held.unlink()
        except OSError:
            pass


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return pid > 0


def create_page(slug: str, *, questions_fn=None, questions_root: Path = ROOT, **kw) -> dict:
    """Run the whole process for one page. Returns {status, stopped_at, outputs, questions}.
    status: 'ready_to_publish' (released, waits for the user to publish) or 'exception'."""
    state = {"status": "not_run", "reason": "the run stopped before Write"}

    def before_write():
        state.clear()
        state.update(refresh_questions(slug, questions_fn, questions_root, kw.get("log") or (lambda l: None)))
    with page_lock(kw.get("pages_dir", PAGES_DIR), slug):
        out = _create_page(slug, before_write=before_write, **kw)
    out["questions"] = dict(state)
    return out


def _create_page(slug: str, *, runner=subprocess_runner, built: dict | None = None,
                 decisions_dir: Path = DECISIONS_DIR, pages_dir: Path = PAGES_DIR,
                 log=lambda line: None,
                 volume: str | None = None, approve_usd: float | None = None,
                 refresh: bool = False, research_fn=None, before_write=lambda: None,
                 gates: dict | None = None) -> dict:
    """gates: {step: {"check": fn(slug), "tries": n}} (pipeline/step_gates.gates_for); None =
    no gates (the run checks only exit codes, as before 2026-12-04)."""
    built = built if built is not None else built_steps()
    built = {"images": built.get("write", False), **built}
    outputs = {}
    write_started = None
    gate_log: list[dict] = []
    tried: set[str] = set()            # fact fields Facts research already tried in this run
    pre: dict = {"results": {}, "error": None}     # the facts gate's research, for the card
    asked: dict = {}                   # facts the user asked for in the feedback chat
    if gates:                          # never show the last run's gate results as this run's
        (Path(pages_dir) / slug / "step_gates.json").unlink(missing_ok=True)
    issue_keys: list[tuple] = []       # this run's issue cards (they stay open next to the verdict)

    def issue(step, kind, reason, evidence) -> None:
        """A step's problem is an issue, never a stop (plan 2026-12-07): its card stays open
        beside the cards the rest of this run logs."""
        e = _exception(decisions_dir, slug, step, kind, reason, evidence, keep=tuple(issue_keys))
        issue_keys.append((e["subject"], e["exception_kind"], e["reason"]))

    for step in STEP_ORDER:
        if not built.get(step):
            reason = (f"{STEP_LABEL[step]} is not built yet, so the page can't be made "
                      "properly. The run went on without it; this is an issue, not a pass.")
            if step == "write":                  # nothing to write and check: stop, one card
                _exception(decisions_dir, slug, step, "not_built", reason, {"step": step},
                           keep=tuple(issue_keys))
                return _stopped(pages_dir, slug, step, outputs)
            issue(step, "not_built", reason, {"step": step})
            continue
        log(f"▶ {STEP_LABEL[step]}")
        if step == "write":
            asked = _research_requested(slug, pages_dir, decisions_dir, research_fn, tried, log)
            before_write()
            write_started = time.time()
        code, out = runner(step, step_args(step, slug, volume, approve_usd, refresh))
        outputs[step] = {"code": code, "output": out[-4000:]}
        for line in out.splitlines()[-15:]:
            log(f"   {line}")
        gate = None
        if gates and step in gates:
            code, out, gate = _run_gate(step, slug, gates[step], code, out, log, research_fn, tried,
                                        lambda s=step: runner(s, step_args(s, slug, volume,
                                                                           approve_usd, refresh)),
                                        pre)
            outputs[step] = {"code": code, "output": out[-4000:]}
            gate_log.append(gate)
            _save_gates(pages_dir, slug, gate_log)
        asks = []
        if code in OK_CODES[step] and gate and not gate["ok"] and step == "facts":
            from pipeline.step_gates import missing_fact_fields
            asks = missing_fact_fields(gate["missing"])
        raises = bool(gate) and gates[step].get("issue", True)
        # a missing IU top fact is an issue the user can answer; an outside-world fact alone
        # stays a gap the agents keep researching. Write goes on either way, the page shows the gap
        if any(f["authority"] != "external" for f in asks) and raises:
            issue(step, "missing_facts",
                  "Missing facts before writing: " + ", ".join(f["label"] for f in asks),
                  {"step": step, "fields": asks, "gate": gate,
                   **({"research": pre["results"]} if pre["results"] else {}),
                   **({"research_error": pre["error"]} if pre["error"] else {})})
        elif code in OK_CODES[step] and gate and not gate["ok"] and step != "facts" and raises:
            issue(step, "step_failed",
                  f"{STEP_LABEL[step]} is not good enough: {gate['reason']}"
                  + (f" ({', '.join(gate['missing'][:5])})" if gate["missing"] else ""),
                  {"step": step, "gate": gate})
        if code not in OK_CODES[step]:
            issue(step, "step_failed",
                  f"{STEP_LABEL[step]} failed (exit {code}): "
                  f"{(out.strip().splitlines() or ['no output'])[-1][:200]}",
                  {"step": step, "exit_code": code, **({"gate": gate} if gate else {})})
            if step == "write":                  # no page and no report: nothing to check
                return {"status": "exception", "stopped_at": step, "outputs": outputs}
    path = Path(pages_dir) / slug / "report.json"
    if not path.exists() or (write_started and path.stat().st_mtime < write_started):
        # an old report.json from the last run never counts for this run
        _exception(decisions_dir, slug, "write", "step_failed",
                   "The build wrote no new report, so there is nothing to release.", {},
                   keep=tuple(issue_keys))
        return {"status": "exception", "stopped_at": "write", "outputs": outputs}
    rep = json.loads(path.read_text(encoding="utf-8"))
    fb_keep = tuple(issue_keys) + _requested_card(slug, decisions_dir, asked, tuple(issue_keys))
    decision = rep.get("decision") or {}
    status, reason = rep.get("status") or decision.get("status"), decision.get("reason", "")
    research = {"research": None, "research_needs_user": [], "research_error": None}
    fields = ([f for f in facts_to_research(rep) if f not in tried]
              if status != "auto_released" and research_fn else [])
    got = None
    if fields:
        # a missing fact goes to Facts research first, never straight to the user
        log(f"▶ Facts research: {', '.join(fields)}")
        try:
            got = research_fn(slug, fields)
        except Exception as e:                   # an error is reported, never taken as a gap
            got, research["research_error"] = None, f"{type(e).__name__}: {e}"
    elif pre["error"] and not pre["results"]:
        research["research_error"] = pre["error"]
    if status != "auto_released":
        # the facts gate's research before Write and this one together, for the card
        merged = {**pre["results"], **(got or {})}
        research["research"] = merged or None
        research["research_needs_user"] = [
            {"field": f, "status": r["status"], **({"reason": r["reason"]} if r.get("reason") else {}),
             **{k: r[k] for k in ("url", "file") if r.get(k)}}
            for f, r in merged.items()
            if isinstance(r, dict) and r.get("status") in ("needs_hand_save", "needs_approval")]
    if fields:
        if any(r.get("status") == "found" for r in (got or {}).values()):
            log("▶ Write again with the new facts")
            write_started = time.time()
            code, out = runner("write", step_args("write", slug, volume, approve_usd, refresh))
            outputs["write_after_research"] = {"code": code, "output": out[-4000:]}
            if code in OK_CODES["write"] and path.exists() and path.stat().st_mtime >= write_started - 1:
                rep = json.loads(path.read_text(encoding="utf-8"))
                decision = rep.get("decision") or {}
                status, reason = (rep.get("status") or decision.get("status"),
                                  decision.get("reason", ""))
    if status == "auto_released":
        if fb_keep:
            # the build released it, but this run has open issues (a failed step, a missing fact,
            # a fact asked for in the feedback):
            # nothing to publish yet. The card comes when every issue is resolved or accepted
            # (pipeline/build/issues.settle); the issue cards stay open.
            log("▶ Released by the checks, but issues from the steps are open: no publish card yet")
            _close_run_exceptions(decisions_dir, slug, keep=fb_keep)
            return {"status": "exception", "stopped_at": None, "held": True, "outputs": outputs}
        _exception(decisions_dir, slug, "write", "ready_to_publish",
                   f"The page passed every check and was released ({reason}). Publish it?",
                   {"report": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT)
                    else str(path), "built_at": rep.get("built_at"),
                    "open_checks": rep.get("open_checks") or []}, keep=fb_keep)
        return {"status": "ready_to_publish", "stopped_at": None, "outputs": outputs}
    rounds = rep.get("rounds") or []
    kept = next((r for r in rounds if r.get("round") == rep.get("kept_round")),
                rounds[-1] if rounds else {})
    # the loop gave up with gates still failing: rounds ran out, or it stopped after rounds
    # without progress (the user 2026-12-03: stop early after 2 such rounds)
    gave_up = len(rounds) >= _max_rounds() or "no progress" in str(rep.get("stopped") or "")
    kind = "hard_fail_3x" if rounds and gave_up and kept.get("failed") else "release_blocked"
    _exception(decisions_dir, slug, "write", kind,
               f"Not released: {reason or 'the build reported an exception'}",
               {"report_status": status, "not_run": decision.get("not_run", []),
                # the gate that blocked it: a later pass of that gate finds and resolves this card
                **({"failed": [decision["blocked_by"]]} if decision.get("blocked_by") else {}),
                "top_fact_gaps": decision.get("top_fact_gaps", []),
                # per open check: what was tried, why not fixed, the user's one action
                "open_checks": rep.get("open_checks") or [],
                # ONE card: each round, why the loop stopped, one action (plan 2026-12-03)
                "stop_card": rep.get("stop_card"),
                # Facts research for the missing facts: found / not_found / needs the user
                **{k: v for k, v in research.items() if v}}, keep=fb_keep)
    return {"status": "exception", "stopped_at": "write", "outputs": outputs}


def programme_slugs() -> list[str]:
    from pipeline import registry
    return [p["slug"] for p in registry.programme_list(ROOT)]


def create_all(slugs: list[str], *, create=create_page, runs_dir: Path = RUNS_DIR,
               decisions_dir: Path = DECISIONS_DIR, log=lambda line: None, **kw) -> dict:
    """Phase 10: Create page for every programme, one after the other. An exception or a crash
    in one programme is recorded and the next one still runs. Writes one summary file."""
    now = datetime.now(timezone.utc)
    started = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    for slug in slugs:
        log(f"=== {slug} ===")
        try:
            out = create(slug, decisions_dir=decisions_dir, log=log, **kw)
            row = {"slug": slug, "status": out["status"], "stopped_at": out["stopped_at"]}
        except Exception as e:          # noqa: BLE001 - one programme must not stop the others
            row = {"slug": slug, "status": "crashed", "stopped_at": None,
                   "error": f"{type(e).__name__}: {e}"[:300]}
            _exception(decisions_dir, slug, "write", "step_failed",
                       f"The Create-page run crashed: {row['error']}", {"error": row["error"]})
        row["open_exceptions"] = [e.get("exception_kind") for e in
                                  open_exceptions(load_decisions(decisions_dir, slug))]
        rows.append(row)
        log(f"=== {slug}: {row['status']}")
    summary = {"started": started, "programmes": rows}
    Path(runs_dir).mkdir(parents=True, exist_ok=True)
    (Path(runs_dir) / f"create-all_{now.strftime('%Y-%m-%dT%H-%M-%S-%fZ')}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main_all(volume: str | None = None, approve_usd: float | None = None,
             refresh: bool = False) -> int:
    from pipeline.step_gates import gates_for
    s = create_all(programme_slugs(), log=print, volume=volume, approve_usd=approve_usd,
                   refresh=refresh, research_fn=default_research,
                   questions_fn=default_question_research, gates=gates_for(ROOT))
    for p in s["programmes"]:
        print(f"{p['slug']}: {p['status']}" + (f" (stopped at {p['stopped_at']})"
                                               if p["stopped_at"] else ""))
    return 1 if any(p["status"] == "crashed" for p in s["programmes"]) else 0


def main(slug: str) -> int:
    from pipeline.step_gates import gates_for
    out = create_page(slug, log=print, research_fn=default_research,
                      questions_fn=default_question_research, gates=gates_for(ROOT))
    print(f"Create page {slug}: {out['status']}"
          + (f" (stopped at {out['stopped_at']})" if out["stopped_at"] else ""))
    # a stop for an exception is the run working as designed; crashes raise instead
    return 0

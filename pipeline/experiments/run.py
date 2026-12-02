"""Run one experiment end to end, then propose a flow from what it found.

run_experiment: freeze → simulate the frozen number of visits once → count → fixed winner
rule → result.json, report.md, experiment log, decision log. A test with a result never runs
again. propose_flow: weakest intent → reordered default page (stand-in for Phase 6) → gates →
waits for the user as ready_to_publish, or is logged and dropped.
"""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from pipeline.build.render import render
from pipeline.create import RUN_KINDS
from pipeline.decisions import append_decision, latest, load_decisions, open_exceptions
from pipeline.experiments import propose
from pipeline.experiments.analyse import arm_stats, decide
from pipeline.experiments.plan import freeze, validate_spec
from pipeline.experiments.report import check_report, intent_stats, render_report
from pipeline.tracking.events import read_events, replace_run
from pipeline.tracking.simulate import simulate

LOG_ACTION = {"winner": "winner", "hold": "hold", "not_run": "hold"}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log(exp_dir: Path, line: dict) -> None:
    p = Path(exp_dir) / "log.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run_id_for(spec: dict) -> str:
    """Same format the simulator uses, so the run can be found in events.jsonl."""
    return f"sim-{spec['slug']}-seed{spec['seed']}"


def run_experiment(spec: dict, rule: dict, *, exp_dir: Path, events_path: Path,
                   decisions_dir: Path, sim_cfg: dict, tracking_cfg: dict, sections: dict,
                   page_hash: str | None = None, variant_hashes: dict | None = None,
                   at: str | None = None) -> dict:
    problems = validate_spec(spec, rule)
    if problems:
        raise ValueError("experiment cannot start: " + "; ".join(problems))
    out_dir = Path(exp_dir) / spec["id"]
    if (out_dir / "result.json").exists():
        raise ValueError(f"experiment {spec['id']!r} already ran; a new test needs a new id")
    already = (out_dir / "plan.json").exists()
    plan = freeze(spec, rule, exp_dir, at=at)
    if not already:
        _log(exp_dir, {"at": plan["frozen_at"], "experiment": spec["id"], "kind": "freeze",
                       "hash": plan["hash"], "min_per_arm": plan["min_per_arm"],
                       "visits": plan["visits"]})

    cfg = copy.deepcopy(sim_cfg)
    cfg["split"] = dict(spec["split"])
    run_id = run_id_for(spec)
    events = simulate(cfg, tracking_cfg, slug=spec["slug"], sections=sections,
                      seed=spec["seed"], visits=plan["visits"])
    replace_run(Path(events_path), events, run_id)

    stats = arm_stats(read_events(Path(events_path), simulated=True), run_id)
    decision = decide(stats, plan)
    challenger = spec["arms"]["challenger"]
    by_intent = intent_stats(events, run_id, challenger)
    result = {"experiment": spec["id"], "run_id": run_id, "simulated": True,
              "stats": stats, "intent_stats": by_intent, "decision": decision,
              "page_hash": page_hash, "variant_hashes": dict(variant_hashes or {})}
    report = render_report(plan, stats, decision, by_intent, None, True)
    check = check_report(report, True)
    if not check.passed:  # never write a simulated report that does not say so
        raise RuntimeError(f"report check failed: {check.issues}")
    (out_dir / "report.md").write_text(report, encoding="utf-8")
    stamp = at or _now()
    _log(exp_dir, {"at": stamp, "experiment": spec["id"], "kind": "result", "run_id": run_id,
                   "simulated": True, "action": decision["action"],
                   "winner": decision["winner"], "stats": stats})
    append_decision(Path(decisions_dir), spec["slug"], step="tracking", subject=spec["id"],
                    action=LOG_ACTION[decision["action"]],
                    reason=f"SIMULATED visitors. {decision['reason']}",
                    evidence={**decision["evidence"], "simulated": True, "run_id": run_id,
                              "decision": decision["action"]}, at=stamp)
    _write_json(out_dir / "result.json", result)   # last: a crash before this can re-run
    return result


RELEASED = "auto_released"


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _page_exceptions(decisions_dir: Path, slug: str, page_report: dict | None):
    """Open exceptions that hold the page back, and those not counted (with why).

    A run exception (outcome of one build, kinds in pipeline.create.RUN_KINDS) logged before
    the current page was built belongs to a replaced build: create.py closes those itself on
    its next run, but a build started another way leaves them open. They don't count. Every
    other open exception (e.g. a top-fact gap) counts, however old. ready_to_publish never
    blocks: it is the user's publish step."""
    built = (page_report or {}).get("built_at")
    counted, ignored = [], []
    for e in open_exceptions(load_decisions(decisions_dir, slug)):
        kind = e["exception_kind"]
        if kind == "ready_to_publish":
            continue
        label = f"{kind} ({e['subject']})"
        if built and kind in RUN_KINDS and _ts(e["at"]) < _ts(built):
            ignored.append({"exception": label, "at": e["at"], "id": e["id"],
                            "why": f"older than the current build ({built})"})
        else:
            counted.append(label)
    return counted, ignored


def _gate_rows(results) -> list[dict]:
    return [{"name": r.name, "passed": r.passed, "issues": list(r.issues)} for r in results]


def _write_variant(path: Path, variant: dict) -> None:
    doc = {"stand_in": True,
           "note": ("Stand-in for Phase 6 (DRAFT 2026-12-02): flows only reorder verified "
                    "sections of the default page. Written by pipeline/experiments."),
           "variants": []}
    if path.exists():
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or doc
    doc["variants"] = [v for v in doc.get("variants") or [] if v["id"] != variant["id"]]
    doc["variants"].append(variant)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")


def propose_flow(plan: dict, decision: dict, intent_rates: dict, page: dict, *,
                 facts_by_id: dict, allowed: set, source_urls: dict, sources_cfg: dict,
                 rules: dict, flow_cfg: dict, exp_dir: Path, decisions_dir: Path,
                 variants_path: Path, page_report: dict | None = None,
                 at: str | None = None) -> dict:
    spec = plan["spec"]
    stamp = at or _now()
    log = {"at": stamp, "experiment": spec["id"], "kind": "proposal"}

    def none(reason: str) -> dict:
        _log(exp_dir, {**log, "status": "none", "reason": reason})
        return {"status": "none", "variant": None, "gates": [], "reason": reason,
                "weak_spot": None}

    if "min_views_per_intent" not in flow_cfg:
        raise ValueError("flow_proposals.min_views_per_intent is missing in the config")
    if decision["action"] == "not_run":
        return none("Not run: the test made no decision, so there is nothing to learn from.")
    spot = propose.weak_spot(intent_rates, flow_cfg.get("intent_sections") or {}, page,
                             int(flow_cfg["min_views_per_intent"]))
    if spot is None:
        return none("No weak spot: no entry intent with enough visitors has a section with "
                    "verified content that could move up.")

    # The page a proposal starts from must pass the same gates, or a failure would be blamed on
    # the proposal (e.g. a page built from an older fact file). Rebuilding is not our step.
    base = _gate_rows(propose.run_proposal_gates(
        page, page, render(page, facts_by_id, source_urls), facts_by_id, allowed, source_urls,
        sources_cfg, rules))
    broken = [g["name"] for g in base if not g["passed"]]
    # A page with an open exception (e.g. a top-fact gap) is a valid test baseline, but no flow
    # built on it may move towards release while the exception is open (Control 2026-12-02).
    page_exc, ignored = _page_exceptions(Path(decisions_dir), spec["slug"], page_report)
    status = (page_report or {}).get("status")
    if broken or page_exc or status != RELEASED:
        why = []
        if not page_report:
            why.append("not run: no build report for the default page, so its release "
                       "status is unknown")
        elif status != RELEASED:
            why.append(f"the default page is not released (build status '{status}'; "
                       f"a flow is proposed only from a released page)")
        if broken:
            why.append(f"the default page itself fails gates {', '.join(broken)} "
                       f"(rebuild it from the current facts)")
        if page_exc:
            why.append(f"the page has open exceptions: {', '.join(page_exc)} "
                       f"(the user resolves them first)")
        reason = (f"Blocked: {'; '.join(why)}. No flow is proposed until then; afterwards run "
                  f"`python -m pipeline.experiments propose {spec['id']}`.")
        subject = f"flow-proposal:{spec['id']}"
        now = latest(load_decisions(Path(decisions_dir), spec["slug"])).get(subject)
        if not (now and now["action"] == "hold" and now["reason"] == reason):
            append_decision(Path(decisions_dir), spec["slug"], step="tracking",
                            subject=subject, action="hold", reason=reason,
                            evidence={"default_page_gates": base, "weak_spot": spot,
                                      "open_page_exceptions": page_exc,
                                      "page_status": status,
                                      "simulated": True}, at=stamp)
        _log(exp_dir, {**log, "status": "blocked", "reason": reason, "gates": base})
        return {"status": "blocked", "variant": None, "gates": base, "reason": reason,
                "weak_spot": spot}
    variant_page = propose.reorder(page, spot["section"])
    html = render(variant_page, facts_by_id, source_urls)
    gates = _gate_rows(propose.run_proposal_gates(page, variant_page, html, facts_by_id, allowed,
                                                  source_urls, sources_cfg, rules))
    vid = f"flow-{spot['intent']}"
    variant = {"id": vid, "intent": spot["intent"], "based_on": "default",
               "section_order": [s["key"] for s in variant_page["sections"]],
               "hero": "default", "cta": "default", "experiment": spec["id"],
               "proposed_at": stamp}
    evidence = {"intent": spot["intent"], "section": spot["section"],
                "cta_rate": spot["cta_rate"], "views": spot["views"], "simulated": True,
                "min_views_per_intent": flow_cfg.get("min_views_per_intent"),
                "section_order": variant["section_order"], "gates": gates,
                "page_status": status, "page_built_at": page_report.get("built_at"),
                "ignored_page_exceptions": ignored}
    failed = [g["name"] for g in gates if not g["passed"]]
    slug = spec["slug"]
    if failed:
        append_decision(Path(decisions_dir), slug, step="tracking", subject=vid, action="reject",
                        reason=f"Proposal dropped: gates failed: {', '.join(failed)}.",
                        evidence=evidence, at=stamp)
        _log(exp_dir, {**log, "status": "rejected", "variant": vid, "gates": gates})
        return {"status": "rejected", "variant": variant, "gates": gates,
                "reason": f"gates failed: {', '.join(failed)}", "weak_spot": spot}

    out = Path(exp_dir) / spec["id"] / f"proposal-{vid}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    variant["status"] = "waiting_for_user"
    _write_variant(Path(variants_path), variant)
    waiting = any(e["subject"] == vid and e["exception_kind"] == "ready_to_publish"
                  for e in open_exceptions(load_decisions(Path(decisions_dir), slug)))
    if not waiting:   # re-running propose never asks the user twice
        append_decision(Path(decisions_dir), slug, step="tracking", subject=vid, action="propose",
                        reason=f"SIMULATED visitors. {spot['reason']} All gates passed.",
                        evidence=evidence, at=stamp)
        append_decision(Path(decisions_dir), slug, step="tracking", subject=vid, action="exception",
                        exception_kind="ready_to_publish",
                        reason=(f"Flow proposal '{vid}' passed all gates and is ready. It only "
                                f"reorders verified sections. Publish it to test it within "
                                f"'{spot['intent']}' traffic (Test 2), or reject it."),
                        evidence={"variant": vid, "html": str(out)}, at=stamp)
    _log(exp_dir, {**log, "status": "proposed", "variant": vid, "gates": gates})
    return {"status": "proposed", "variant": variant, "gates": gates, "reason": spot["reason"],
            "weak_spot": spot}

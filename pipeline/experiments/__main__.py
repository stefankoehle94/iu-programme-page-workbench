"""`python -m pipeline.experiments run <id>`: run one A/B test on simulated visitors, decide
by the fixed rule, write the report and propose a flow. `list` shows the configured tests.

Config: config/experiments.yaml. Output: data/experiments/<id>/ and data/experiments/log.jsonl,
decisions in data/decisions/<slug>.jsonl, proposals in variants/<slug>.yaml.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.build.command import source_urls
from pipeline.build.inputs import load_build_config
from pipeline.checks.text import load_rules
from pipeline.decisions import DECISIONS_DIR
from pipeline.experiments.plan import load_plan
from pipeline.experiments.report import check_report, proposal_section, render_report
from pipeline.experiments.promote import order_hash, overrule, page_hash, promote_winner
from pipeline.experiments.run import propose_flow, run_experiment
from pipeline.tracking.events import ROOT, load_tracking_config
from pipeline.tracking.simulate import load_simulation_config, section_keys

CONFIG = ROOT / "config" / "experiments.yaml"
EXP_DIR = ROOT / "data" / "experiments"


def _cfg() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def run(exp_id: str) -> int:
    cfg = _cfg()
    spec = next((e for e in cfg["experiments"] if e["id"] == exp_id), None)
    if spec is None:
        print(f"Unknown experiment {exp_id!r}; see config/experiments.yaml", file=sys.stderr)
        return 2
    slug = spec["slug"]
    pages = ROOT / "data" / "pages" / slug
    html = (pages / "default.html").read_text(encoding="utf-8")
    page = json.loads((pages / "page.json").read_text(encoding="utf-8"))
    tracking_cfg = load_tracking_config()
    tested_hash = page_hash(page)
    vdoc_path = ROOT / "variants" / f"{slug}.yaml"
    vdoc = yaml.safe_load(vdoc_path.read_text("utf-8")) if vdoc_path.exists() else {}
    tested_variants = {v["id"]: order_hash(v.get("section_order") or [])
                       for v in (vdoc or {}).get("variants") or []
                       if v.get("id") in spec["arms"].values()}
    cta = BeautifulSoup(html, "html.parser").find(attrs={"data-cta": True})
    sim_cfg = {**load_simulation_config(), "cta_labels": {
        "default": " ".join(cta.get_text(" ").split()) if cta else "CTA",
        "control": tracking_cfg["control_cta_labels"][0]}}
    # Control = today's page: no section markers, so section_reached is a gap there.
    result = run_experiment(spec, cfg["winner_rule"], exp_dir=EXP_DIR,
                            events_path=ROOT / tracking_cfg["events_file"],
                            decisions_dir=DECISIONS_DIR, sim_cfg=sim_cfg,
                            tracking_cfg=tracking_cfg,
                            sections={"default": section_keys(html), "control": []},
                            page_hash=tested_hash, variant_hashes=tested_variants)
    promote(exp_id, result)   # never stops the proposal: missing inputs are "not run"
    return propose(exp_id, result)


def propose(exp_id: str, result: dict | None = None) -> int:
    """Flow proposal from a finished test; re-runnable (e.g. after the page was rebuilt)."""
    cfg = _cfg()
    plan = load_plan(EXP_DIR, exp_id)
    if result is None:
        path = EXP_DIR / exp_id / "result.json"
        if not path.exists():
            print(f"Not run: experiment {exp_id!r} has no result yet", file=sys.stderr)
            return 1
        result = json.loads(path.read_text(encoding="utf-8"))
    slug = plan["spec"]["slug"]
    page = json.loads((ROOT / "data" / "pages" / slug / "page.json").read_text("utf-8"))
    rep_path = ROOT / "data" / "pages" / slug / "report.json"
    page_report = json.loads(rep_path.read_text("utf-8")) if rep_path.exists() else None
    fact_doc = json.loads((ROOT / "data" / "facts" / f"{slug}.json").read_text("utf-8"))
    allowed = set(load_build_config()["allowed_statuses"])
    proposal = propose_flow(plan, result["decision"], result["intent_stats"], page,
                            facts_by_id={f["id"]: f for f in fact_doc["facts"]},
                            allowed=allowed, source_urls=source_urls(ROOT / "data" / "sources"),
                            sources_cfg=yaml.safe_load(
                                (ROOT / "config" / "sources.yaml").read_text("utf-8")),
                            rules=load_rules(), flow_cfg=cfg.get("flow_proposals") or {},
                            exp_dir=EXP_DIR, decisions_dir=DECISIONS_DIR,
                            variants_path=ROOT / "variants" / f"{slug}.yaml",
                            page_report=page_report)
    report = (render_report(plan, result["stats"], result["decision"], result["intent_stats"],
                            proposal["weak_spot"], True) + "\n" + proposal_section(proposal))
    if not check_report(report, True).passed:
        raise RuntimeError("report lost its SIMULATED label")
    out = EXP_DIR / exp_id / "report.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"Report: {out.relative_to(ROOT)}")
    print(f"Flow proposal: {proposal['status']}")
    return 0


def _page_inputs(slug: str) -> dict:
    pages = ROOT / "data" / "pages" / slug
    rep = pages / "report.json"
    fact_doc = json.loads((ROOT / "data" / "facts" / f"{slug}.json").read_text("utf-8"))
    return {"page": json.loads((pages / "page.json").read_text("utf-8")),
            "page_report": json.loads(rep.read_text("utf-8")) if rep.exists() else None,
            "facts_by_id": {f["id"]: f for f in fact_doc["facts"]},
            "allowed": set(load_build_config()["allowed_statuses"]),
            "source_urls": source_urls(ROOT / "data" / "sources"),
            "sources_cfg": yaml.safe_load((ROOT / "config" / "sources.yaml").read_text("utf-8")),
            "rules": load_rules()}


def promote(exp_id: str, result: dict | None = None) -> int:
    """Auto-promote a clear winner (real visitors only); otherwise log why not."""
    cfg = _cfg()
    plan = load_plan(EXP_DIR, exp_id)
    if result is None:
        path = EXP_DIR / exp_id / "result.json"
        if not path.exists():
            print(f"Not run: experiment {exp_id!r} has no result yet", file=sys.stderr)
            return 1
        result = json.loads(path.read_text(encoding="utf-8"))
    spec = next((e for e in cfg["experiments"] if e["id"] == exp_id), {})
    slug = plan["spec"]["slug"]
    try:
        inputs = _page_inputs(slug)
    except (OSError, KeyError, ValueError) as e:
        print(f"Promote not run: missing input ({e}). Nothing goes live.", file=sys.stderr)
        return 1
    out = promote_winner(plan, result, **inputs,
                         auto_promote=bool(cfg.get("auto_promote", False)),
                         current_spec=spec, current_rule=cfg["winner_rule"],
                         variants_path=ROOT / "variants" / f"{slug}.yaml",
                         decisions_dir=DECISIONS_DIR, exp_dir=EXP_DIR)
    print(f"Promote: {out['status']}. {out['reason']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("run", help="run the test once, then propose a flow").add_argument("id")
    sub.add_parser("propose", help="propose a flow again from a finished test").add_argument("id")
    sub.add_parser("promote", help="auto-promote the test's winner if every check passes"
                   ).add_argument("id")
    o = sub.add_parser("overrule", help="the user takes a promoted variant back")
    o.add_argument("decision_id")
    o.add_argument("--slug", required=True)
    o.add_argument("--reason", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "list":
        for e in _cfg()["experiments"]:
            done = (EXP_DIR / e["id"] / "result.json").exists()
            print(f"{e['id']:<45} {'done' if done else 'not run'}")
        return 0
    try:
        if args.cmd == "overrule":
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.slug or ""):
                print(f"Refused: bad slug {args.slug!r}", file=sys.stderr)
                return 1
            out = overrule(args.decision_id, args.reason, slug=args.slug,
                           variants_path=ROOT / "variants" / f"{args.slug}.yaml",
                           decisions_dir=DECISIONS_DIR)
            print(f"Restored {out['variant']} to '{out['status']}' (decision {out['decision']}).")
            return 0
        return {"run": run, "propose": propose, "promote": promote}[args.cmd](args.id)
    except ValueError as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

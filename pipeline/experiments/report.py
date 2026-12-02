"""Experiment report (Markdown). Simulated data says so on the first line, always."""
from __future__ import annotations

from pipeline.checks.text import CheckResult
from pipeline.experiments.analyse import intent_views

SIMULATED_BANNER = ("SIMULATED DATA – made-up visitors from config/simulation.yaml. "
                    "Shows that the A/B loop works; proves nothing about real visitors.")


def intent_stats(events: list[dict], run_id: str, variant: str) -> dict[str, dict]:
    """Views and CTA rate per entry intent for one arm of one run ("" intent = "none")."""
    return intent_views(events, run_id, variant)


def _pct(x: float) -> str:
    return f"{x:.1%}"


def render_report(plan: dict, stats: dict, decision: dict, intent_stats: dict,
                  weak_spot: dict | None, simulated: bool) -> str:
    spec, rule = plan["spec"], plan["rule"]
    lines = [SIMULATED_BANNER, ""] if simulated else []
    lines += [f"# Experiment {spec['id']}", "",
              f"- Page: `{spec['slug']}` · current: `{spec['arms']['current']}` · "
              f"challenger: `{spec['arms']['challenger']}`",
              f"- Hypothesis: {spec['hypothesis']}",
              f"- Primary metric: `{spec['primary_metric']}` · guardrails: "
              f"{', '.join(f'`{g}`' for g in spec['guardrails'])}",
              f"- Rule (fixed before the start): two-sided z-test, alpha {rule['alpha']}, "
              f"power {rule['power']}, guardrail tolerance {rule['guardrail_tolerance']}",
              f"- Minimum visitors per arm: {plan['min_per_arm']} (frozen {plan['frozen_at']}, "
              f"plan hash {str(plan['hash'])[:12]})", ""]
    if not stats:
        lines += ["## Decision: not run", "", "No visitors were counted for this run, "
                  "so nothing is decided.", ""]
    else:
        title = {"winner": "winner", "hold": "hold", "not_run": "not run"}[decision["action"]]
        lines += [f"## Decision: {title}", "", decision["reason"], "",
                  "| arm | views | CTA clicks | CTA rate | bounce | read to end |",
                  "|---|---:|---:|---:|---:|---:|"]
        for k, a in stats.items():
            lines.append(f"| {k} | {a['views']} | {a['cta']} | {_pct(a['cta_rate'])} | "
                         f"{_pct(a['bounce_rate'])} | {_pct(a['read_to_end_rate'])} |")
        lines.append("")
    if intent_stats:
        lines += ["## By entry intent (challenger arm)", "", "| intent | views | CTA rate |",
                  "|---|---:|---:|"]
        lines += [f"| {i} | {s['views']} | {_pct(s['cta_rate'])} |"
                  for i, s in intent_stats.items()]
        lines.append("")
    lines += ["## Weakest spot", ""]
    lines += [weak_spot["reason"] if weak_spot else
              "None found: no entry intent with enough visitors has a section that could move up."]
    lines += ["", "## Not measured", ""]
    unmeasured = spec.get("unmeasured_guardrails") or []
    lines += [f"- {u}: our tracking cannot see it (gap, not a pass)" for u in unmeasured] or \
             ["- nothing listed"]
    return "\n".join(lines) + "\n"


def proposal_section(proposal: dict) -> str:
    """Markdown block for the flow proposal that followed the test."""
    lines = ["## Flow proposal", "", f"Status: **{proposal['status']}**. {proposal['reason']}"]
    if proposal.get("variant"):
        v = proposal["variant"]
        lines += ["", f"- Variant `{v['id']}` for entry intent `{v['intent']}`: section order "
                  f"{' → '.join(v['section_order'])}. Same text, facts, hero and CTA."]
    if proposal.get("gates"):
        lines += ["", "| gate | result | issues |", "|---|---|---|"]
        lines += [f"| {g['name']} | {'pass' if g['passed'] else 'FAIL'} | "
                  f"{'; '.join(g['issues']) or '–'} |" for g in proposal["gates"]]
    if proposal["status"] == "proposed":
        lines += ["", "It waits for the user (exception `ready_to_publish`). Publishing it "
                  "starts Test 2 within this intent's own traffic."]
    return "\n".join(lines) + "\n"


def check_report(text: str, simulated: bool) -> CheckResult:
    """Gate: a report of simulated data must say SIMULATED on its first line."""
    if not (text or "").strip():
        return CheckResult("report_simulated_label", "gate", False, None,
                           ["not run: the report is empty"])
    first = text.splitlines()[0]
    issues = ([] if not simulated or first.startswith("SIMULATED") else
              ["simulated data, but the first line does not start with 'SIMULATED'"])
    return CheckResult("report_simulated_label", "gate", not issues, None, issues)

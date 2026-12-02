"""Short text summary of tracked events. Simulated data is labelled on the first line."""
from __future__ import annotations

from collections import defaultdict

SIMULATED_NOTE = ("SIMULATED DATA – made-up visitors from config/simulation.yaml. "
                  "Shows that tracking works; proves nothing about real visitors.")


def summary(events: list[dict]) -> str:
    """One row per page, variant and data kind: real and simulated are never added up.
    A view is (run_id, view_id), so two simulated runs never merge their visitors."""
    lines = []
    if any(e.get("simulated") for e in events):
        lines.append(SIMULATED_NOTE)
    views, clicks, deep = defaultdict(set), defaultdict(set), defaultdict(set)
    for e in events:
        key = (e.get("page"), e.get("variant"), "simulated" if e.get("simulated") else "real")
        if e.get("event") == "page_view":
            views[key].add((e.get("run_id"), e.get("view_id")))
        elif e.get("event") == "cta_click":
            clicks[key].add((e.get("run_id"), e.get("view_id")))
        elif e.get("event") == "scroll_depth" and e.get("depth") == 100:
            deep[key].add((e.get("run_id"), e.get("view_id")))
    lines.append(f"{'page':<28}{'variant':<10}{'data':<11}{'views':>7}{'CTA clicks':>12}"
                 f"{'CTA rate':>10}{'read to end':>13}")
    for key in sorted(views, key=lambda k: tuple(str(x) for x in k)):
        n = len(views[key])
        rate = len(clicks[key]) / n if n else 0.0
        end = len(deep[key]) / n if n else 0.0
        lines.append(f"{str(key[0]):<28}{str(key[1]):<10}{key[2]:<11}{n:>7}{len(clicks[key]):>12}"
                     f"{rate:>10.1%}{end:>13.1%}")
    return "\n".join(lines)

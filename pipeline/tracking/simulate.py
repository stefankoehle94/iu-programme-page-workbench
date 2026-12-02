"""Simulated visitors (Handover §6.1). Assumptions live in config/simulation.yaml.

Every event goes through the same check as a real browser event (clean_event) and is
marked simulated: true with a run_id. A fixed seed and a simulated clock make every run
repeatable: the same seed gives the same events, byte for byte.

    python -m pipeline.tracking.simulate --slug <slug> [--seed 42] [--visits 500]
"""
from __future__ import annotations

import argparse
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from pipeline.tracking.events import (ROOT, clean_event, load_tracking_config, replace_run)
from pipeline.tracking.report import summary

SIM_CONFIG = ROOT / "config" / "simulation.yaml"
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
VARIANTS = ("default", "control")


def load_simulation_config(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or SIM_CONFIG).read_text(encoding="utf-8"))


def section_keys(html: str) -> list[str]:
    """data-section values in page order."""
    soup = BeautifulSoup(html, "html.parser")
    return [tag["data-section"] for tag in soup.find_all(attrs={"data-section": True})]


def _check(sim_cfg: dict, tracking_cfg: dict) -> None:
    types = sim_cfg["visitor_types"]
    if not math.isclose(sum(t["share"] for t in types), 1.0, abs_tol=1e-9):
        raise ValueError("visitor_types shares must add up to 1")
    split = sim_cfg["split"]
    if set(split) - set(VARIANTS) or not math.isclose(sum(split.values()), 1.0, abs_tol=1e-9):
        raise ValueError("split must cover default/control and add up to 1")
    depths = tracking_cfg["scroll_depths"]
    for t in types:
        if t["intent"] != "none" and t["intent"] not in tracking_cfg["intents"]:
            raise ValueError(f"intent not in config/tracking.yaml: {t['intent']!r}")
        for variant in split:
            p = t[variant]
            probs = list(p["reach"]) + [p["cta"]]
            if len(p["reach"]) != len(depths) or not all(0 <= x <= 1 for x in probs):
                raise ValueError(f"bad behaviour numbers for {t['intent']}/{variant}")
            if p["cta_min_depth"] not in depths:
                raise ValueError("cta_min_depth must be one of the scroll depths")


def _pick(rng: random.Random, weighted: list[tuple[object, float]]):
    x, total = rng.random(), 0.0
    for item, weight in weighted:
        total += weight
        if x < total:
            return item
    return weighted[-1][0]


def simulate(sim_cfg: dict, tracking_cfg: dict, *, slug: str, sections: dict,
             seed: int | None = None, visits: int | None = None) -> list[dict]:
    """All events of one simulated run, in time order."""
    _check(sim_cfg, tracking_cfg)
    seed = sim_cfg["seed"] if seed is None else seed
    visits = sim_cfg["visits"] if visits is None else visits
    if not 1 <= visits <= 99999:
        raise ValueError("visits must be between 1 and 99999")
    run_id = f"sim-{slug}-seed{seed}"
    rng = random.Random(seed)
    clock = datetime.strptime(sim_cfg["start"], TS_FORMAT).replace(tzinfo=timezone.utc)
    gap = float(sim_cfg.get("seconds_between_visits", 60))
    depths = tracking_cfg["scroll_depths"]
    labels = sim_cfg.get("cta_labels", {})
    types = [(t, t["share"]) for t in sim_cfg["visitor_types"]]
    split = list(sim_cfg["split"].items())
    events: list[dict] = []

    for i in range(visits):
        clock += timedelta(seconds=1 + int(rng.expovariate(1 / gap)))
        t = clock
        variant = _pick(rng, split)
        vtype = _pick(rng, types)
        behaviour = vtype[variant]
        keys = list(sections.get(variant, []))
        base = {"page": slug, "variant": variant,
                "intent": "" if vtype["intent"] == "none" else vtype["intent"],
                "view_id": f"sim-{i:05d}"}

        def emit(kind, **extra):
            raw = {"event": kind, **base, **extra}
            events.append(clean_event(raw, tracking_cfg, known_slugs=[slug],
                                      ts=t.strftime(TS_FORMAT), simulated=True,
                                      run_id=run_id))

        emit("page_view")
        done = 0  # sections already reached; sections sit evenly along the page
        seen = 0
        while done < len(keys) and done * 100 / len(keys) <= seen:
            emit("section_reached", section=keys[done])
            done += 1
        for k, depth in enumerate(depths):
            if rng.random() >= behaviour["reach"][k]:
                break
            t += timedelta(seconds=rng.randint(2, 20))
            seen = depth
            emit("scroll_depth", depth=depth)
            while done < len(keys) and done * 100 / len(keys) < seen:
                emit("section_reached", section=keys[done])
                done += 1
        if seen >= behaviour["cta_min_depth"] and rng.random() < behaviour["cta"]:
            t += timedelta(seconds=rng.randint(1, 10))
            emit("cta_click", cta_label=labels.get(variant, "CTA"))
        clock = max(clock, t)
    return events


def write_run(path: Path, events: list[dict], run_id: str) -> None:
    """Replace an earlier run with the same run_id, keep everything else (file-locked)."""
    replace_run(path, events, run_id)


def main(argv=None) -> None:
    sim_cfg, tracking_cfg = load_simulation_config(), load_tracking_config()
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--seed", type=int, default=sim_cfg["seed"])
    parser.add_argument("--visits", type=int, default=sim_cfg["visits"])
    parser.add_argument("--out", type=Path, default=ROOT / tracking_cfg["events_file"])
    args = parser.parse_args(argv)

    page = ROOT / "data" / "pages" / args.slug / "default.html"
    if not page.is_file():
        raise SystemExit(f"no page to simulate: {page}")
    # Control = today's page: it has no section markers, so section_reached is a gap there.
    html = page.read_text("utf-8")
    sections = {"default": section_keys(html), "control": []}
    cta = BeautifulSoup(html, "html.parser").find(attrs={"data-cta": True})
    if cta is None:
        raise SystemExit(f"page has no CTA (data-cta): {page}")
    sim_cfg = {**sim_cfg, "cta_labels": {
        "default": " ".join(cta.get_text(" ").split()),
        "control": tracking_cfg["control_cta_labels"][0]}}
    events = simulate(sim_cfg, tracking_cfg, slug=args.slug, sections=sections,
                      seed=args.seed, visits=args.visits)
    run_id = f"sim-{args.slug}-seed{args.seed}"
    write_run(args.out, events, run_id)
    print(summary(events))
    print(f"\n{len(events)} events written to {args.out} (run_id {run_id})")


if __name__ == "__main__":
    main()

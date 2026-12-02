"""python -m pipeline.keywords <slug> [--volume none|dry-run|live]"""
from __future__ import annotations

import argparse

from pipeline.keywords import VOLUME_MODES, run_for_programme


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m pipeline.keywords")
    ap.add_argument("slug")
    ap.add_argument("--volume", choices=VOLUME_MODES, default="none")
    ap.add_argument("--approve-usd", type=float, default=None,
                    help="required with --volume live: the dry-run amount the user approved")
    a = ap.parse_args(argv)
    if a.volume == "live" and a.approve_usd is None:
        ap.error("--volume live needs --approve-usd <amount the user OK'd after the dry run>")
    try:
        out = run_for_programme(a.slug, volume=a.volume, approve_usd=a.approve_usd)
    except ValueError as e:          # plain message as the last line (the orchestrator shows it)
        raise SystemExit(f"keywords failed: {e}")
    if "dry_run" in out:
        p = out["dry_run"]
        print(f"DRY RUN (no call made) · endpoint {p['endpoint']}")
        print(f"keywords: {p['requested']} shortlisted · {p['cached']} cached · "
              f"{len(p['to_fetch'])} to fetch · {len(p['too_long'])} too long")
        for k in p["to_fetch"]:
            print(f"  - {k}")
        print(f"estimated cost: ${p['estimate_usd']:.4f} · spent so far ${p['spent_usd']:.4f} · "
              f"total cap ${p['total_cap_usd']:.2f} (remaining ${p['remaining_usd']:.4f}) · "
              f"per-run cap ${p['per_run_cap_usd']:.2f}")
        print(f"a live run would send: {'yes' if p['would_send'] or p['block_reason'] == 'dry run' else 'no'}"
              + (f" · blocked: {p['block_reason']}" if p['block_reason'] not in (None, 'dry run') else ""))
        return
    for k in out["keywords"]:
        vol = "-" if k["volume"] is None else k["volume"]
        print(f"{k['priority']:<10} {k['target']:<8} {k['section']:<12} {vol!s:>6}  {k['keyword']}")
    print(f"{len(out['keywords'])} keywords -> data/keywords/{out['programme']}.json")


if __name__ == "__main__":
    main()

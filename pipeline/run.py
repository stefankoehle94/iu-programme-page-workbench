"""Command line entry: python -m pipeline.run <command> [options] (Handover §9)."""
from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from pipeline.fetch import DEFAULT_USER_AGENT, fetch_all, verify_snapshot

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
SOURCES_DIR = ROOT / "data" / "sources"


def _load(name: str) -> dict:
    return yaml.safe_load((CONFIG / name).read_text(encoding="utf-8")) or {}


def cmd_fetch(args) -> int:
    programmes = _load("programmes.yaml")["programmes"]
    if args.programme and args.programme not in {p["slug"] for p in programmes}:
        print(f"Unknown programme: {args.programme}")
        return 2
    iu_wide = _load("iu_wide_pages.yaml").get("pages", [])
    settings = _load("settings.yaml").get("fetch", {})
    manifest = fetch_all(programmes, iu_wide, _load("sources.yaml"), SOURCES_DIR,
                         only=args.programme,
                         user_agent=settings.get("user_agent", DEFAULT_USER_AGENT),
                         pause_seconds=settings.get("pause_seconds", 1.0))
    for slug, entry in manifest["programmes"].items():
        print(f"{slug}: hub={'ok' if entry['hub'] else 'FAILED'} "
              f"models={sorted(entry['models']) or 'none found'}")
    print(f"IU-wide pages: {sum(1 for p in manifest['iu_wide'] if p['id'])}"
          f"/{len(manifest['iu_wide'])}")
    for f in manifest["failures"]:
        print(f"FAILED {f['url']}: {f['reason']}")
    bad = {d.name: verify_snapshot(d) for d in SOURCES_DIR.iterdir() if d.is_dir()}
    bad = {k: v for k, v in bad.items() if v}
    for k, v in bad.items():
        print(f"BROKEN SNAPSHOT {k}: {v}")
    return 1 if (manifest["failures"] or bad) else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.run")
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="snapshot hub, model and IU-wide pages")
    f.add_argument("--programme", help="only this programme slug")
    f.set_defaults(func=cmd_fetch)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

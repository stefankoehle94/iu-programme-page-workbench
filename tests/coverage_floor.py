"""Check coverage against config/coverage.yaml (Control audit 2026-12-05). Dev only.

    pytest -q --cov=pipeline --cov-report=json:coverage.json
    python -m tests.coverage_floor coverage.json

Exit 1 with one line per module below module_min (and the total below total_min)."""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def below(report: dict, cfg: dict) -> list[str]:
    """Lines naming every floor that is not met; empty = all met."""
    areas = tuple(cfg.get("areas") or ())
    files = {f: d["summary"] for f, d in report["files"].items() if f.startswith(areas)}
    if not files:
        return ["no measured file in the configured areas: coverage not run (never a pass)"]
    out = [f"{f}: {s['percent_covered']:.0f}% < {cfg['module_min']}%"
           for f, s in sorted(files.items())
           if s["num_statements"] and s["percent_covered"] < cfg["module_min"]]
    stmts = sum(s["num_statements"] for s in files.values())
    hit = sum(s["covered_lines"] for s in files.values())
    total = 100.0 * hit / stmts if stmts else 0.0
    if total < cfg["total_min"]:
        out.append(f"total: {total:.1f}% < {cfg['total_min']}%")
    return out


def main(argv: list[str]) -> int:
    report = json.loads(Path(argv[0] if argv else "coverage.json").read_text(encoding="utf-8"))
    cfg = yaml.safe_load((ROOT / "config/coverage.yaml").read_text(encoding="utf-8"))
    bad = below(report, cfg)
    print("\n".join(bad) if bad else "coverage floors met")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

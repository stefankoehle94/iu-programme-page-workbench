"""Check coverage against config/coverage.yaml (Control audit 2026-12-05). Dev only.

    pytest -q --cov=pipeline --cov-report=json:coverage.json
    python -m tests.coverage_floor coverage.json

Exit 1 when the total over the configured areas is below total_min. Per-module floors and
per-module drop limits were dropped (the user 2026-12-06, simplify job: they blocked deleting code)."""
import json
import sys
from pathlib import Path

from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent


def below(report: dict, cfg: dict) -> list[str]:
    """Lines naming every floor that is not met; empty = all met."""
    areas = tuple(cfg.get("areas") or ())
    files = {f: d["summary"] for f, d in report["files"].items() if f.startswith(areas)}
    if not files:
        return ["no measured file in the configured areas: coverage not run (never a pass)"]
    stmts = sum(s["num_statements"] for s in files.values())
    hit = sum(s["covered_lines"] for s in files.values())
    total = 100.0 * hit / stmts if stmts else 0.0
    out = []
    if total < cfg["total_min"]:
        out.append(f"total: {total:.1f}% < {cfg['total_min']}%")
    return out


def main(argv: list[str]) -> int:
    report = json.loads(Path(argv[0] if argv else "coverage.json").read_text(encoding="utf-8"))
    cfg = read_yaml(ROOT / "config/coverage.yaml")
    bad = below(report, cfg)
    print("\n".join(bad) if bad else "coverage floors met")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

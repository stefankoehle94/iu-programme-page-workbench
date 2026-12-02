"""Phase 10 reproducibility check (approved 2026-12-02).

Run Create page for every programme twice; the second run may change nothing except the
fields in config/reproduce.yaml (run times and ids derived from them). Any other change is
named with its file and the first differing field.

CLI:
  python -m pipeline.reproduce            run `create --all` twice in a temporary copy of this
                                          repository (your files stay untouched) and compare
  python -m pipeline.reproduce --here     run twice in this checkout (changes data/)
Exit 0 = reproducible, 1 = differences (listed), 2 = a run crashed.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "reproduce.yaml"
COPY_SKIP = {".git", ".venv", "__pycache__", ".pytest_cache", ".claude", "node_modules"}


def load_config(path: Path | None = None) -> dict:
    cfg = yaml.safe_load(Path(path or CONFIG).read_text(encoding="utf-8")) or {}
    cfg.setdefault("watch", [])
    cfg.setdefault("ignore_keys", [])
    cfg.setdefault("ignore_keys_in", {})
    return cfg


def _strip(obj, ignore: set):
    if isinstance(obj, dict):
        return {k: _strip(v, ignore) for k, v in obj.items() if k not in ignore}
    if isinstance(obj, list):
        return [_strip(v, ignore) for v in obj]
    return obj


def _normalise(path: Path, ignore: set):
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".json":
        try:
            return ("json", _strip(json.loads(text), ignore))
        except ValueError:
            return ("text", text)
    if path.suffix == ".jsonl":
        lines = []
        for line in text.splitlines():
            if line.strip():
                try:
                    lines.append(_strip(json.loads(line), ignore))
                except ValueError:
                    lines.append(line)
        return ("jsonl", lines)
    return ("text", text)


def state(root: Path, cfg: dict) -> dict:
    """{relative path: normalised content} for every watched file."""
    root, base = Path(root), set(cfg.get("ignore_keys") or [])
    out = {}
    for pattern in cfg.get("watch") or []:
        for p in sorted(root.glob(pattern)):
            if p.is_file():
                rel = p.relative_to(root)
                extra = {k for pat, keys in (cfg.get("ignore_keys_in") or {}).items()
                         if rel.match(pat) for k in keys}
                out[rel.as_posix()] = _normalise(p, base | extra)
    return out


def _first_diff(a, b, path: str = "") -> str:
    if type(a) is not type(b):
        return path or "(whole file)"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            where = f"{path}.{k}".lstrip(".")
            if k not in a or k not in b:
                return where + (" (added)" if k in b else " (removed)")
            if a[k] != b[k]:
                return _first_diff(a[k], b[k], where)
    if isinstance(a, list):
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return _first_diff(x, y, f"{path}[{i}]")
        return f"{path} ({len(a)} → {len(b)} items)"
    return path or "(whole file)"


def diff_states(before: dict, after: dict) -> list[str]:
    """Plain-words differences, one per file; [] = reproducible."""
    out = []
    for f in sorted(set(before) | set(after)):
        if f not in before:
            out.append(f"{f}: added by the second run")
        elif f not in after:
            out.append(f"{f}: removed by the second run")
        elif before[f] != after[f]:
            (kind, a), (_, b) = before[f], after[f]
            if kind == "jsonl" and len(a) != len(b):
                out.append(f"{f}: {len(a)} → {len(b)} lines (the second run logged new decisions)")
            elif kind == "text":
                i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                out.append(f"{f}: text differs at character {i}: …{a[max(0, i - 30):i + 30]!r}… "
                           f"→ …{b[max(0, i - 30):i + 30]!r}…")
            else:
                out.append(f"{f}: {_first_diff(a, b)}")
    return out


def check(root: Path, cfg: dict, run_once) -> dict:
    """Run once, take the state, run again, compare. run_once() raises on a crash."""
    run_once()
    first = state(root, cfg)
    run_once()
    second = state(root, cfg)
    if not first or not second:          # nothing compared is "not run", never a pass
        return {"reproducible": None, "differences": [], "files": 0,
                "note": "not run: no watched file exists (config/reproduce.yaml watch)"}
    diffs = diff_states(first, second)
    return {"reproducible": not diffs, "differences": diffs, "files": len(first), "note": ""}


def _copy_repo(dest: Path) -> Path:
    def ignore(_dir, names):
        return [n for n in names if n in COPY_SKIP]
    shutil.copytree(ROOT, dest, ignore=ignore)
    return dest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline.reproduce", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--here", action="store_true", help="run in this checkout, not in a copy")
    args = ap.parse_args(argv)
    cfg = load_config()
    with tempfile.TemporaryDirectory(prefix="iu-reproduce-") as tmp:
        root = ROOT if args.here else _copy_repo(Path(tmp) / "repo")

        def run_once():
            print(f"▶ create --all in {root}", flush=True)
            proc = subprocess.run([sys.executable, "-m", "pipeline.run", "create", "--all"],
                                  cwd=root)
            if proc.returncode != 0:
                raise RuntimeError(f"create --all exited {proc.returncode}")

        try:
            out = check(root, cfg, run_once)
        except RuntimeError as e:
            print(f"NOT RUN: {e}")
            return 2
    if out["reproducible"] is None:
        print(f"NOT RUN: {out['note']}")
        return 2
    print(f"Compared {out['files']} files.")
    if out["reproducible"]:
        print("REPRODUCIBLE: the second run changed nothing except run times.")
        return 0
    print(f"NOT REPRODUCIBLE: {len(out['differences'])} file(s) changed:")
    for d in out["differences"]:
        print(f"  - {d}")
    return 1


if __name__ == "__main__":
    sys.exit(main())

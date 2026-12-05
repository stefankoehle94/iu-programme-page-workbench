"""Runs one Workbench command in the background and writes its exit code to a file when done
(bug fix 2026-12-02: the app no longer waits on a running Create page).

python -m app.runner <exit file> <command…>
"""
import subprocess
import sys
from pathlib import Path


def run(exit_file: Path, cmd: list[str]) -> int:
    """Run cmd; always write its exit code (127 when it can't start: never a run that waits
    forever, audit 2026-12-05)."""
    try:
        code = subprocess.call(cmd)
    except Exception as e:      # noqa: BLE001 - any start failure still writes a code
        print(f"could not start {cmd[:1]}: {e}", flush=True)
        code = 127
    exit_file = Path(exit_file)
    tmp = exit_file.with_suffix(".tmp")
    tmp.write_text(str(code), encoding="utf-8")
    tmp.replace(exit_file)
    return code


if __name__ == "__main__":
    sys.exit(run(Path(sys.argv[1]), sys.argv[2:]))

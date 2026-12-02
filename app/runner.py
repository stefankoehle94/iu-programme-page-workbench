"""Runs one Workbench command in the background and writes its exit code to a file when done
(bug fix 2026-12-02: the app no longer waits on a running Create page).

python -m app.runner <exit file> <command…>
"""
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    exit_file, cmd = Path(sys.argv[1]), sys.argv[2:]
    code = subprocess.call(cmd)
    tmp = exit_file.with_suffix(".tmp")
    tmp.write_text(str(code), encoding="utf-8")
    tmp.replace(exit_file)
    sys.exit(code)

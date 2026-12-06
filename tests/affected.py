"""Run only the tests a change can affect (dev loop; the full suite still runs once before merge).

    .venv/bin/python -m tests.affected              changed vs main + uncommitted, then pytest
    .venv/bin/python -m tests.affected --list       only print the test files
    .venv/bin/python -m tests.affected a.py b.yaml  these files instead of git

A test file is affected when it imports a changed module, directly or through any chain of
imports (pipeline/, app/, tests/ helpers). A changed non-Python file (config/*.yaml, prompts/*.md,
templates, fixtures) counts as changed for every module or test that names its file name.
Nothing found (e.g. only docs changed) -> no tests, said plainly. Dev only, never imported by
the pipeline.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("pipeline", "app", "tests")


def _module(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _sources() -> dict[str, Path]:
    return {_module(p): p for pkg in PACKAGES for p in (ROOT / pkg).rglob("*.py")}


def _imports(path: Path, known: set[str]) -> set[str]:
    """Modules of this repo the file imports (from a.b import c counts a.b and a.b.c)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return set()
    out = set()
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
        for name in names:
            while name and name not in known:          # pipeline.build.loop.run -> pipeline.build.loop
                name = name.rpartition(".")[0]
            if name:
                out.add(name)
    return out


def affected(changed: list[str]) -> list[str]:
    """Test files (repo-relative) that can see any of the changed files."""
    src = _sources()
    graph = {m: _imports(p, set(src)) for m, p in src.items()}
    texts = {m: p.read_text(encoding="utf-8", errors="ignore") for m, p in src.items()}
    hit: set[str] = set()
    for rel in changed:
        p = ROOT / rel
        if p.suffix == ".py" and p.is_relative_to(ROOT) and _module(p) in src:
            hit.add(_module(p))
        elif p.suffix != ".py":
            hit |= {m for m, t in texts.items() if p.name in t}
    grew = True
    while grew:                                       # everything that imports a hit module
        new = {m for m, deps in graph.items() if m not in hit and deps & hit}
        hit |= new
        grew = bool(new)
    return sorted(str(src[m].relative_to(ROOT)) for m in hit
                  if src[m].name.startswith("test_"))


def _git_changed() -> list[str]:
    def run(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              check=False).stdout.split()
    base = (run("merge-base", "HEAD", "main") or ["HEAD"])[0]
    files = run("diff", "--name-only", base) + run("ls-files", "--others", "--exclude-standard")
    return sorted(set(files))


def main(argv: list[str]) -> int:
    listing = "--list" in argv
    files = [a for a in argv if a != "--list"] or _git_changed()
    tests = affected(files)
    if not tests:
        print(f"No test can see these {len(files)} changed files; nothing to run.")
        return 0
    print(f"{len(files)} changed files -> {len(tests)} test files")
    if listing:
        print("\n".join(tests))
        return 0
    return subprocess.call([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
                           cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

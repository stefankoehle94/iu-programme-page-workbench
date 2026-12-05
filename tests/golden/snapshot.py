"""Golden baseline (Control 2026-12-05, code audit step 0): the offline demo build (made-up
programme, fake models, the real config) frozen as files. tests/test_golden.py asserts every
build gives byte-identical output after normalising what changes per run (build time, the temp
root). It is the "behaviour unchanged" proof for refactors in every session.

A deliberate behaviour change updates the baseline, reviewed as a diff:
    python -m tests.golden.snapshot --reason "<what changed and why; the diff was reviewed>"
Each update is logged in tests/golden/GOLDEN_UPDATE.md (date, reason, hash of the files); the
hygiene suite fails when the files don't match the last logged hash (audit 2026-12-05).
"""
import hashlib
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = {"page.json": "page.json", "report.json": "report.json", "rationale.json": "rationale.json",
         "rationale.md": "rationale.md", "Default.html": "page.html"}
VOLATILE = [(re.compile(r'"(built_at|at)": "\d{4}-\d{2}-\d{2}T[0-9:.]+(?:Z|[+-]\d{2}:\d{2})"'),
             r'"\1": "<TIME>"')]


def normalise(text: str, root: Path) -> str:
    text = text.replace(str(root), "<ROOT>")
    for rx, sub in VOLATILE:
        text = rx.sub(sub, text)
    return text


def build() -> dict[str, str]:
    """{golden file name: normalised text} from a fresh offline demo build."""
    from tests.fixtures import demo_root as demo
    root = demo.build_demo_root(Path(tempfile.mkdtemp()) / "root")
    d = root / "data" / "pages" / demo.SLUG
    return {gold: normalise((d / src).read_text(encoding="utf-8"), root) for src, gold in FILES.items()}


LOG = HERE / "GOLDEN_UPDATE.md"
LOG_LINE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) · sha256 ([0-9a-f]{64}) · (.*)$")


def golden_hash(folder: Path = HERE) -> str:
    """One hash over every golden file, in a fixed order."""
    h = hashlib.sha256()
    for name in sorted(FILES.values()):
        h.update(name.encode() + b"\0" + (Path(folder) / name).read_bytes() + b"\0")
    return h.hexdigest()


def last_entry(log: Path = LOG) -> dict | None:
    """The last logged update: {date, hash, reason}, or None."""
    rows = [m for ln in (Path(log).read_text(encoding="utf-8").splitlines() if Path(log).exists() else [])
            if (m := LOG_LINE.match(ln))]
    return {"date": rows[-1][1], "hash": rows[-1][2], "reason": rows[-1][3].strip()} if rows else None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    reason = argv[argv.index("--reason") + 1].strip() if "--reason" in argv[:-1] else ""
    if len(reason) < 10:
        print('refused: say what changed and that the diff was reviewed: '
              'python -m tests.golden.snapshot --reason "<why>"', file=sys.stderr)
        return 2
    for name, text in build().items():
        (HERE / name).write_text(text, encoding="utf-8")
        print(f"wrote tests/golden/{name}")
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"- {date.today().isoformat()} · sha256 {golden_hash()} · {reason}\n")
    print("logged in tests/golden/GOLDEN_UPDATE.md: review the diff, then commit both")
    return 0


if __name__ == "__main__":
    sys.exit(main())
